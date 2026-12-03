"""本地 Excel 合同的 NS 只读取数；按编号核对身份，不调用 PDF 或新增 RESTlet。"""

import re
from dataclasses import replace
from io import BytesIO

import httpx
from dotenv import dotenv_values
from PIL import Image, UnidentifiedImageError

from backend.core.config import load_settings
from backend.core.errors import ApiError

from .contract_references import parent_numbers
from .relation_sources import read_suiteql_rows


def connection_settings(settings):
    if settings.subpo_connection_file is None:
        return settings
    path = settings.subpo_connection_file
    if not path.is_file():
        raise ValueError("子采购合同专用连接配置文件不存在")
    values = dotenv_values(path, interpolate=False)
    # 只读取认证配置，不继承外部项目的数据库、服务入口或写入能力。
    values = {
        key: value
        for key, value in values.items()
        if key
        in {
            "NETSUITE_ACCOUNT_ID",
            "NETSUITE_CLIENT_ID",
            "NETSUITE_CERTIFICATE_ID",
            "NETSUITE_PRIVATE_KEY_PATH",
            "NETSUITE_JWT_ALGORITHM",
        }
    }
    if values.get("NETSUITE_PRIVATE_KEY_PATH"):
        values["NETSUITE_PRIVATE_KEY_PATH"] = str(
            (path.parent / values["NETSUITE_PRIVATE_KEY_PATH"]).resolve()
        )
    values.update(
        NETSUITE_RECORD_TYPES="customrecord_swc_subpo,purchaseOrder",
        NETSUITE_WRITE_ENABLED="false",
        NETSUITE_SCOPE="restlets,rest_webservices",
    )
    target = load_settings(values)
    return replace(
        target,
        subpo_contract_script=settings.subpo_contract_script,
        subpo_contract_deploy=settings.subpo_contract_deploy,
        declaration_doc_script=settings.declaration_doc_script,
        declaration_doc_deploy=settings.declaration_doc_deploy,
    )


