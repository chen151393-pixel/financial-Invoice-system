"""旧物流来源的只读审核范围摘要；不推断或自动建立新旧 ID 映射。"""

import hashlib
import json

from backend.integrations.logistics.contract import LEGACY_PROTOCOL

from ..dao import logistics_declaration_dao as dao


def logistics_legacy_state(connection, scope):
    count, digest = 0, hashlib.sha256()
    for row in dao.legacy_evidence(connection, scope, LEGACY_PROTOCOL):
        digest.update(json.dumps(list(row), ensure_ascii=False).encode() + b"\n")
        count += 1
    return {"count": count, "digest": digest.hexdigest()}
