# 外贸与电商双盘部署及验收

以下命令在 Linux 服务器项目根目录手动执行。已有外贸盘保持原挂载和历史路径。按顺序逐段执行，任何一步失败都先停止。仅修改子目录时直接看第 5 节。

| 业务 | 固定挂载点 | 默认子目录 | 系统自动创建的下一级目录 |
| --- | --- | --- | --- |
| 外贸 | `/mnt/invoice-contracts` | 留空 | NS 创建年月/CD号_真实报关单号 |
| 电商 | `/mnt/ecommerce` | 开票资料 | 出口年月/柜号_报关抬头全称_真实报关单号 |

外贸当前挂载已经指向“采购部/退税发票合同”。重复填写这两层会多建同名目录。子目录只能选在现有挂载点以内。要去上级或同级目录，需要另行规划挂载和历史文件访问，不要直接把原挂载改到上级。

## 1. 核对现有挂载，备份配置

确认部署版本已包含双盘配置代码和迁移 `0091_ecommerce_archives`。子目录配置本身没有新增迁移。未部署新版时可以准备和验证宿主机挂载，暂不重建应用。

```bash
pwd
findmnt -M /mnt/invoice-contracts -o SOURCE,TARGET,FSTYPE
findmnt -M /mnt/ecommerce -o SOURCE,TARGET,FSTYPE
awk '$3=="cifs" {print $1,$2}' /etc/fstab
ss -lnt | grep ':1445 '
test -s .env && test -s compose.override.yaml && test -s /root/.nas-cred && echo '配置文件已找到'
```

首次接入时电商挂载查询可以无结果。若已挂载，核实来源后跳过试挂及重复挂载。确认工作目录和配置后备份，后续步骤保持同一个终端。

```bash
umask 077
backup=$(mktemp -d /root/invoice-archives.XXXXXXXX) &&
  cp -p .env compose.override.yaml /etc/fstab "$backup/" &&
  printf '备份目录 %s\n' "$backup"
```

## 2. 只读试挂电商共享盘

先在公司侧确认隧道的目的 NAS 和凭据授权。监听端口不能证明隧道指向哪台 NAS。以下示例仅适用于两盘共用已确认的同一 NAS、1445 端口和服务账号。若不同，使用已核实的独立端口和电商专用凭据文件。不要在命令行写密码，也不要把密码发到聊天。

```bash
probe=$(mktemp -d /mnt/ecommerce-check.XXXXXXXX) &&
  mount -t cifs '//127.0.0.1/跨境电商-共享硬盘' "$probe" \
    -o ro,port=1445,credentials=/root/.nas-cred,vers=3.0,iocharset=utf8 &&
  findmnt -M "$probe" -o SOURCE,TARGET,FSTYPE &&
  ls -A "$probe" | head
```

核对目录确实是目标电商盘。卸载本次试挂后再继续。

```bash
umount "$probe" && rmdir "$probe"
```

## 3. 挂载及开机恢复

先确认 `/mnt/ecommerce` 未被占用，若已存在须为空目录且不是符号链接。保留当前外贸盘在线，不执行全局卸载。

```bash
mkdir -p /mnt/ecommerce
ls -lad /mnt/ecommerce
ls -A /mnt/ecommerce
vi /etc/fstab
```

每个挂载点只能有一条配置。新增电商行。外贸行仅在已核实共享路径、端口、凭据和挂载参数、且没有其他启动脚本管理时才补入。现有外贸盘不需要卸载重挂。示例用 systemd 按需挂载，降低开机时隧道尚未就绪的影响。

```fstab
//127.0.0.1/跨境电商-共享硬盘 /mnt/ecommerce cifs port=1445,credentials=/root/.nas-cred,vers=3.0,iocharset=utf8,uid=0,gid=0,file_mode=0660,dir_mode=0770,_netdev,nofail,x-systemd.automount 0 0
//127.0.0.1/Mecolour2023/采购部/退税发票合同 /mnt/invoice-contracts cifs port=1445,credentials=/root/.nas-cred,vers=3.0,iocharset=utf8,uid=0,gid=0,file_mode=0660,dir_mode=0770,_netdev,nofail,x-systemd.automount 0 0
```

```bash
findmnt --verify && systemctl daemon-reload && mount /mnt/ecommerce
findmnt -M /mnt/invoice-contracts -t cifs,smb3 -o SOURCE,TARGET,FSTYPE
findmnt -M /mnt/ecommerce -t cifs,smb3 -o SOURCE,TARGET,FSTYPE
```

