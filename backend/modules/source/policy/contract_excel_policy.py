"""NS 合同取数口径与用户 XLSX 模板字段；金额与数量只使用 Decimal。"""

import re
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation, localcontext
from urllib.parse import parse_qs, urlsplit

from backend.core.errors import ApiError

from .currency_policy import currency_code

STAMPS = {
    "上海毅鑫实业有限公司": "001上海毅鑫实业有限公司-合同专用章.png",
    "上海绎视数码科技有限公司": "007上海绎视数码科技有限公司-合同专用章.png",
    "上海绎色数码科技有限公司": "002上海绎色数码科技有限公司-合同专用章.png",
}
CENT = Decimal("0.01")


def text(value):
    if isinstance(value, dict):
        return str(value.get("refName") or "")
    return "" if value is None else str(value)


def number(value):
    if isinstance(value, (float, bool)) or value is None or value == "":
        raise ApiError(409, "合同明细数量或含税金额缺失、精度无效，未生成合同")
    try:
        parsed = Decimal(value)
        if not parsed.is_finite() or parsed.copy_abs() >= Decimal("1e13"):
            raise InvalidOperation
        return parsed
    except (InvalidOperation, ValueError, TypeError):
        raise ApiError(409, "合同明细数量或含税金额无效，未生成合同") from None


def money(value):
    return format(value.quantize(CENT, rounding=ROUND_HALF_UP), ".2f")


def amount_upper(value):
    """人民币大写；修正原 NS 模板在零金额及跨万、亿零位上的输出。"""
    rounded = value.copy_abs().quantize(CENT, rounding=ROUND_HALF_UP)
    if not rounded:
        return "零元整"
    whole, fraction = format(rounded, ".2f").split(".")
    digits = "零壹贰叁肆伍陆柒捌玖"
    groups = []
    integer = int(whole)
    while integer:
        groups.append(integer % 10000)
        integer //= 10000
    result, gap = "", False
    for index in range(len(groups) - 1, -1, -1):
        group = groups[index]
        if group == 0:
            gap = bool(result)
            continue
        if result and (gap or group < 1000):
            result += "零"
        part, zero = "", False
        for position, unit in [(3, "仟"), (2, "佰"), (1, "拾"), (0, "")]:
            digit = group // (10**position) % 10
            if digit:
                part += ("零" if zero else "") + digits[digit] + unit
                zero = False
            elif part:
                zero = True
        result += part + ("", "万", "亿", "万亿")[index]
        gap = False
    result = (result or "零") + "元"
    if fraction[0] != "0":
        result += digits[int(fraction[0])] + "角"
    if fraction[1] != "0":
        result += ("零" if fraction[0] == "0" and whole != "0" else "") + digits[int(fraction[1])] + "分"
    if fraction == "00":
        result += "整"
    return ("负" if value < 0 else "") + result


def day(value):
    if value is None or value == "":
        return "", ""
    try:
        parsed = date.fromisoformat(str(value)[:10])
    except ValueError:
        raise ApiError(409, "NS 母采购单日期无效，未生成合同") from None
    return parsed.isoformat(), "星期" + "一二三四五六日"[parsed.weekday()]


