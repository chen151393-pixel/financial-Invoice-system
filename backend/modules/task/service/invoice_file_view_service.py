"""查看任务关联的进项发票原件：按当前有效分配核对范围，再从共享盘只读取回。"""

from sqlalchemy.exc import SQLAlchemyError

from backend.core.errors import ApiError

from ..dao import task_dao, task_line_dao
from .task_service import READ_ERROR

MEDIA_TYPES = (
    (b"%PDF-", "application/pdf"),
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
)


class InvoiceFileViewService:
    def __init__(self, engine, archive, reader):
        self.engine, self.archive, self.reader = engine, archive, reader

    def read(self, task_id, file_id):
        """返回 (文件名, 媒体类型, 内容)；共享盘读取不占用数据库连接。"""
        try:
            with self.engine.connect() as connection:
                line, file = self._find(connection, task_id, file_id)
        except SQLAlchemyError:
            raise ApiError(503, READ_ERROR) from None
        content = self.archive.read_file(line, file["archive_path"], file["sha256"])
        media = next((value for head, value in MEDIA_TYPES if content.startswith(head)), None)
        if media is None:
            raise ApiError(409, "该文件不是 PDF、JPG 或 PNG，无法预览，请到共享盘查看")
        return file["filename"], media, content

    def _find(self, connection, task_id, file_id):
        task = task_dao.get(connection, task_id)
        if not task:
            raise ApiError(404, "开票任务不存在")
        line, origin = task["business_line"], task["customs_declaration_id"]
        lines = sorted({row["purchase_line_id"] for row in task_line_dao.by_tasks(connection, [task_id])})
        found = self.reader(
            connection,
            lines,
            [origin] if line == "trade" else [],
            [task["logistics_declaration_id"]] if line == "ecommerce" else [],
        )
        for invoice in found:
            for file in invoice["files"].values():
                if file["id"] == file_id:
                    return line, file
        raise ApiError(404, "该发票文件已不属于此任务，请刷新详情后重试")
