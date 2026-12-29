# NS 发票对账系统

柠檬云免费版、专业版进项票[比对通过后自动归档 PDF](backend/modules/matching/README.md#进项发票自动归档)。发布前执行 `npm.cmd run db:upgrade` 升至 `0098_matching_archive_jobs`，确认对应业务共享盘可写后，在 `.env` 设置 `INVOICE_AUTO_ARCHIVE_ENABLED=true`（默认关闭）并重启后端。升级前已有的比对不批量补存。

**账号密码与飞书登录可并存。** 系统管理员可以在「人员与权限 → 新建账号」创建独立账号。详见[账号开通和多视角验收](docs/local-accounts.md)。

**升级前请先核对[电商与外贸授权及上线步骤](docs/business-line-isolation.md)**。普通成员需要系统管理员显式授权，已有负责业务不自动开通。

电商双审从 `0088_review_ecommerce_finance` 开始支持。海关审核后先生成子采购单，电商财务整单审核后按采购抬头办理开票，已有单审任务保留原记录。详见[电商财务核对](backend/modules/review/README.md#电商财务核对)。
电商采购抬头分工维护需升级至 `0090_task_owner_title_changes`。默认按供应商分配采购负责人，电商供应商可为允许开票的抬头设置独立分工。两个已确认的英文抬头财务审核后显示「无需开票」。详见[开票规则](backend/modules/review/README.md#电商采购抬头开票规则)与[人员配置](backend/modules/task/README.md#电商按采购抬头分工)。

物流 BR 报关最终版支持按柜补拉和每日全量扫描。默认北京时间 02:00，回扫天数留空即可覆盖历史货柜补号。启用前升级至 `0084_source_logistics_checks` 并完成本环境联调，见[物流接入与部署说明](docs/logistics-customs-sync.md)。

React + TypeScript + Vite 前端，Python + FastAPI + SQLAlchemy + Alembic 后端。系统围绕 NS 采购报关来源、财务审核、开票跟进、发票导入和本地匹配组织；正式运行由 FastAPI 提供 API 与构建后的前端页面。

## 从哪里开始

| 需要了解什么 | 入口 |
| --- | --- |
| 当前架构与模块边界 | [架构设计](docs/architecture/README.md) |
| 目录归属、启动入口、配置和依赖 | [项目目录与架构地图](docs/project-structure.md) |
| 页面 → 接口 → Service → 数据表及未衔接部分 | [系统整体链路与实现关系](docs/system-chain.md) |
| 配置、部署、数据库、方案和模块文档 | [文档索引](docs/README.md) |
| Linux ECS Docker 部署 | [Docker 部署说明](docs/docker-deploy.md) |
| 编码约束与分层规则 | [协作规范](AGENTS.md)、[后端规则](docs/architecture/backend-rules.md)、[前端规则](docs/architecture/frontend-rules.md) |
| 界面与前端工程规范 | [设计基准](design.md)、[前端统一规范](docs/frontend-conventions.md) |
| 历次功能、数据补拉和验收记录 | [历史实施记录](docs/history/implementation-notes.md) |

## 当前能力与边界

以下描述当前本地 `test` 基线的代码接入情况；不表示目标环境已完成迁移、NS 脚本部署或真实联调。后续未提交改动以 Git 状态为准。业务规则先读所属模块 README，历史方案不覆盖当前规则。

| 入口 | 当前实现 | 主要边界 |
| --- | --- | --- |
| `/login`、`/settings/access`、`/settings/access/roles` | 飞书登录与应急管理员登录；人员角色授权、页面权限配置、菜单与接口访问校验 | 会话保存在单进程内存中；页面访问与具体业务操作权限分开，部署前须执行 `0041_identity_role_pages` 迁移 |
| `/sync/ns` | NS 手动分页读取、持久保存记录及每日定时回扫计划 | 手动整段翻页仍由页面推进；按创建日期回扫，修改时间增量游标未启用；计划启用与真实范围验收另行核实，见 [sync](backend/modules/sync/README.md) |
| `/workbench`（默认首页） | [总体工作台](docs/invoice-workbench.md)：关键指标、业务流程分布、待办处理、供应商待收金额与已开票趋势 | 汇总已入库数据；供应商待收排行按统计口径标示等待超期 |
| `/settlement/overview` | [收汇总览](backend/modules/settlement/README.md#收汇总览2026-11-19)：应收、客户实收、未收金额及香港中转 / 直接收汇拆分，按币种和收货人查询 | 累计已登记数据；香港汇回不重复计入客户实收，手续费单列，不代表订单收齐或结汇状态 |
| `/review`（原 `/finance-reconciliation`） | NS 同步后后台计算并保存申报幅度，列表直接查询快照并在数据库分页；整单人工审核冻结开票口径 | 来源变化后需重新审核；后台更新中显示提示，部署补算见 [review 说明](backend/modules/review/README.md#后台计算与数据库分页2026-10-27) |
| `/tasks`（原 `/invoice-followup`、`/tasks/board`） | 统一节点式开票跟进、合并任务面板且流程默认展开；海关与财务审核均通过后自动按供应商×采购公司×币种生成任务、审核后只读 NS、本地生成 Excel 合同并归档到共享盘、供应商群配置、通知版本和人工发送登记 | 收票进度由发票比对通过的分配自动汇总，完成后任务自动结束；已接入企微群发提交与回执，仍需群主确认；默认关闭，启用前须完成定向验收 |
| `/suppliers`（`/suppliers/owners` 兼容跳转） | 六类供应商筛选；同页维护通知、企微群和负责人；电商可新增、更换或取消抬头分工；保留分工历史与批量维护 | 电商抬头分工维护需迁移 `0090_task_owner_title_changes`；同名不同线分别维护 |
| `/sync`、`/sync/lemon`、`/invoices` | 全授权账套后台拉票、持久任务记录、每日计划、Excel 导入及发票查询 | [后台同步说明](docs/lemon-background-sync.md)；全部范围限当前已发现财务服务，计划默认关闭；专业版与免费版均已接商品明细，PDF 原件在比对通过后异步归档 |
| `/matching`、`/matching/:invoiceId` | 比对建议审核队列、逐项比对、人工通过 / 驳回 / 取消、人工分配、版本复核与原子替换；通过后自动更新任务收票进度 | 子采购币种待核实时不能通过；不写 NS |

审核、匹配、人工通知登记是不同状态。旧 NS 通用执行器已退出当前代码；当前专用 [writeback](backend/modules/writeback/README.md) 已接入整票审核入队、只读查询、不可变方案、回写预览、写入及结果核实。写入受总开关、脚本配置、供应商白名单和持久目标锁控制；代码接入不代表 NS 脚本已部署或真实写入已验收，见[部署与验证](docs/ns-writeback-prepare.md)。旧库 `ns_previews`、`ns_target_locks`、`ns_audit` 的清理须管理员另行核实。当前链路与待衔接事项见[系统链路](docs/system-chain.md)，各模块入口见[文档索引](docs/README.md)。

供应商账单只读查询 `POST /api/source/vendor-bills/query` 按 NS 供应商内部 ID（`vendorId`）和母采购内部 ID 列表（`purchaseOrderIds`，最多 20 个）查询，契约版本为 3，返回账单、金额及明细一致性。此查询入口不保存分配、不改变审核、不写 NS。历史部署记录见[接入说明](docs/ns-vendor-bill-query.md)与[回写部署说明](docs/ns-writeback-prepare.md)，目标环境脚本修订与真实对照须另行核实。

## 目录速览

```text
项目根目录/
├── frontend/                React 前端：独立 package.json；src/ 下为 app 路由与装配、modules 业务、shared 公共能力
├── backend/                 FastAPI：core、modules、integrations、迁移和测试
├── netsuite/                需上传到 NS 的 RESTlet 脚本及其 Node 测试
├── scripts/                 本地联动启动（dev.mjs）与 Python 运行器
├── docs/                    当前说明、架构设计、MySQL 资料与历史记录
└── package.json             命令入口，不含依赖；前端命令转到 frontend/
```

正式构建使用 `frontend/vite.config.ts`，产物为 `frontend/dist`，由后端托管。原型（`app/`、`worker/`、`/demo`）已删除。

## 本地启动

需要 Python 3.11+ 和 Node.js 22.13+。在项目根目录使用 Windows PowerShell 执行：

```powershell
npm.cmd run setup
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
```

首次配置时，参照 [.env.example](.env.example) 配置 `.env`；已有配置时补齐缺项即可。设置工作台账号 `ADMIN_USERNAME`（默认 admin）与非空密码 `ADMIN_PASSWORD`，本机及远程访问均需登录；填写 NS 账户及 M2M 配置、允许访问的记录类型和写入字段。私钥只提供服务器路径，实际写入先保持 `NETSUITE_WRITE_ENABLED=false`。

正式运行统一读取 `BUSINESS_DATABASE_URL` / `BUSINESS_MYSQL_*`，审核、开票跟进、供应商群、采购报关、发票与匹配共用一个 MySQL 连接池。旧 `DATABASE_URL` 已不读取；SQLite 仅用于隔离测试和预览。MySQL 8.0 连接格式、凭证说明及配置示例见 [Python 后端与 MySQL 配置](docs/python-backend.md)。

```powershell
npm.cmd run build
npm.cmd run db:upgrade
npm.cmd start
```

按配置的 `PORT` / `APP_ORIGIN` 访问后端托管页面，首页进入总体工作台；未改默认配置时可打开[本地系统](http://localhost:3000)。打开页面后使用配置的工作台账号密码登录，右上角可退出；会话有效期 8 小时，后端重启后需重新登录。按 `Ctrl+C` 停止服务。Linux/macOS 使用 `npm` 和 `.venv/bin/python`，详细步骤见后端文档。

`npm.cmd run db:upgrade` 只执行 `backend/migrations` 新迁移链，支持空库初始化及已有新表升级；无需历史六表。`0005`—`0009` 保存版本、回填既有 v2 记录；缺少可还原证据的历史占用进入待复核。旧库表和数据不删除、不迁移，`db:business:upgrade` 是同一命令的兼容入口。查表与迁移的对应关系见[表与迁移对照](docs/mysql/schema-map.md)，新增迁移后用 `npm.cmd run db:map` 重新生成。

若启动提示数据库版本不匹配，先运行 `npm.cmd run db:upgrade`，成功后重新启动。该命令默认使用项目 `.venv`；直接运行 `python -m backend.manage upgrade` 可能调用未安装项目依赖的全局 Python，出现 `No module named 'alembic'`。也可明确使用 `.\.venv\Scripts\python.exe -m backend.manage upgrade`，无需向全局 Python 重复安装依赖。

## 开发启动

Windows 下 Python 自动重载已关闭：当前 Uvicorn 重载会发送控制台 Ctrl+C，可能使 npm/Vite 一起退出。修改后端代码后手动重启；前端样式和组件仍可热更新。联动启动中一端退出或启动失败会报告原因并停止另一端，避免只剩半套服务占用端口。

`dev`、`dev:api`、`dev:web` 及 `start` 的 Windows 子进程通过 `scripts/managed-process.mjs` 和 `scripts/windows_process_job.py` 归入独立 Job Object；按 `Ctrl+C`、关闭终端或启动器被强制结束时，守护器退出并由系统清理本次启动的全部后代进程。仅使用项目已有 Python 和标准库，不新增依赖；无法建立进程保护时会报错退出，不继续裸启动。已有端口被其他进程占用时仍拒绝启动，不按端口或进程名强杀。

启动脚本验证：`npm.cmd run test:scripts`，只创建短时测试进程，不启动前后端、不监听端口；Windows 用例覆盖正常退出后遗留孙进程、启动器及更上层启动进程被强杀、守护器被强杀、启动失败和退出码传递。非 Windows 环境跳过 Windows Job 专项。

开发时运行 `npm.cmd run dev`，同时启动前端与 Python 后端。启动器和 Vite 统一读取根目录配置，优先级为进程环境变量 > `.env` > 默认值；不再加载 `.env.local` 或其他模式环境文件。`PORT` 是后端端口（未配置时 3333），`WEB_PORT` 是前端端口（未配置时 5173）。例如在已有 `.env` 中设置：

```dotenv
PORT=5174
WEB_PORT=5173
```

合同自动归档需先执行 `npm.cmd run db:upgrade` 升级至 `0021_task_contract_jobs`，再重启后端。新审核生成的任务自动进入持久队列；失败原因在开票资料中展示，可点击“保存到共享盘”重试。升级前已有任务不批量补下载，可在原任务页手动保存。Windows 直接运行必须将 `.env` 的 `NETSUITE_SUBPO_ARCHIVE_ROOT` 设置为实际可写的绝对目录或 UNC 路径；`/mnt/invoice-contracts` 仅适用于已挂载共享盘的 Linux 环境。

共享盘根目录与业务子目录分别配置。外贸使用 `NETSUITE_SUBPO_ARCHIVE_SUBDIR`（默认空），电商使用 `ECOMMERCE_ARCHIVE_SUBDIR`（默认开票资料）。见[双盘部署与验收](docs/archive-mounts.md)。

2026-12-02 起，[子采购合同](backend/modules/source/README.md#子采购合同本地-excel2026-12-02)通过现有 NS 只读接口取数，在本地生成 XLSX 并沿用归档和附件流程；无需修改 NS。历史已归档 PDF 保留。本次切换无数据库迁移，后端重启后生效。