def view(data):
    head, parent = data["head"], data["parent"]
    export_contract_no = text(data.get("export_contract_no")).strip()
    if not export_contract_no:
        raise ApiError(409, "海关编号对应的出口合同号缺失，未生成采购合同")
    # 原模板固定写“总计人民币”，不能把外币或未知币种金额填入人民币合同。
    if currency_code({"currencyname": text(parent.get("currency"))}) != "CNY":
        raise ApiError(409, "合同模板仅支持已核实的人民币母采购单，当前币种未核实或不是人民币")
    if not text(parent.get("tranId")):
        raise ApiError(409, "母采购单编号缺失，未生成合同")
    company = text(parent.get("class")) or text(head.get("custrecord_swc_subpo_class"))
    if company not in STAMPS:
        raise ApiError(409, "该公司尚无已核实的 NS 合同模板及印章，未生成合同")
    units, specifications = {}, {}
    names = {text(row.get("name")) for row in data["lines"]}
    for row in data["units"]:
        name, unit = text(row.get("name")), text(row.get("unit"))
        if name not in names:
            continue
        if name in units and units[name] != unit:
            raise ApiError(409, "同一报关品名存在不同单位，不能按品名合并生成合同")
        units[name] = unit
        item_id, specification = text(row.get("item_id")), text(row.get("specification"))
        if item_id and specification:
            specifications.setdefault((name, item_id), set()).add(specification)
    grouped = {}
    with localcontext() as context:
        context.prec = 40
        for row in data["lines"]:
            name = text(row.get("name"))
            if not name or not units.get(name):
                raise ApiError(409, "子采购明细缺少对应报关品名或单位，未生成合同")
            item = grouped.setdefault(
                name,
                {
                    "declareName": name,
                    "unit": units[name],
                    "quantity": Decimal(0),
                    "amount": Decimal(0),
                    "models": set(),
                    "model_unknown": False,
                },
            )
            item["quantity"] += number(row.get("quantity"))
            item["amount"] += number(row.get("amount"))
            models = specifications.get((name, text(row.get("item_id"))), set())
            if len(models) == 1:
                item["models"].update(models)
            else:
                item["model_unknown"] = True
        if not grouped:
            raise ApiError(409, "子采购合同没有有效明细")
        total = sum((item["amount"] for item in grouped.values()), Decimal(0))
        if total.copy_abs() >= Decimal("1e13"):
            raise ApiError(409, "合同合计超出原 NS 大写金额支持范围，未生成合同")
        items = []
        # NS 原脚本先遍历报关行再填入子采购数量，保留该合同品名顺序。
        ordered = [grouped[name] for name in units if name in grouped]
        for index, item in enumerate(ordered, 1):
            items.append(
                {
                    **item,
                    "number": str(index),
                    "specification": "" if item["model_unknown"] else "、".join(sorted(item["models"])),
                    "packaging": "",
                    "quantity": format(item["quantity"].normalize(), "f"),
                    "amount": money(item["amount"]),
                    "unitPrice": money(item["amount"] / item["quantity"]) if item["quantity"] else "0.00",
                }
            )
        due, week = day(parent.get("dueDate"))
        ordered, _ = day(parent.get("tranDate"))
        return {
            "company": company,
            "stampFilename": STAMPS[company],
            "name": text(head.get("name")),
            "purchaseNumber": "、".join(data.get("parent_numbers") or [text(parent.get("tranId"))]),
            "soNum": export_contract_no,
            "vendorNum": text(head.get("custrecord_swc_subpo_vendor")),
            "gongfdm": text(parent.get("custbody333335")),
            "totalAmount": money(total),
            "totalAmountChinese": amount_upper(total),
            "duedate": due,
            "week": week,
            "Address": re.sub(r"(?i)<br\s*/?>", "\n", text(parent.get("billAddress"))),
            "contacts": text(parent.get("custbody333336")),
            "phone": text(parent.get("custbody333337")),
            "fax": text(parent.get("custbody333350")),
            "trandate": ordered,
            "buyerAddress": "上海市普陀区桃浦镇真南路 1199 弄-8 号楼（T8）-18 层"
            if company == "上海绎色数码科技有限公司"
            else "上海市普陀区祁连山南路2891弄100号C1",
            "buyerContact": "陈慧莉" if company == "上海绎色数码科技有限公司" else "陈小姐 17749760912",
            "buyerPhone": "15121103364"
            if company == "上海绎色数码科技有限公司"
            else "021-64950449 / 64971220",
            "buyerFax": "" if company == "上海绎色数码科技有限公司" else "021-64950449 / 64971220",
            "itemArr": items,
        }


def stamp_url(account, value, file_id):
    if not isinstance(value, str) or not re.fullmatch(r"[1-9][0-9]{0,19}", file_id):
        raise ApiError(502, "NS 合同印章文件身份或地址无效")
    origin = "https://" + account.lower().replace("_", "-") + ".app.netsuite.com"
    url = origin + value if isinstance(value, str) and value.startswith("/core/media/media.nl?") else value
    try:
        parsed = urlsplit(url)
    except ValueError:
        raise ApiError(502, "NS 合同印章地址无效") from None
    if (
        parsed.scheme != "https"
        or parsed.netloc != urlsplit(origin).netloc
        or parsed.path != "/core/media/media.nl"
        or parse_qs(parsed.query).get("id") != [file_id]
    ):
        raise ApiError(502, "NS 合同印章地址与当前账套或文件身份不一致")
    return url
