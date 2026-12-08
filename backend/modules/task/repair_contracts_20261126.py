"""2026-11-26 指定 16 份子采购合同批量补存入口；默认只预览。"""

import argparse
import json
import os
import sys
import uuid
from collections import Counter
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError

from backend.core.config import load_settings
from backend.core.database import make_business_engine
from backend.core.errors import ApiError
from backend.integrations.contract_archive import ContractArchive
from backend.integrations.netsuite.client import NetSuite
from backend.integrations.netsuite.subpo_contract import connection_settings
from backend.modules.source.public import SourceDirectory, SubpoContractSource

from .service.contract_lock import contract_lock
from .service.contract_recovery_service import ContractRecoveryService, write_json

GROUPS = (
    ("CD000995", "广州吉辉电子设备有限公司", ("YE-JH20260821-P281-2", "YE-JH20260924-P358-1")),
    ("CD001009", "义乌市骏迈机械有限公司", ("YE-JM20260924-P357-1",)),
    ("CD000945", "义乌市骏迈机械有限公司", ("YE-JM20260824-P292-2", "YE-JM20261010-P372-1")),
    ("CD000945", "浙江盛杰杯业有限公司", ("YE-SJ20260930-Z153-1",)),
    ("CD001000", "广州吉辉电子设备有限公司", ("YE-JH20260930-P367-1",)),
    ("CD001000", "瑞万（广东）科技有限公司", ("YE-RW20260930-P366-1",)),
    ("CD000978", "环盛智能（深圳）有限公司", ("YE-HS20260924-P352-1",)),
    (
        "CD000978",
        "广州市江川印花设备有限公司",
        ("YE-JC20260622-P133-3", "YE-JC20260709-P179-2", "YE-JC20260909-P316-1"),
    ),
    ("CD000978", "瑞万（广东）科技有限公司", ("YE-RW20260824-P290-1", "YE-RW20260924-P354-1")),
    ("CD000953", "广州吉辉电子设备有限公司", ("YE-JH20260821-P281-1",)),
    ("CD000977", "杭州富阳雅邦办公设备有限公司", ("YE-YB260916-Y737-1",)),
)
TARGETS = [
    {"recordNo": record, "supplier": supplier, "company": "上海绎色数码科技有限公司", "orderNo": order}
    for record, supplier, orders in GROUPS
    for order in orders
]


def ensure_archive(root):
    if root is None or not root.resolve(strict=True).is_dir():
        raise ApiError(503, "共享目录尚未配置或不可访问")
    if sys.platform == "linux":
        # 生产共享盘通过 CIFS 挂载；避免未挂载时误写容器本地空目录。
        mounted = []
        for line in Path("/proc/self/mountinfo").read_text().splitlines():
            before, after = line.split(" - ", 1)
            mount = Path(before.split()[4].replace("\\040", " ").replace("\\134", "\\"))
            if root.resolve().is_relative_to(mount):
                mounted.append((len(mount.parts), after.split()[0]))
        if not mounted or max(mounted)[1] not in {"cifs", "smb3"}:
            raise ApiError(503, "当前共享目录不在 CIFS/SMB 挂载上，已停止；请先恢复共享盘挂载")


def identity(engine, settings):
    return {
        "host": engine.url.host,
        "port": engine.url.port,
        "database": engine.url.database,
        "archiveRoot": str(settings.subpo_archive_root.resolve()),
    }


def preview(service, run_dir, environment, account):
    path = run_dir / "plan.json"
    if path.exists():
        raise ApiError(409, "该目录已有预览，请直接执行 --apply，或换一个新的 --run-dir")
    run_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    rows = []
    for target in TARGETS:
        try:
            row = service.inspect(target, account)
        except (ApiError, OSError) as error:
            row = {"target": target, "action": "blocked", "reason": safe_error(error)}
        rows.append(row)
        print(
            f"{target['recordNo']} {target['orderNo']}：{row['action']} {row.get('reason', '')}", flush=True
        )
    accounts = sorted({row["account"] for row in rows if "account" in row})
    plan = {
        "version": 1,
        "runId": str(uuid.uuid4()),
        "environment": environment,
        "accounts": accounts,
        "rows": rows,
    }
    write_json(path, plan)
    counts = Counter(row["action"] for row in rows)
    print(
        f"预览：{dict(counts)}；账套：{accounts}；任务数：{len({row['taskId'] for row in rows if 'taskId' in row})}"
    )
    print(f"快照已保存：{path}；未下载 NS 文件，未修改数据库或共享盘。")
    return 2 if counts["blocked"] or len(accounts) != 1 else 0


