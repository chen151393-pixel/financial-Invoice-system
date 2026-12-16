"""共享盘命名、不可覆盖与路径边界：月份/CD号_真实报关单号/子采购单号_供应商_真实报关单号.pdf。"""

import hashlib
from datetime import date, datetime
from pathlib import Path

import pytest
from backend.core.config import load_settings
from backend.core.errors import ApiError
from backend.integrations.contract_archive import ContractArchive, contract_filename, declaration_folder
from backend.modules.settlement.service.declaration_files import DeclarationFiles
from backend.modules.task.service.delivery_snapshot import read_files

PDF = b"%PDF-1.4\nexample\n%%EOF"
# NS 创建时间按 UTC 保存；中国时间 2026-09-01 00:30，归档月份 2026年09月
DECLARATION = {
    "record_no": "CD000870",
    "declaration_no": "REAL870",
    "created_at": datetime(2026, 8, 31, 16, 30),
}


def test_month_declaration_folder_contract_name_and_same_content_reuse(tmp_path):
    archive = ContractArchive(tmp_path)
    path, name = archive.save(DECLARATION, "YE-HH20260422-X1004-1", "浙江洪皓工贸有限公司", PDF)
    assert name == "YE-HH20260422-X1004-1_浙江洪皓工贸有限公司_REAL870.pdf"
    target = Path(path)
    assert target.parent.name == "CD000870_REAL870" and target.parent.parent.name == "2026年09月"
    original = target.stat().st_mtime_ns
    assert archive.save(DECLARATION, "YE-HH20260422-X1004-1", "浙江洪皓工贸有限公司", PDF)[0] == path
    assert target.stat().st_mtime_ns == original
    second = Path(archive.save(DECLARATION, "SECOND", "供应商", PDF)[0])
    assert second.parent == target.parent  # 同一报关单的合同放在同一文件夹
    assert [p.name for p in tmp_path.iterdir()] == ["2026年09月"]
    assert not list(tmp_path.rglob("*.tmp"))


def test_same_name_different_content_never_overwrites(tmp_path):
    archive = ContractArchive(tmp_path)
    path, _ = archive.save(DECLARATION, "SUB-1", "供应商", PDF)
    with pytest.raises(ApiError) as error:
        archive.save(DECLARATION, "SUB-1", "供应商", PDF + b"different")
    assert error.value.status == 409
    assert Path(path).read_bytes() == PDF


def test_missing_share_is_not_created_and_bad_names_cannot_escape(tmp_path):
    root = tmp_path / "offline-share"
    with pytest.raises(ApiError) as error:
        ContractArchive(root).save(DECLARATION, "SUB-1", "供应商", PDF)
    assert error.value.status == 503 and not root.exists()
    assert contract_filename("../SUB:1", "公司/部门*", "REAL:870") == ".._SUB_1_公司_部门__REAL_870.pdf"
    assert declaration_folder("../CD:1", "..\\REAL") == ".._CD_1_.._REAL"
    with pytest.raises(ApiError):
        contract_filename("", "公司", "REAL870")


@pytest.mark.parametrize(
    ("field", "reason"),
    [("created_at", "NS 创建时间"), ("declaration_no", "真实报关单号"), ("record_no", "CD 编号")],
)
def test_missing_declaration_head_is_refused_without_guessing(tmp_path, field, reason):
    archive = ContractArchive(tmp_path)
    with pytest.raises(ApiError, match=reason) as error:
        archive.save({**DECLARATION, field: None}, "SUB-1", "供应商", PDF)
    assert error.value.status == 409
    assert not list(tmp_path.iterdir())


ECOMMERCE = {
    "container_no": "1836",
    "company": "上海毅烁供应链管理有限公司",
    "record_no": "223120260005227144",
    "export_on": date(2026, 11, 20),
}