两条都要显示预期来源及 cifs 或 smb3。若没有相应挂载就停止。应用重建前还需确认两个共享目录均有读写及硬链接权限。

## 4. 合并 Compose 配置

编辑 `compose.override.yaml`，按[双盘模板](../compose.archives.example.yaml)在原 `services.app` 下加入电商绑定和 `ARCHIVE_REQUIRE_CIFS`，保留原有外贸绑定与其他配置。已有 `volumes` 或 `environment` 时合并到同一项下，避免重复键。不要直接覆盖文件。

```bash
vi compose.override.yaml
vi .env
```

在原 `.env` 中只增改以下四行，每个变量保留一份，勿清空数据库等其他配置。

```dotenv
NETSUITE_SUBPO_ARCHIVE_ROOT=/mnt/invoice-contracts
NETSUITE_SUBPO_ARCHIVE_SUBDIR=
ECOMMERCE_ARCHIVE_ROOT=/mnt/ecommerce
ECOMMERCE_ARCHIVE_SUBDIR=开票资料
```

模板开启挂载校验，Linux 写文件前会检查目标所在文件系统。挂载缺失时归档失败，不把宿主机空目录当 NAS。Windows 本地使用 UNC，保留 `ARCHIVE_REQUIRE_CIFS=false`。

## 5. 更改业务子目录与上线

后续只修改 `.env` 中相应的 `*_SUBDIR`，例如 `ECOMMERCE_ARCHIVE_SUBDIR=采购部/退税合同`。不要填写月份、报关单号或绝对路径。子目录未指定时电商默认“开票资料”，显式设置为空则直接按月份写入根目录。原文件不搬迁，数据库中的原绝对路径保留。切换会影响之后新归档的文件，包括已有任务尚未上传的资料。

先确认新版镜像和数据库已准备好、没有上传中的任务，且生产写入开关符合预期。首次部署代码需要构建新镜像或加载已构建的新版本。仅更改配置时不需要构建。以下命令按项目默认 Compose 文件启动，若原部署指定了额外的文件或项目名，沿用原参数。

```bash
docker compose config --quiet
docker compose up -d --no-deps --force-recreate app
curl -fsS --max-time 10 http://127.0.0.1:5174/api/health
```

检查应用容器中的路径和挂载，以下只读操作不会上传文件。

```bash
docker compose exec -T app python - <<'PY'
from backend.core.config import load_settings
from backend.integrations.contract_archive import ContractArchive, require_cifs_mount
settings = load_settings()
assert settings.archive_require_cifs, "请检查 compose.override.yaml 是否生效"
archive = ContractArchive.from_settings(settings)
for line, root, relative in [
    ("外贸", archive.root, archive.trade_subdir),
    ("电商", archive.ecommerce_root, archive.ecommerce_subdir),
]:
    root = root.resolve(strict=True)
    target = (root / relative).resolve()
    assert target.is_relative_to(root)
    require_cifs_mount(target)
    print(line, target)
PY
```

在授权范围内验证写入及硬链接。下列检查只在两个业务目录内创建随机临时目录并清理本次生成的文件。如业务目录尚不存在，先由共享盘管理员创建或等待正常归档创建。

```bash
docker compose exec -T app python - <<'PY'
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from backend.core.config import load_settings
from backend.integrations.contract_archive import ContractArchive, require_cifs_mount
a = ContractArchive.from_settings(load_settings())
for root, relative in [(a.root, a.trade_subdir), (a.ecommerce_root, a.ecommerce_subdir)]:
    directory = (root / relative).resolve(strict=True)
    assert directory.is_relative_to(root.resolve(strict=True))
    require_cifs_mount(directory)
    with TemporaryDirectory(prefix=".invoice-check-", dir=directory) as tmp:
        first, second = Path(tmp) / "probe", Path(tmp) / "link"
        first.write_bytes(b"archive-check")
        os.link(first, second)
        assert second.read_bytes() == b"archive-check"
    print(directory, "写入和硬链接成功")
PY
```

配置有误时，按第 1 节备份逐项恢复本次改动，避免覆盖同时发生的其他配置变更。重新校验 Compose 并重建 app。不得删除原 NAS 文件或清空数据库。
