# 真实业务 MySQL 数据库

## 当前代码与迁移入口

业务隔离和本地账号可使用 [0084 → 0087 手动升级 SQL](identity-upgrade-0084-0087-mysql80.sql)。仅适用于起始版本为 `0084_source_logistics_checks` 的 MySQL 8 业务库。先备份并停止旧服务，手动脚本与自动迁移二选一，配套上线[业务隔离](../business-line-isolation.md)及[本地账号](../local-accounts.md)代码。

按审查地图开展的代码解耦、字段说明修正及本地/正式库版本差异，见[本地与正式库差异处置](schema-reconciliation.md)。当前只读快照与正式迁移状态分别核实，不能根据实体数量补造或删除表。

需要交互式查表、字段、关系和源码位置时，使用[代码与数据库审查地图](../code-review-map.md)。地图从实体及离线迁移生成，可另外附加只读导出的目标库结构，明确区分本地定义与实际部署；不会修改数据库。

需要查看每张表用途和字段含义，先读[当前表设计与字段字典](current-data-dictionary.md)：按当前实体与迁移解释业务表及字段，最新表数和迁移版本统一查[生成图](schema-map.md)，另说明 `schema_version`。其中已定义但未接入的表单独标注；不代表已核实目标数据库部署状态。

2026-10-15 的 4e 切换后，当前结构以[架构数据库设计](../architecture/database.md)为准。迁移统一位于 `backend/migrations`，从 `0001_baseline` 开始，最新版本见[表与迁移对照](schema-map.md)，版本表为 `schema_version`。`npm.cmd run db:upgrade` 支持空库初始化，也支持既存 v2 表的在线升级；`db:business:upgrade` 是同一入口的兼容别名。

结汇客户名称归并的 [0058 手动增量 SQL](settlement-upgrade-0058-mysql80.sql) 仅适用于当前版本为 `0057_review_customs_import_jobs` 的 MySQL 8.0 业务库；执行后启动包含 0058 的新版应用，由应用幂等补齐存量名称。脚本不会改写原始回执、银行流水或批次；低版本须先补齐前置迁移。

电商开票与供应商配置可按版本选择 MySQL 8 手动脚本：[0081 电商开票依据](../../backend/migrations/manual/0081_ecommerce_purchase_basis.sql)、[0082 采购合同印章](../../backend/migrations/manual/0082_source_contract_stamps.sql)、[0083 供应商显示名称](../../backend/migrations/manual/0083_supplier_display_name.sql)。执行前备份并核对目标库及 `schema_version`。从当前版本的下一步开始，按顺序逐个执行；每一步 DDL 均须成功且版本更新恰好影响一行，才能继续。手动脚本和迁移命令任选其一。低于 `0080_task_ecommerce_origins` 的库须先补齐前置迁移。

运行读取 `BUSINESS_DATABASE_URL` / `BUSINESS_MYSQL_*`。旧六表及双迁移链已退出代码，升级不会删除数据库中的旧表和数据。既存 v2 升级会保守补记版本与待复核状态，历史证据不会被当前数据冒充；操作与限制见[后端启动说明](../python-backend.md)。

`0010`—`0015` 按 source、review、task、invoice、matching、sync 补齐 26 张业务表的 422 个字段中文备注，并补充缺失的表备注；不改变字段类型、默认值、索引或业务数据。实体备注同步维护，旧迁移文件保持不变。MySQL 执行备注 DDL；SQLite 仅推进迁移版本。

下方内容是历史方案，不是当前初始化入口。请勿用历史 SQL 代替上述统一迁移。来源导入与历史验收记录见[历史实施记录](../history/implementation-notes.md)，当前同步能力见[同步模块](../../backend/modules/sync/README.md)。

## 历史六表初始化设计

以下内容保留原初始化设计及当时的实施状态，包括“六表／114字段”“尚未执行”“发票保存待实现”等阶段表述，不代表当前全部代码能力。初始化 SQL、扩展 SQL 与后续 Alembic 增量须分别核对，不能只执行一份历史 SQL 就认为当前业务库完整。

完整业务目标见[母子采购、报关审核与发票匹配数据库设计](purchase-customs-invoice-schema-design.md)：包含2026-09-22只读核实的六表143个实际字段，以及母采购、审核、匹配、同步和审计的新增表设计。该文档明确区分现有结构与计划；下文“六表／114字段”及未接入说明描述原始初始化版本，当前发票导入实现以[发票模块说明](../../backend/modules/invoice/README.md)为准。

