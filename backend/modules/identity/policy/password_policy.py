"""密码派生与比对。只接受本系统签发的参数格式。"""

import hashlib
import hmac
import secrets

from backend.core.errors import ApiError

ITERATIONS = 600_000
PREFIX = f"pbkdf2-sha256${ITERATIONS}$"


def digest(password, salt=None):
    salt = salt or secrets.token_bytes(16)
    derived = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS)
    return PREFIX + salt.hex() + "$" + derived.hex()


def matches(password, encoded):
    # 不存在的用户名也执行相同的派生步骤。
    try:
        salt = bytes.fromhex((encoded or "").split("$")[2])
    except (IndexError, ValueError):
        salt = None
    candidate = digest(password, salt)
    return hmac.compare_digest(candidate.encode(), (encoded or "").encode())


def password_digest(new_password, confirmation, *, current_password=None):
    if not new_password or len(new_password.strip()) < 12 or len(new_password) > 128:
        raise ApiError(400, "新密码请使用 12 至 128 个字符")
    if new_password != confirmation:
        raise ApiError(400, "两次输入的新密码不一致")
    if new_password == current_password:
        raise ApiError(400, "新密码不能与当前密码相同")
    return digest(new_password)
