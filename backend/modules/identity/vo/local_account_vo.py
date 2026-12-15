"""临时密码只在创建和重置成功时返回，不进入成员列表。"""

from backend.core.dto import StrictModel


class TemporaryCredential(StrictModel):
    id: int
    username: str
    temporaryPassword: str
    expiresAt: str