当前设计只保留六张业务表：采购订单和报关单来源 NS，发票来源外部平台或文件导入。每张单据只保存一个来源的当前完整快照，后期来源变化时再扩展。

本目录是独立建库建表 SQL，不包含迁移，不改变现有应用数据库和 NS 回写表。已从本草案移除 `document_sources`、`sync_jobs`、`sync_targets`，来源信息直接放入主表；未删除任何实际数据库中的表。

针对进项发票 Excel 的[两表扩展设计](invoice-excel-design.md)及[增量 SQL 草案](invoice-excel-design.sql)已单独提供，覆盖票种、红冲状态、税务及记账字段、特殊税率和八位小数数量。它们尚未执行，也未合入下述六表初始化脚本；下文114字段等描述仍指原始六表版本。

## 六张表

| 表 | 中文用途 | 来源 |
| --- | --- | --- |
| purchase_orders | 子采购订单主表：单号、PL、母采购单、供应商、公司及整单金额 | NS |
| purchase_order_lines | 采购货品行：品名、规格、数量、单位、报关数量及行金额 | NS |
| customs_declarations | 报关单主表：真实报关单号、申报日期及申报主体 | NS |
| customs_declaration_lines | 报关明细：Packing NO.、公司、销售单、货源地、规格及数量 | NS |
| invoices | 发票主表：发票号码、购销方、金额、税额及外部来源 | 外部 |
| invoice_lines | 发票商品明细：商品名称、规格、数量、单价及税额 | 外部 |

6 张表、114 个字段均带中文 `COMMENT`。不增加拼表大表，采购和报关分别保存，查询时按 PL 与公司归组。

## 来源身份和去重

- 六张表均使用本地自增 `id`。NS 内部 ID 只保存在 `ns_internal_id` 字段中，不作为业务主键。
- NS 两张主表按 `tenant_id + ns_account + ns_internal_id` 唯一；两类单据分表保存，相同内部 ID 不冲突。
- 发票主表保存 `external_system`、`external_account`、`external_record_id`。没有外部稳定记录 ID 时，必须提供稳定 `import_key`，重复导入复用此键。
- 发票的外部记录 ID 和导入键分别在“租户＋外部平台＋外部账户”范围内唯一。来源标识创建后不随意改动；两个唯一键命中不同本地发票时，后端应报冲突，不能任意覆盖一张。
- 文件导入键应由后端依据已确认的稳定业务标识或可重放导入标识生成，不在每次导入时生成随机新键。同一发票来自不同文件时是否属于同单仍需校验，不能仅靠文件摘要判断。
- 真实报关号、发票号码保留为业务字段，暂不设全局唯一。发票代码可能缺失，不能只凭号码自动覆盖。
- 明细按 `tenant_id + 本地父单ID + source_line_key` 唯一。稳定行键来自来源行身份；显示行号和数组位置不能随意作为稳定键。
- `tenant_id` 由后端身份确定，所有查询带租户条件；NS 账户同样来自服务器配置。采购到报关的外键还要求 NS 账户相同，避免同号或同内部 ID 串单。

不预建多来源映射和来源版本切换机制，也不通过修改来源字段把另一张单据覆盖进来。未来更换来源时，另行设计身份对应与历史保留规则。

## 保存和查询规则

三张主表直接保存 `source_data`（单头及全部明细原始 JSON）、`source_modified_at`、`synced_at`、`last_complete_sync_at` 和 `detail_sync_status`。采购和报关已接入按PL读取、事务保存及本地查询；字段映射必须来自实际样本，目前真实环境尚未配置。外部发票商品行不等同于NS收票关联行，发票保存仍待实现。

1. 在数据库事务外读取并校验完整单头及全部明细，确认来源身份、行键和数值精度。
2. 开启短事务，根据来源唯一键定位主表，按主表行锁串行保存同单数据；首次写入的唯一键竞争由后端处理。
3. 按父单及稳定行键保存明细。只有完整读取成功后，才能停用此次快照中已不存在的旧行。
4. 原始 JSON、单头、明细及成功时间在同一事务提交，`detail_sync_status` 设为 `complete`。
5. 读取失败保留旧快照；已有主表可记录 `failed`，不清空最后完整数据。首次失败不创建伪完整单据。

