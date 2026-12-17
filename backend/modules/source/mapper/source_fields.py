"""持久来源字段清单，保留业务映射、离线重建和审计所需原值。"""

RECORD_IDENTITY = {"id", "name", "isInactive", "isinactive", "lastModifiedDate", "lastmodifieddate"}
HEAD_FIELDS = {
    "customs": {"created"},
    "purchase": {
        "custrecord_swc_subpo_baoguannum",
        "custrecord_swc_subpo_class",
        "custrecord_swc_subpo_mainpo",
        "custrecord_swc_subpo_plnum",
        "custrecord_swc_subpo_so",
    },
}
LINE_FIELDS = {
    "customs": {
        "custrecord_swc_relate_record",
        "custrecord_swc_company",
        "custrecord_swc_delare_name",
        "custrecord_swc_goods_place",
        "custrecord_swc_delare_unit",
        "custrecord_swc_delare_quantity",
        "custrecord_swc_packing_no",
        "custrecord_swc_purachse_no",
        "custrecord_swc_salesorder_number",
    },
    "purchase": {
        "custrecord_swc_subpo_main",
        "custrecord_swc_subpo_item_item",
        "custrecord_swc_subpo_item_mainpo_lineid",
        "custrecord_swc_subpo_item_ifreqid",
        "custrecord_swc_subpo_item_solineid",
        "custrecord_swc_subpo_item_bgname",
        "custrecord_swc_subpo_item_bgunit",
        "custrecord_swc_subpo_item_bgqty",
    },
}
PARENT_FIELDS = {
    "id",
    "tranid",
    "supplierid",
    "suppliername",
    "currency",
    "currencyname",
    "currencysymbol",
    "exchangerate",
}


def keep_fields(record, wanted):
    return {key: value for key, value in record.items() if key in wanted}


def record_fields(spec, linked):
    configured = {getattr(spec, key, None) for key in ("pl", "company", "customs", "parent")}
    return (
        RECORD_IDENTITY | linked | configured | set(spec.fields.values()) | set(spec.storage_fields.values())
    )


def record_values(record, wanted):
    # NS 引用的业务值只有内部 ID 和展示名称。引用链接由 NS 按需提供。
    return {
        key: keep_fields(value, {"id", "refName"}) if isinstance(value, dict) else value
        for key, value in record.items()
        if key in wanted
    }


def saved_page(page, kind, config):
    """同步结果保留当前界面需要的单据字段，避免运行历史再保存一份外部整单。"""
    name = "customs" if kind == "customs-declarations" else "purchase"
    fields = record_fields(getattr(config, name), HEAD_FIELDS[name])
    return {
        **page,
        "rows": [{**row, "record": record_values(row.get("record") or {}, fields)} for row in page["rows"]],
    }
