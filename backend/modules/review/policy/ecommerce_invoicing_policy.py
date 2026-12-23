"""按已确认的电商采购主体决定是否放行开票。"""

from backend.core.names import normalize_name

INVOICING_TITLES = (
    "上海毅烁供应链管理有限公司",
    "上海绎视数码科技有限公司",
    "上海绎色数码科技有限公司",
    "上海泽尔电子商务有限公司",
)
_TITLES = {normalize_name(title): title for title in INVOICING_TITLES}
_EXEMPT = {
    normalize_name("HONGKONG C-B CONNECT LIMITED"),
    normalize_name("YESION INTERNATIONAL TRADING(HK) LIMITED"),
}
EXEMPT_REASON = "该电商采购抬头无需开票"
UNCONFIGURED_REASON = "该电商采购抬头待确认开票规则"


def ecommerce_invoicing_title(title):
    return _TITLES.get(normalize_name(title))


def ecommerce_invoicing_reason(title):
    key = normalize_name(title)
    if key in _EXEMPT:
        return EXEMPT_REASON
    return "" if key in _TITLES else UNCONFIGURED_REASON


def parent_number_reason(title, issues):
    """需开票的抬头缺马帮自定义单号时拦截财务审核；无需开票或规则待定的抬头不回写 NS，不拦截。"""
    if not issues or not ecommerce_invoicing_title(title):
        return ""
    more = f"等 {len(issues)} 处" if len(issues) > 1 else ""
    return f"物流来源缺少马帮自定义单号（NS 母采购单号），请物流补号后重新审核：{issues[0]}{more}"
