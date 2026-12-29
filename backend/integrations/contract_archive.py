"""采购合同共享盘归档；先完整写临时文件，再无覆盖地发布。

外贸：<挂载根目录>/<可选业务目录>/<YYYY年MM月>/<CD号_真实报关单号>/<子采购单号>_<供应商>_<真实报关单号>.xlsx（兼容既有 PDF、XLS），
月份取 NS 报关单创建时间（中国时间）。同一报关单的其他单据以后放入同一文件夹，文件名以单据类型开头区分。
"""

import hashlib
import os
import re
import uuid
from datetime import timedelta, timezone
from pathlib import Path

from backend.core.config import DEFAULT_ECOMMERCE_SUBDIR
from backend.core.errors import ApiError
from backend.core.names import supplier_filename_name

CHINA_TIME = timezone(timedelta(hours=8))
MAX_READ_BYTES = 20 * 1024 * 1024


def _clean(value):
    clean = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value or "").strip().rstrip(". ")
    return "" if clean in {".", ".."} else clean


def _bounded(name, message):
    if len(name.encode("utf-16-le")) // 2 > 240:
        raise ApiError(409, message)
    return name


def contract_filename(order_number, supplier, declaration_no, extension=".pdf"):
    if extension not in {".pdf", ".xls", ".xlsx"}:
        raise ApiError(409, "不支持的子采购合同格式")
    parts = [_clean(order_number), _clean(supplier), _clean(declaration_no)]
    if not all(parts):
        raise ApiError(409, "子采购单编号、供应商名称或真实报关单号缺失，无法生成合同文件名")
    return _bounded(
        "_".join(parts) + extension, "合同文件名过长，请核对子采购单编号、供应商名称及真实报关单号"
    )


def document_filename(label, record_no, index=1, count=1, extension=".pdf"):
    """报关资料、回签合同等：<单据类型>_<编号>[_序号]<扩展名>。"""
    number = _clean(record_no)
    if not number:
        raise ApiError(409, f"{label}缺少编号，无法生成文件名")
    suffix = f"_{index}" if count > 1 else ""
    return _bounded(f"{label}_{number}{suffix}{extension}", f"{label}文件名过长，请核对编号")


def declaration_folder(record_no, declaration_no):
    parts = [_clean(record_no), _clean(declaration_no)]
    if not all(parts):
        raise ApiError(409, "报关单缺少 CD 编号或真实报关单号，无法确定归档文件夹；请在 NS 补齐后重新同步")
    return _bounded("_".join(parts), "报关单文件夹名过长，请核对 CD 编号及真实报关单号")


def month_folder(created_at):
    """created_at 为 UTC 无时区时间；按中国时间取月份。"""
    if created_at is None:
        raise ApiError(409, "报关单缺少 NS 创建时间，无法确定归档月份；请重新同步该报关单后重试")
    day = created_at.replace(tzinfo=timezone.utc).astimezone(CHINA_TIME)
    return f"{day.year}年{day.month:02d}月"


def ecommerce_folder(head, subdir=DEFAULT_ECOMMERCE_SUBDIR):
    day = head.get("export_on")
    parts = [_clean(head.get(key)) for key in ("container_no", "company", "record_no")]
    if not day or not all(parts):
        raise ApiError(409, "电商归档缺少出口日期、柜号、报关抬头或真实报关单号，请核对海关回执与物流资料")
    name = _bounded("_".join(parts), "电商归档目录名称过长，请核对柜号、抬头及报关单号")
    return subdir / f"{day.year}年{day.month:02d}月" / name


def ecommerce_signed_filename(head, order, extension):
    parts = [head["container_no"], supplier_filename_name(order["supplier_name"]), order["order_no"]]
    names = [_clean(part) for part in parts]
    if not all(names):
        raise ApiError(409, "电商回签合同缺少柜号、供应商或子采购单号")
    return _bounded("_".join(names) + extension, "电商回签合同文件名过长")


def require_cifs_mount(path):
    """取实际覆盖目标目录的最深挂载，防止隧道未恢复时误写本地磁盘。"""
    mounts = []
    for line in Path("/proc/self/mountinfo").read_text(encoding="utf-8").splitlines():
        before, after = line.split(" - ", 1)
        mount = Path(re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), before.split()[4]))
        if path.is_relative_to(mount):
            mounts.append((len(mount.parts), after.split()[0]))
    if not mounts or max(mounts, key=lambda row: row[0])[1] not in {"cifs", "smb3"}:
        raise ApiError(503, "归档目录未挂载 CIFS/SMB 共享盘，未写入；请检查挂载后重试")


