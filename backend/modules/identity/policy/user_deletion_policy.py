"""本地人员删除资格与确认版本。"""

import hashlib

from .login_policy import feishu_user_id

OUT_OF_SCOPE = "已不在同步范围内"
DELETED = "已从本地人员列表删除"


def deletion_action(user, scoped, actor):
    if user["user_id"] == feishu_user_id(actor):
        return {"allowed": False, "reason": "不能删除当前登录账号", "requestId": None}
    if scoped and user["inactive_reason"] != OUT_OF_SCOPE:
        return {"allowed": False, "reason": "仅可删除已不在同步范围内的成员", "requestId": None}
    # 同一操作者对同一人员版本的删除共用请求号。同步、授权或分工变化都会更新此版本。
    snapshot = f"{actor}:{user['id']}:{user['updated_at'].isoformat()}:{scoped}"
    return {"allowed": True, "reason": None, "requestId": hashlib.sha256(snapshot.encode()).hexdigest()}
