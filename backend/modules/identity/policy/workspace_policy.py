"""业务访问与人员分工独立。菜单和每次 HTTP 请求复用同一份后端策略。"""

from backend.core.errors import ApiError

from .api_page_policy import required_pages

LINES = ("trade", "ecommerce")
TRADE_ONLY = {"finance", "settlement"}
POOL = {"invoices", "match"}
FINANCE = {"admin", "finance_manager", "finance"}
PURCHASE = {"purchase_manager", "purchaser"}
# 浏览器原生的 a/img 下载没有自定义请求头。仅这些单一归属的只读文件允许推断外贸端。
TRADE_FILES = {
    f"/api/settlement/{collection}/{{batch_id}}/{suffix}"
    for collection in ("batches", "direct-documents", "direct-document-groups")
    for suffix in ("bills/{bill_id}/file", "contracts/{contract_id}/file", "package")
} | {
    "/api/settlement/batches/{batch_id}/bank-slip/file",
    "/api/settlement/parties/{party_id}/stamp",
    "/api/settlement/receivables/{number}/originals/{index}",
}
CUSTOMS_IMPORTS = {
    "/api/review/customs-receipts/import",
    "/api/review/customs-receipts/imports",
    "/api/review/customs-receipts/import-history",
}
INVOICE_UPLOAD = "/api/matching/invoice-files/upload"
# 重新匹配默认作用于两端全部回执，不随财务导入放开。
CUSTOMS_REMATCH = "/api/review/customs-receipts/rematch"


def workspace(roles, grants, pages):
    admin = "admin" in roles
    if not isinstance(grants, list) or any(line not in LINES for line in grants):
        grants = []
    lines = list(LINES) if admin else [line for line in LINES if line in grants]
    pool = bool(lines and FINANCE.intersection(roles))
    both = len(lines) == 2
    global_pages = [page for page in pages if page == "access" or (page == "sync" and both)]
    by_line = {}
    for line in lines:
        by_line[line] = [
            page
            for page in pages
            if (page not in TRADE_ONLY or line == "trade")
            and (page != "ecommerce-finance" or line == "ecommerce")
            and (page not in POOL or pool)
            and (page != "sync" or both)
        ]
    visible = set(global_pages).union(*by_line.values())
    return {
        "accessLines": lines,
        "pagesByLine": by_line,
        "pages": [page for page in pages if page in visible],
        "canUseInvoicePool": pool,
        # 采购只能从开票任务详情上传本任务范围内的发票原件，不因此取得共享发票池或比对权限。
        "canUploadTaskInvoices": bool(lines)
        and "invoice-followup" in pages
        and (pool or bool(PURCHASE.intersection(roles))),
        # 财务角色有任一端授权即可导入本端抬头的回执；其他角色仍须双端授权。
        "canImportCustoms": (both or pool) and "customs-match" in pages,
        "canManageAccess": "access" in global_pages,
    }


def request_line(user, method, route, selected):
    if route == "/api/session" or user["kind"] == "service":
        return None
    required = set(required_pages(method, route) or ())
    if required == {"access"}:
        return None
    lines = user["accessLines"]
    if not lines or (selected is not None and selected not in lines):
        raise ApiError(403, "未获该业务端授权，请联系系统管理员")
    if route in CUSTOMS_IMPORTS and not user["canImportCustoms"]:
        raise ApiError(403, "导入海关回执需要海关比对页面权限，并具备财务角色或双端授权")
    if route == CUSTOMS_REMATCH and len(lines) != 2:
        raise ApiError(403, "重新匹配海关回执需要双端授权")
    if route.startswith("/api/sync/lemon/") and not user["canUseInvoicePool"]:
        raise ApiError(403, "仅财务人员可操作共享发票池")
    # 路由层看不到请求体；没有共享池权限时必须携带任务范围，由上传接口继续校验。
    if route == INVOICE_UPLOAD and not (user["canUseInvoicePool"] or user["canUploadTaskInvoices"]):
        raise ApiError(403, "仅财务人员和采购人员可上传发票文件")
    if selected is None and method == "GET" and route in TRADE_FILES:
        if "trade" not in lines:
            raise ApiError(403, "结汇文件仅限外贸端")
        selected = "trade"
    if selected is None:
        if len(lines) == 1:
            selected = lines[0]
        elif any(role["code"] == "admin" for role in user["roles"]):
            # 兼容管理员既有无请求头的运维调用。网页始终明确指定当前端。
            return None
        else:
            raise ApiError(403, "请选择当前业务端")
    if not required.intersection(user["pagesByLine"][selected]):
        raise ApiError(403, "当前业务端没有此页面权限")
    # 电商账单查询只能经已核实物流 PO 的回写任务发起，不能任意指定供应商和 NS 单号。
    if selected != "trade" and route.startswith("/api/source/vendor-bills"):
        raise ApiError(403, "电商账单请从对应回写任务查询")
    return selected