def safe_error(error):
    if isinstance(error, ApiError):
        return error.message
    if isinstance(error, SQLAlchemyError):
        return "数据库操作失败；如文件已写入，请保留本次目录并用相同命令重跑"
    if isinstance(error, OSError):
        return "文件访问或落盘失败；请检查共享盘及本次证据目录的权限、网络和空间"
    return "本次下载缓存或预览格式不正确，请保留证据并核对，未自动删除文件"


def apply(service, run_dir, environment, operator):
    plan = json.loads((run_dir / "plan.json").read_text(encoding="utf-8"))
    if (
        plan.get("version") != 1
        or plan.get("environment") != environment
        or [row["target"] for row in plan["rows"]] != TARGETS
        or any(row["action"] == "blocked" for row in plan["rows"])
        or len(plan.get("accounts", [])) != 1
    ):
        raise ApiError(409, "预览环境、名单或匹配结果不符，请使用新目录重新预览")
    uuid.UUID(plan["runId"])
    results = []
    for row in plan["rows"]:
        target = row["target"]
        try:
            result = service.recover(row, run_dir, plan["runId"], operator)
        except (ApiError, OSError, SQLAlchemyError, ValueError, KeyError) as error:
            result = {"status": "failed", "reason": safe_error(error)}
        results.append({"target": target, **result})
        # 每项完成即落盘；中断后复用同一份 PDF/XLSX 候选原件，不重新生成改变摘要。
        write_json(
            run_dir / "results.json", {"runId": plan["runId"], "operator": operator, "results": results}
        )
        print(
            f"{target['recordNo']} {target['orderNo']}：{result['status']} {result.get('reason', '')}",
            flush=True,
        )
        if result["status"] == "failed":
            print("已停止后续处理。排除原因后用相同 --run-dir 和 --apply 命令重跑；已修复项会跳过。")
            return 2
    print(f"处理完成：{dict(Counter(row['status'] for row in results))}；结果：{run_dir / 'results.json'}")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--run-dir", type=Path, required=True, help="本次预览、原记录及候选合同证据的持久目录"
    )
    parser.add_argument("--account", default="", help="预览可限定来源账套；同单号跨账套时必须指定")
    parser.add_argument("--apply", action="store_true", help="执行该目录中已预览的固定 16 份合同")
    parser.add_argument("--operator", default="", help="实际执行人的姓名，仅用于运维留痕")
    args = parser.parse_args()
    if args.apply and not 1 <= len(args.operator.strip()) <= 100:
        parser.error("--apply 时须填写 --operator，长度 1–100 字")
    os.umask(0o077)
    settings = load_settings()
    if not settings.business_database_url:
        parser.error("尚未配置业务数据库")
    engine = make_business_engine(settings.business_database_url)
    ns = None
    try:
        ensure_archive(settings.subpo_archive_root)
        run_dir = args.run_dir.resolve()
        if run_dir.is_relative_to(settings.subpo_archive_root.resolve()):
            raise ApiError(409, "--run-dir 请使用 data 下的持久目录，不要放在共享盘中")
        ns = NetSuite(connection_settings(settings))
        contracts = SubpoContractSource(ns)
        if reason := contracts.unavailable_reason():
            raise ApiError(503, reason)
        service = ContractRecoveryService(
            engine, SourceDirectory(engine), contracts, ContractArchive(settings.subpo_archive_root)
        )
        # 同一运维计划互斥，同时保留每份合同与网页/后台共用的互斥锁。
        with contract_lock(engine, "recovery:" + str(run_dir)) as acquired:
            if not acquired:
                raise ApiError(409, "同目录的修复正在运行，请勿并行启动")
            environment = identity(engine, settings)
            if args.apply:
                return apply(service, run_dir, environment, args.operator.strip())
            return preview(service, run_dir, environment, args.account)
    except (ApiError, OSError, SQLAlchemyError, ValueError, KeyError) as error:
        print(safe_error(error), file=sys.stderr)
        return 2
    finally:
        if ns is not None:
            ns.close()
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