def test_independent_archive_subdirectories_and_legacy_reads(tmp_path):
    trade, mall = tmp_path / "外贸", tmp_path / "电商"
    trade.mkdir()
    mall.mkdir()
    env = {"NETSUITE_SUBPO_ARCHIVE_ROOT": str(trade), "ECOMMERCE_ARCHIVE_ROOT": str(mall)}
    old = ContractArchive.from_settings(load_settings(env))
    original, filename = old.save(DECLARATION, "采购单", "供应商", PDF)
    ec = Path(old.save_ecommerce(ECOMMERCE, "回签.pdf", PDF)[0])
    assert Path(original).parent == trade / "2026年09月" / "CD000870_REAL870"
    ec_folder = Path("2026年11月") / "1836_上海毅烁供应链管理有限公司_223120260005227144"
    assert ec.parent == mall / "开票资料" / ec_folder

    env.update(NETSUITE_SUBPO_ARCHIVE_SUBDIR=r"采购部\退税合同", ECOMMERCE_ARCHIVE_SUBDIR="财务部/开票资料")
    settings = load_settings(env)
    archive = ContractArchive.from_settings(settings)
    path = Path(archive.save(DECLARATION, "采购单2", "供应商", PDF)[0])
    assert path.parent == trade / "采购部" / "退税合同" / "2026年09月" / "CD000870_REAL870"
    assert Path(archive.save_file(DECLARATION, "报关单.pdf", PDF)[0]).parent == path.parent
    for name in ("回签.pdf", "发票_12345678.pdf"):
        saved = Path(archive.save_ecommerce(ECOMMERCE, name, PDF)[0])
        assert saved.parent == mall / "财务部" / "开票资料" / ec_folder
    assert ec.read_bytes() == PDF
    assert archive.root == settings.subpo_archive_root == trade
    digest = hashlib.sha256(PDF).hexdigest()
    doc = dict(
        purchase_order_id=1, status="archived", archive_path=original, filename=filename, sha256=digest
    )
    data = {"task": {"business_line": "trade"}, "lines": [{"purchase_order_id": 1}], "documents": [doc]}
    assert read_files(data, settings.subpo_archive_root)[1] == [PDF]
    assert DeclarationFiles(settings.subpo_archive_root).read({"path": original, "sha256": digest}) == (
        PDF,
        "",
    )

    env.update(ECOMMERCE_ARCHIVE_SUBDIR="")
    direct = ContractArchive.from_settings(load_settings(env))
    assert Path(direct.save_ecommerce(ECOMMERCE, "回签.pdf", PDF)[0]).parent == mall / ec_folder


@pytest.mark.parametrize("key", ["NETSUITE_SUBPO_ARCHIVE_SUBDIR", "ECOMMERCE_ARCHIVE_SUBDIR"])
@pytest.mark.parametrize(
    "value",
    [
        "../其他盘",
        "/tmp",
        r"\\共享盘\合同",
        r"X:\合同",
        r"合同\..\发票",
        "合同//子目录",
        "a/.",
        "CON",
        "a:附件",
    ],
)
def test_reject_invalid_subdirectory_at_startup(key, value):
    with pytest.raises(ValueError, match=key):
        load_settings({key: value})


def test_cifs_guard_blocks_unmounted_root_and_nested_local_mount(tmp_path, monkeypatch):
    root = tmp_path / "shared folder"
    root.mkdir()
    env = {
        "NETSUITE_SUBPO_ARCHIVE_ROOT": str(root),
        "ECOMMERCE_ARCHIVE_ROOT": str(root),
        "ARCHIVE_REQUIRE_CIFS": "true",
    }
    archive = ContractArchive.from_settings(load_settings(env))
    mount = root.resolve().as_posix().replace(" ", r"\040")
    info = ["1 0 0:1 / / rw - overlay overlay rw"]
    monkeypatch.setattr(Path, "read_text", lambda self, **kw: "\n".join(info))
    with pytest.raises(ApiError, match="CIFS"):
        archive.save_file(DECLARATION, "合同.pdf", PDF)
    assert not list(root.iterdir())
    info.append(f"2 1 0:2 / {mount} rw - cifs //host/share rw")
    archive.save_file(DECLARATION, "合同.pdf", PDF)
    info.append(f"3 2 0:3 / {mount}/开票资料 rw - ext4 /dev/example rw")
    with pytest.raises(ApiError, match="CIFS"):
        archive.save_ecommerce(ECOMMERCE, "回签.pdf", PDF)
    assert not (root / "开票资料").exists()
