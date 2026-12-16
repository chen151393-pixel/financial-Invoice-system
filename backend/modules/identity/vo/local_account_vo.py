"""本地账号保存结果。"""

from backend.core.dto import StrictModel


class LocalAccountSaved(StrictModel):
    id: int
    username: str