def read_contract(ns, number, supplier, declaration):
    settings = ns.settings
    if "rest_webservices" not in settings.scope:
        raise ApiError(503, "本地合同生成需要 NS rest_webservices 只读授权")
    ids = ns.filtered_ids("customrecord_swc_subpo", "name", number)
    if len(ids) != 1 or not re.fullmatch(r"[1-9][0-9]{0,19}", ids[0]):
        raise ApiError(409, "下载环境中未找到唯一的同编号子采购单，请核对来源单号")
    zid = ids[0]
    record = ns.request("GET", "customrecord_swc_subpo", zid, exact_numbers=True)["data"]
    vendor = record.get("custrecord_swc_subpo_vendor") if isinstance(record, dict) else None
    customs = record.get("custrecord_swc_subpo_baoguannum") if isinstance(record, dict) else None
    if (
        not isinstance(record, dict)
        or record.get("name") != number
        or str(record.get("id")) != zid
        or not isinstance(vendor, dict)
        or vendor.get("refName") != supplier
        or not isinstance(customs, dict)
        or customs.get("refName") != declaration
    ):
        raise ApiError(409, "下载环境的单号、供应商或报关单与审核任务不一致，未下载文件")
    declaration_id = reference_id(customs)
    declarations = read_suiteql_rows(
        ns,
        "SELECT id,name,custrecord_swc_realno AS declaration_no "
        f"FROM customrecord_swc_declare_record WHERE id={declaration_id}",
    )
    if (
        len(declarations) != 1
        or str(declarations[0]["id"]) != declaration_id
        or declarations[0].get("name") != declaration
    ):
        raise ApiError(409, "海关编号来源与当前 NS 报关单不一致，未生成合同")
    parent_value = record.get("custrecord_swc_subpo_mainpo")
    if parent_value is None:
        # REST 会省略空引用；复用来源模块已用的查询，区分真正无母单和字段不可见。
        links = ns.relation_rows("purchase_parent_links", [zid])
        if (
            len(links) != 1
            or str(links[0].get("id")) != zid
            or links[0].get("parent_state") not in {"empty", "present"}
        ):
            raise ApiError(502, "NS 母采购引用未核实，未生成合同")
        parent_value = {"id": links[0]["parent_id"]} if links[0]["parent_state"] == "present" else None
    parent_id = reference_id(parent_value, optional=True)
    parent = ns.request("GET", "purchaseOrder", parent_id, exact_numbers=True)["data"] if parent_id else {}
    if parent_id and (
        not isinstance(parent, dict)
        or str(parent.get("id")) != parent_id
        or reference_id(parent.get("entity")) != reference_id(vendor)
    ):
        raise ApiError(409, "母采购单身份或供应商与子采购单不一致，未生成合同")
    lines = read_suiteql_rows(
        ns,
        "SELECT id,custrecord_swc_subpo_main AS task_order_id,"
        "custrecord_swc_subpo_item_bgname AS name,custrecord_swc_subpo_item_bgqty AS quantity,"
        "custrecord_swc_subpo_item_amountwithtax AS amount,custrecord_swc_subpo_item_item AS item_id "
        "FROM customrecord_swc_subpo_item "
        f"WHERE custrecord_swc_subpo_main={zid} ORDER BY id",
    )
    units = read_suiteql_rows(
        ns,
        "SELECT id,custrecord_swc_delare_name AS name,"
        "BUILTIN.DF(custrecord_swc_delare_unit) AS unit,custrecord_swc_itemcode AS item_id,"
        "custrecord_swc_huge AS specification,custrecord_swc_purachse_no AS parent_id "
        "FROM customrecord_swc_delare_detail "
        f"WHERE custrecord_swc_relate_record={declaration_id} ORDER BY id",
    )
    if not lines or any(str(line.get("task_order_id")) != zid for line in lines):
        raise ApiError(409, "NS 子采购明细为空或归属不一致，未生成合同")
    return {
        "ns_id": zid,
        "environment": settings.account,
        "head": record,
        "declaration_id": declaration_id,
        "declaration_no": declarations[0].get("declaration_no") or "",
        "parent": parent,
        "parent_numbers": parent_numbers(ns, parent, reference_id(vendor), lines, units),
        "lines": lines,
        "units": units,
    }


def reference_id(value, *, optional=False):
    if optional and value is None:
        return None
    identity = str(value.get("id", "")) if isinstance(value, dict) else ""
    if not re.fullmatch(r"[1-9][0-9]{0,19}", identity):
        raise ApiError(502, "NS 合同关联记录缺少有效内部 ID，未生成合同")
    return identity


def read_stamp_url(ns, filename):
    # 文件名由 source 的已核实公司配置提供，只构造精确只读查询。
    escaped = filename.replace("'", "''")
    rows = read_suiteql_rows(ns, f"SELECT id,url FROM file WHERE name='{escaped}' ORDER BY id")
    if len(rows) != 1 or not rows[0].get("url"):
        raise ApiError(409, "NS 合同印章文件不唯一、不可见或没有可用地址")
    return rows[0]["url"], str(rows[0]["id"])


def read_stamp_image(ns, url):
    """仅接收 service 已按账套及文件 ID 核实的印章 URL，不携带 M2M 令牌。"""
    try:
        with ns.client.stream("GET", url, follow_redirects=False, timeout=30) as response:
            if not response.is_success:
                raise ApiError(502, "NS 公司印章读取失败，未生成合同")
            parts, size = [], 0
            for part in response.iter_bytes():
                size += len(part)
                if size > 2 * 1024 * 1024:
                    raise ApiError(502, "NS 公司印章超过读取上限")
                parts.append(part)
        content = b"".join(parts)
        with Image.open(BytesIO(content)) as image:
            if image.format != "PNG" or max(image.size) > 4096:
                raise ApiError(502, "NS 公司印章不是有效 PNG 图片")
            image.verify()
        return content
    except (httpx.HTTPError, OSError, ValueError, UnidentifiedImageError):
        raise ApiError(502, "NS 公司印章读取或校验失败，未生成合同") from None