class ContractArchive:
    @classmethod
    def from_settings(cls, settings):
        return cls(
            settings.subpo_archive_root,
            settings.ecommerce_archive_root,
            trade_subdir=settings.subpo_archive_subdir,
            ecommerce_subdir=settings.ecommerce_archive_subdir,
            require_cifs=settings.archive_require_cifs,
        )

    def __init__(
        self,
        root,
        ecommerce_root=None,
        *,
        trade_subdir=Path(),
        ecommerce_subdir=DEFAULT_ECOMMERCE_SUBDIR,
        require_cifs=False,
    ):
        self.trade_subdir = Path(trade_subdir)
        self.ecommerce_subdir = Path(ecommerce_subdir)
        self.require_cifs = require_cifs
        self.ecommerce_root = Path(ecommerce_root) if ecommerce_root else None
        self.root = Path(root) if root else None

    def configured(self, line=None):
        if line == "ecommerce":
            return self.ecommerce_root is not None
        return self.root is not None or (line is None and self.ecommerce_root is not None)

    def ensure_available(self, line):
        """写入前确认该业务的共享盘根目录可访问；CIFS 挂载仍在写入时按实际目录校验。"""
        root = self.ecommerce_root if line == "ecommerce" else self.root
        if root is None:
            raise ApiError(503, "对应业务的共享盘尚未配置")
        try:
            available = root.resolve(strict=True).is_dir()
        except OSError:
            available = False
        if not available:
            raise ApiError(503, "共享盘暂时无法访问，请检查网络及挂载")

    def read_file(self, line, path, digest):
        """按登记的绝对路径读取已归档文件，限定在该业务共享盘内并核对校验值，不改动文件。"""
        self.ensure_available(line)
        root = self.ecommerce_root if line == "ecommerce" else self.root
        try:
            target = Path(path).resolve(strict=True)
            if not target.is_relative_to(root.resolve(strict=True)) or not target.is_file():
                raise ApiError(409, "文件的归档位置不在当前共享盘内，请联系管理员核实")
            if target.stat().st_size > MAX_READ_BYTES:
                raise ApiError(409, "文件超过 20 MB，请到共享盘查看")
            content = target.read_bytes()
        except FileNotFoundError:
            raise ApiError(404, "共享盘上找不到该文件，可能已被移动、改名或删除") from None
        except OSError:
            raise ApiError(503, "共享盘上的文件暂时无法读取，请稍后重试") from None
        if hashlib.sha256(content).hexdigest() != digest:
            raise ApiError(409, "共享盘上的文件与归档时不一致，未展示；请人工核对该文件")
        return content

    def save(self, declaration, order_number, supplier, content, extension=".pdf"):
        """子采购合同；返回 (完整路径, 文件名)。"""
        return self.save_file(
            declaration,
            contract_filename(order_number, supplier, declaration.get("declaration_no"), extension),
            content,
        )

    def save_file(self, declaration, filename, content):
        """declaration：{record_no, declaration_no, created_at}；把一个文件存入该报关单文件夹，返回 (完整路径, 文件名)。"""
        if self.root is None:
            raise ApiError(503, "合同共享盘路径尚未配置，合同未归档")
        relative = (
            self.trade_subdir
            / month_folder(declaration.get("created_at"))
            / declaration_folder(declaration.get("record_no"), declaration.get("declaration_no"))
        )
        return self._write(self.root, relative, filename, content)

    def save_ecommerce(self, head, filename, content):
        if self.ecommerce_root is None:
            raise ApiError(503, "电商共享盘路径尚未配置，文件未归档")
        return self._write(
            self.ecommerce_root, ecommerce_folder(head, self.ecommerce_subdir), filename, content
        )

    def _write(self, root, relative, filename, content):
        temporary = None
        digest = hashlib.sha256(content).hexdigest()

        def verify(target):
            if (
                target.stat().st_size != len(content)
                or hashlib.sha256(target.read_bytes()).hexdigest() != digest
            ):
                raise ApiError(
                    409, f"共享盘已存在同名但内容不同的文件（{filename}），未覆盖；请人工核对该文件"
                )

        try:
            root = root.resolve(strict=True)
            if not root.is_dir():
                raise OSError("not a directory")
            folder = (root / relative).resolve()
            if not folder.is_relative_to(root):
                raise ApiError(409, "归档目录超出指定共享盘，未写入")
            if self.require_cifs:
                require_cifs_mount(folder)
            folder.mkdir(parents=True, exist_ok=True)
            target = (folder / filename).resolve()
            if not target.is_relative_to(root) or target.parent != folder.resolve():
                raise ApiError(409, "合同保存路径越出指定共享目录，未写入")
            if target.exists():
                verify(target)
                return str(target), filename
            temporary = folder / f".contract-{uuid.uuid4().hex}.tmp"
            with temporary.open("xb") as output:
                output.write(content)
                output.flush()
                os.fsync(output.fileno())
            try:
                if os.name == "nt":
                    # Windows/SMB 的 rename 在目标已存在时失败，不覆盖另一个下载进程的文件。
                    os.rename(temporary, target)
                else:
                    os.link(temporary, target)
            except FileExistsError:
                verify(target)
            verify(target)
            return str(target), filename
        except OSError:
            raise ApiError(503, "共享盘保存失败，请检查网络及目录写入权限；流程未推进，可重试保存") from None
        finally:
            if temporary is not None:
                try:
                    temporary.unlink(missing_ok=True)
                except OSError:
                    # 只清理本次随机临时文件；共享盘断开时留待管理员清理，不删除正式文件。
                    pass
