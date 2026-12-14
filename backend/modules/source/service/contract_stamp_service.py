"""只允许系统管理员维护采购合同印章。"""

import base64
from binascii import Error
from datetime import UTC, datetime
from io import BytesIO

from PIL import Image, UnidentifiedImageError
from sqlalchemy.exc import SQLAlchemyError

from backend.core.errors import ApiError
from backend.core.write_lock import transaction

from ..dao import contract_stamp_dao as dao
from ..dto.contract_stamp_dto import MAX_BYTES
from ..vo.contract_stamp_vo import ContractStamp, ContractStampList

READ_ERROR = "印章配置暂时无法读取，请检查业务数据库及迁移状态"


def _png(value):
    try:
        content = base64.b64decode(value, validate=True)
        if len(content) > MAX_BYTES:
            raise ApiError(413, "印章图片不能超过 2 MB")
        with Image.open(BytesIO(content), formats=["PNG"]) as image:
            if max(image.size) > 1600 or image.is_animated:
                raise ApiError(422, "请上传边长不超过 1600 像素的静态 PNG 图片")
            image.load()
    except (Error, UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError):
        raise ApiError(422, "印章图片无法读取，请重新选择 PNG 文件") from None
    return content


class ContractStampService:
    def __init__(self, engine, require_admin):
        self.engine, self.require_admin = engine, require_admin

    def browse(self, actor):
        self.require_admin(actor)
        if self.engine is None:
            raise ApiError(503, READ_ERROR)
        try:
            with self.engine.connect() as connection:
                return ContractStampList(items=[ContractStamp(**row) for row in dao.listing(connection)])
        except SQLAlchemyError:
            raise ApiError(503, READ_ERROR) from None

    def save(self, body, actor):
        self.require_admin(actor)
        if self.engine is None:
            raise ApiError(503, READ_ERROR)
        content = _png(body.content)
        now = datetime.now(UTC).replace(tzinfo=None)
        try:
            with transaction(self.engine, "source.contract_stamps") as connection:
                current = dao.revision(connection, body.title) or 0
                if current != body.revision:
                    raise ApiError(409, "该抬头的印章配置已变化，请刷新后重试")
                dao.save(connection, body.title, current, content, actor, now)
        except SQLAlchemyError:
            raise ApiError(503, "印章配置保存失败，请检查业务数据库及迁移状态") from None
        return ContractStamp(title=body.title, revision=current + 1, updated_at=now)

    def preview(self, title, actor):
        self.require_admin(actor)
        content = self.read(title)
        if not content:
            raise ApiError(404, "该抬头尚未上传印章")
        return content

    def read(self, title):
        """供同模块的外贸合同生成精确读取。"""
        if self.engine is None:
            raise ApiError(503, READ_ERROR)
        try:
            with self.engine.connect() as connection:
                return dao.by_titles(connection, [title]).get(title)
        except SQLAlchemyError:
            raise ApiError(503, READ_ERROR) from None
