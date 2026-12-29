"""按进项票原始来源重新核实授权，不使用同步页面当前选择的账套。"""

from backend.core.errors import ApiError

from ..dao import lemon_binding_dao
from ..policy.lemon_batch_policy import binding_key
from ..policy.lemon_binding_policy import configuration_reason
from ..policy.lemon_detail_policy import account_namespace


class LemonAttachmentService:
    def __init__(self, accounts):
        self.accounts = accounts
        self.binding = accounts.binding

    def _bound(self):
        with self.accounts.engine.connect() as connection:
            row = lemon_binding_dao.get(connection, self.binding.system_scope())
        if not row or row["status"] != "bound":
            # 绑定影响全部发票且可由管理员恢复，按服务不可用处理，不当作单张发票的问题。
            raise ApiError(503, "柠檬云绑定未生效")
        return row

    def download(self, invoice):
        settings = self.binding.settings
        reason = configuration_reason(settings)
        if reason:
            raise ApiError(503, reason)
        row = self._bound()
        client = self.accounts.client
        token = client.user_token(row["mobile"])
        pro = invoice["source"] == "lemon_professional"
        authorized = self.accounts.authorized_accounts(token)
        matches = [
            account["asid"]
            for account in authorized
            if (account["edition"] == "professional") == pro
            and account_namespace(settings.lemon_host, account["asid"], pro) == invoice["lemon_account"]
        ]
        if len(matches) != 1:
            raise ApiError(403, "当前绑定未唯一授权该发票的原账套")
        result = client.invoice_attachment(token, matches[0], invoice, professional=pro)
        if binding_key(self._bound()) != binding_key(row):
            raise ApiError(503, "下载期间柠檬云绑定已变化")
        return result