当前没有持久同步任务或占用表。按PL保存使用MySQL账户范围命名锁，覆盖完整读取到事务提交；同一身份／NS账户的另一个保存请求立即返回409，避免不同PL引用同一报关单时并发覆盖。源版本时间有映射时还拒绝旧版本。没有后台进度、断点续传或任务恢复，现有NS回写锁未复用。

本地查询关联各自父单，检查租户、主从有效状态和 `last_complete_sync_at`；刷新失败但存在旧完整快照时可继续显示并提示刷新失败。采购报关按同一 NS 账户内的 PL 和公司引用归组。PL／公司缺失或歧义需提示，不直接横向多对多连接两侧货品行。

## 数值与时间

- 金额、数量使用 DECIMAL(24,6)，单价 DECIMAL(24,8)，税率 DECIMAL(12,8)，例如 13% 保存为 `0.13`。后端 Decimal，接口传十进制字符串。
- 缺失保留 NULL，区别于零；保留红冲等负值，合法性由业务校验。超精度先校验，不依赖数据库静默舍入。
- 采购整单金额与行金额分开，不能把整单金额重复累加；采购数量／单位与报关数量／单位各自配套。不同币种不混算。
- `source_data` 使用原生 JSON，精确小数按约定编码为字符串，避免先转 float。
- 业务日期为 DATE，同步时间为 UTC DATETIME(6)。应用每个连接也需统一时区。

## 执行方式

执行文件：[business-schema.sql](business-schema.sql)。要求 MySQL 8.0.16+、InnoDB、utf8mb4；目标库为 `financial_invoice_business`。

```text
mysql --default-character-set=utf8mb4 -h 服务器地址 -u 数据库账号 -p
```

进入后执行：

```sql
SOURCE D:/ai/feiShu/Financial-Invoice-System/caiwufapiaoxitonghedui/docs/mysql/business-schema.sql;
SHOW TABLES FROM financial_invoice_business;
```

本脚本只用于新库一次建表。若此前已执行九表版，不直接重跑此脚本，本次未提供删表或迁移 SQL；需要修改真实库时再按实际数据处理。没有 DROP、TRUNCATE、授权或关闭外键检查。DDL 中断不会像普通事务一样整体回滚，不使用 `--force` 忽略错误。

历史初始化脚本不会自动保存单据。采购报关保存及本地查询已接入，使用方式见[PL保存说明](../pl-storage.md)。当前运行统一读取业务连接；本段历史 SQL 不负责应用表及旧 SQLite 数据迁移。

## 接入本地 MySQL

在项目根目录 `.env.local` 填写以下分项配置。该文件被 Git 忽略；不要把真实密码放入 `.env.example` 或前端配置。

```dotenv
BUSINESS_MYSQL_HOST=127.0.0.1
BUSINESS_MYSQL_PORT=3306
BUSINESS_MYSQL_DATABASE=financial_invoice_business
BUSINESS_MYSQL_USER=你的MySQL用户名
BUSINESS_MYSQL_PASSWORD='你的MySQL密码'
```

分项配置中的密码使用原文，不需要 URL 编码；特殊字符按 dotenv 引号规则填写。USER 为空且未配置完整业务 URL 时，正式运行拒绝启动。也支持单独设置 `BUSINESS_DATABASE_URL=mysql+pymysql://...`，使用完整 URL 时密码需 URL 编码，且不能同时填写分项 `BUSINESS_MYSQL_*`。

执行只读检查：

```powershell
npm.cmd run db:business:check
```

退出码 0 表示连接成功且六张表可见；退出码 1 表示未配置、连接失败或缺少表。检查不会创建、删除或迁移表。需要先手动执行本文件前述六表 SQL；不要使用 `db:upgrade` 初始化这个独立业务库。

修改环境变量后重启后端。连接检查使用上述 `db:business:check` 命令；原 `GET /api/business/database-status` 接口无调用方，已删除。

连接池启用失效检测与回收，每个新连接设置 UTC 和 utf8mb4。业务库暂不可用时明确报错，不回退到旧 SQLite；正式启动要求两条迁移版本有效。启动不自动建表，也不执行单据同步。

## 验证范围

2026-09-14：在单独的临时 MySQL 8.4.9 实例执行当前 SQL，成功创建 6 张表，核实 114 个字段及全部表备注含中文。19 项约束拒绝检查通过，覆盖重复 NS 来源、重复外部发票来源／导入键、来源键缺失或空白、重复明细、跨租户和跨 NS 账户关联、非法 JSON 与同步状态。

另验证不同 NS 账户同内部 ID 可以分别保存、不同父单可使用相同行键、DECIMAL 大金额原值读写与 NULL 数量保留、主从更新事务整体回滚。临时实例已关闭，未连接现有业务数据库。以上是 SQL 存储约束验证，不代表应用同步、并发协调、外部发票接入或真实 NS 联调已完成。

独立连接接入验证：17项新增测试通过，覆盖配置隔离、特殊字符密码、错误脱敏、身份验证、缺表提示及连接池释放；全部后端测试79项通过、1项专用MySQL回写测试跳过，后端lint通过。另在隔离MySQL 8.4.9实例验证真实连接、两个连接的UTC／utf8mb4设置及受保护状态接口。正式本地MySQL已通过只读连接与六表可见性检查；尚未写入真实NS单据。


结汇资料增量手动 SQL：[settlement-upgrade-0051-0055.sql](settlement-upgrade-0051-0055.sql)，适用于已完整执行至 0050～0054 的 MySQL 8 业务库；0055 自动跳过。脚本沿用迁移 DDL 和版本链，包含版本检查、迁移互斥锁及完成检查。执行前备份并选择目标库，使用独立、自动提交的查询窗口完整运行；不替代低版本库的完整迁移。该文件离线生成并逐条对照迁移核验，未在目标业务库执行。


纯 MySQL 8.0 手动版：[settlement-upgrade-0051-0055-mysql80.sql](settlement-upgrade-0051-0055-mysql80.sql)，不使用存储过程或 DELIMITER。先单独核对版本；完整运行要求当前版本为 0050。0051～0054 从下一段继续，0055 不再执行。该版本不自动跳过，执行器遇错必须停止，不可忽略失败后继续更新版本号。


目标库仍为 0049 时，先使用 [settlement-upgrade-0049-0050-mysql80.sql](settlement-upgrade-0049-0050-mysql80.sql) 补齐前置；如曾执行部分升级，先用 [settlement-upgrade-check-mysql80.sql](settlement-upgrade-check-mysql80.sql) 只读核对版本、字段、索引和约束。不要删除已存在的资料组表，也不要仅把版本号改为 0055；纯 SQL 若遇错停止，后续从确认过的结构继续。


### 部分执行后的结汇结构修复（2026-11-20）

[settlement-repair-partial-0050-to-0055-mysql80.sql](settlement-repair-partial-0050-to-0055-mysql80.sql) 针对已确认的 `financial_invoice_business`：版本登记为 `0050_settlement_direct_documents`，但资料组、成员表和 `basis_history` 已提前创建，提单与合同仍缺资料组归属字段、香港水单表尚未创建。不要重跑一次性建表脚本，也不要单独修改版本号。

先停止 app 容器并备份业务库，在新的 Navicat 查询连接中完整运行该修复文件，开启遇错停止。脚本保留已有表和记录，按对象是否存在补齐规范迁移，使用与 Alembic 相同的数据库迁移锁；最后执行 51 项字段、备注、索引、外键和三选一约束核验，全部通过才更新版本。报错时停止并断开该查询连接，保留错误及 `failed_check` 结果，不忽略错误继续操作。该文件固定库名，要求自动提交与 MySQL 8.0.16+，不适用于低于 0050 的库。

请查看最后一个结果中的 `version_FINAL`、`failed_checks`、`result_FINAL`。只有版本为 `0055_settlement_group_basis`、失败数为 0，且显示“修复完成，可以启动应用”或“结构已完整，版本已是0055”时，再执行 `docker compose up -d app` 和 `docker compose logs --tail=80 app`；第一个结果显示的是执行前版本。

验证范围：在独立启动、仅监听本机的 MySQL 8.4.9 测试实例上，以真实 Alembic 迁移构造 0050，复现上述部分结构并执行成功；现有资料组、成员和来源 JSON 保持不变。重复执行、干净 0050、索引不匹配拒绝登记版本、迁移锁冲突拒绝登记版本均已验证；补齐后通过应用的数据库启动版本校验。未连接或执行服务器业务库，MySQL 8.0 的目标环境仍须实际执行后确认。
