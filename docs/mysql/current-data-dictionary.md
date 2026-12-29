# 当前表设计与字段字典

### settlement_consignees｜结汇客户唯一名称

迁移 `0058_settlement_consignees` 新建，归属 settlement；原有表在本次字段字典检查中补齐说明，不改变表结构。

| 字段 | 类型 | 可空 | 含义 |
| --- | --- | --- | --- |
| name_key | VARCHAR(500) | 否 | 主键；去符号、空白并统一大写的客户匹配键 |
| display_name | VARCHAR(500) | 否 | 首次登记的客户原名，格式变体不覆盖 |
| created_at / updated_at | DATETIME(6) | 否 | 创建及最近更新时间，UTC |

客户名称已有数据时拒绝自动降级删除，表定义见 `backend/modules/settlement/entity/consignee.py`。

### review_customs_import_jobs｜海关回执后台导入

迁移 `0057_review_customs_import_jobs` 新建，归属 review。原文件只暂存磁盘，不进入数据库。

| 字段 | 含义 |
| --- | --- |
| id | 自增导入作业主键 |
| file_name / upload_key | 原文件名 / 服务器生成的随机暂存标识，不能作为任意路径 |
| title_id / title_name | 本批次抬头的柠檬云账套编号 VARCHAR(32) / 名称快照 VARCHAR(255)，可空；0059 新增，旧作业保持空 |
| actor | 提交导入的认证身份，进度查询只返回当前身份记录 |
| status | pending 排队、running 解析比对、completed 已保存、failed 失败；重启继续未完成作业 |
| error_message | 失败原因，不回显原文件内容或服务器路径 |
| result | 与回执在同一事务提交的统计、列识别及逐张结果 |
| created_at / updated_at | 作业创建及最近状态变化时间，UTC |

索引：`(status, id)` 消费队列；`(actor, id)` 查看当前身份的最近记录。非空队列或历史存在时禁止迁移自动回退删除。

### task_wecom_directories｜企微群目录同步

迁移 `0039_task_wecom_directory` 新建，归属 task，和业务数据共用 MySQL。

| 字段 | 含义 |
| --- | --- |
| id / scope | 自增主键 / 企业与凭证的 SHA256 范围摘要（唯一），不存原始凭证 |
| status / has_snapshot | queued、listing、details、ready、failed / 是否有完整可用快照 |
| run_token | 当前同步执行标识；失锁旧任务不得覆盖接续任务的进度或结果 |
| discovered / completed / total | 本次已发现群数 / 已处理详情数（含失权群）/ 列表读取完整前为 null 的总数 |
| unavailable_count | 上次成功目录中不可访问的群数量 |
| synced_at / next_sync_at | 最近成功时间 / 下一次同步或失败冷却截止时间，UTC |
| error | 脱敏后的同步失败原因 |
| created_at / updated_at | 行创建与修改时间，UTC |

### task_wecom_directory_groups｜企微群识别快照

迁移 `0039_task_wecom_directory` 新建；与 Excel 导入的 `task_external_groups` 分开保存。

| 字段 | 含义 |
| --- | --- |
| id / directory_id | 自增主键 / 本模块目录外键 |
| chat_id | 企微群身份；与 directory_id 联合唯一 |
| group_name / owner_name / owner_userid | 群名 / 群主姓名 / 群主企微 ID |
| member_count / group_created_at | 群人数 / 可空的群创建时间（UTC）；不存成员名单 |
| is_active | 是否在最近完整成功目录中；已消失或失权的群停用，不删除绑定 |
| created_at / updated_at | 本地首次发现及最后刷新时间，UTC |

成功同步在同一事务内替换可搜索快照；网络失败保留旧目录，明确授权失败停止使用旧快照。服务重启不丢目录；查询结果不能替代保存绑定时的实时核验。

> 查某张表由哪个迁移新建或修改，先看自动生成的[表与迁移对照](schema-map.md)。

基础字典核对日期：2026-10-16，基础章节覆盖实体与 `0001`—`0016` 迁移（27 张业务表、430 个字段）。后续新增表不计入上述历史统计；2026-10-19 补充 `0022` 企微执行台账和群守卫字段，见文末。本文不能证明目标库已升级或已有实际数据。

本文解释现有字段；对应实体已补齐中文 `comment`，数据库备注由新增 `0010`—`0015` 迁移写入。设计决策以[数据库设计](../architecture/database.md)为准；本文列出的是当前实现字段，不把旧六表、八表历史 SQL 当作当前结构。

## 1. 先看业务主线

最核心的业务对象是**子采购行**：NS 提供来源，财务冻结应开依据，任务跟进应开数量与金额，发票通过分配台账计入收票进度。报关单用于组织审核，一条子采购行即使关联多张报关单，也不能重复生成有效应开量。

```mermaid
flowchart LR
  P["source 母采购：币种证据"] --> S["source 子采购行：开票单元"]
  C["source 报关单与关联表"] --> R["review 审核记录与冻结行"]
  S --> R
  R --> B["review_purchase_bases 全局依据版本"]
  B --> T["task 任务及应开行"]
  I["invoice 票头、商品行、不可变版本"] --> M["matching_allocations 分配台账"]
  B --> M
  M -->|有效收票汇总| T
```

图中箭头表示业务依赖或数据流，不表示全部存在数据库外键。跨模块保存 ID，由服务校验；下文明确列出的“数据库外键”才是物理约束。

| 模块     | 表数 | 管什么                                       |
| -------- | ---: | -------------------------------------------- |
| source   |   10 | NS 主数据、母子采购、报关、原始来源与关联    |
| review   |    3 | 报关审核历史、冻结行、全局开票依据版本       |
| task     |    6 | 开票任务、收票进度、合同、群配置、通知和事件 |
| invoice  |    4 | 发票原始来源、当前票头与行、历史版本         |
| matching |    1 | 发票行与子采购行的分配及复核台账             |
| sync     |    3 | 同步记录与增量水位业务待接入；已有账号绑定已实现 |

## 2. 字段阅读约定

- `id` 是本地数据库主键，`ns_internal_id` 是 NS 身份，`order_no` / `invoice_no` 是业务单号，三者不能混用。来源身份按账套隔离；当前结构没有旧六表的 `tenant_id`。
- 所有业务表都有 `created_at`、`updated_at`；时间为 UTC `DATETIME(6)`，业务日期为 `DATE`。`updated_at` 由 DAO 写入。只有 `sync_cursors` 不使用自增 `id`。
- `DECIMAL(p,s)` 表示总共 p 位、小数 s 位。数量一般为 `(26,8)`，来源及分配金额 `(24,6)`，发票金额 `(18,2)`，单价 `(24,8)`；接口以十进制字符串传输。
- `NULL` 表示缺失或不适用，不等于 0。表中“可空”只表示数据库允许，不表示业务提交时一定允许缺失。
- “默认”列列的是数据库默认值；“—”表示没有数据库默认值，不代表写入 NULL；“自动生成”列由数据库计算，不能手工维护。
- `*_normalized` 是搜索比对副本；`*_sha256` 是内容摘要，供去重、版本检测，不是业务编号。
- 下文类型按 MySQL 编译；布尔字段显示 `BOOL`。字段数量包含主键、公共时间列和生成列。

## 3. 全部表与字段

| 表名                                                            | 中文用途               | 字段数 |
| --------------------------------------------------------------- | ---------------------- | -----: |
| [source_suppliers](#source_suppliers)                           | 供应商                 |      13 |
| [source_companies](#source_companies)                           | 采购公司与申报主体目录 |      8 |
| [source_raw_records](#source_raw_records)                       | NS 原始数据            |      9 |
| [source_parent_orders](#source_parent_orders)                   | 母采购单               |     19 |
| [source_parent_order_lines](#source_parent_order_lines)         | 母采购明细             |     15 |
| [source_purchase_orders](#source_purchase_orders)               | 子采购单               |     23 |
| [source_purchase_order_lines](#source_purchase_order_lines)     | 子采购明细／开票单元   |     20 |
| [source_customs_declarations](#source_customs_declarations)     | 报关单                 |     17 |
| [source_customs_lines](#source_customs_lines)                   | 报关明细               |     21 |
| [source_customs_purchase_links](#source_customs_purchase_links) | 报关与子采购关联       |     12 |
| [review_records](#review_records)                               | 报关审核记录           |     13 |
| [review_lines](#review_lines)                                   | 审核冻结明细           |     18 |
| [review_purchase_bases](#review_purchase_bases)                 | 全局开票依据版本       |     23 |
| [task_supplier_groups](#task_supplier_groups)                   | 供应商默认企微群       |     11 |
| [task_tasks](#task_tasks)                                       | 开票任务               |     15 |
| [task_lines](#task_lines)                                       | 任务应开与收票进度     |     22 |
| [task_documents](#task_documents)                               | 合同归档记录           |     14 |
| [task_notifications](#task_notifications)                       | 开票通知版本           |     16 |
| [task_events](#task_events)                                     | 任务事件历史           |     13 |
| [invoice_raw_records](#invoice_raw_records)                     | 发票原始来源           |      9 |
| [invoice_headers](#invoice_headers)                             | 发票当前票头           |     28 |
| [invoice_items](#invoice_items)                                 | 发票逻辑商品行         |     17 |
| [invoice_versions](#invoice_versions)                           | 发票不可变业务版本     |     13 |
| [matching_allocations](#matching_allocations)                   | 发票与采购行分配台账   |     35 |
| [matching_invoice_archive_jobs](#matching_invoice_archive_jobs) | 进项发票自动归档任务 | 10 |
| [matching_invoice_files](#matching_invoice_files) | 发票文件归档记录 | 12 |
| [sync_runs](#sync_runs)                                         | 同步运行记录           |     18 |
| [sync_cursors](#sync_cursors)                                   | 增量同步水位           |      6 |
| [sync_lemon_bindings](#sync_lemon_bindings) | 柠檬云已有账号绑定状态 | 8 |

<a id="source_suppliers"></a>

### source_suppliers｜供应商

一行一个业务线下的供应商主档。外贸来自 NS，电商可人工建档；同名不同业务线使用独立本地主键，当前没有税号字段。0066 迁移新增业务归属、人工版本与操作者，既有记录默认 trade。

结构依据：[表定义](../../backend/modules/source/entity/supplier.py)；业务说明：[source 模块](../../backend/modules/source/README.md)。

| 字段              | MySQL 类型        | 可空 | 默认                 | 中文含义                                                    |
| ----------------- | ----------------- | ---- | -------------------- | ----------------------------------------------------------- |
| `id`              | `BIGINT UNSIGNED` | 否   | 自增                 | 本地自增主键；与 NS 内部 ID、单号分开保存                   |
| `business_line` | `VARCHAR(20)` | 否 | trade | trade 外贸、ecommerce 电商，主档归属不可人工切换 |
| `revision` | `INTEGER` | 否 | 1 | 人工主档编辑版本 |
| `updated_by` | `VARCHAR(200)` | 否 | 空字符串 | 最后人工维护的认证操作者，NS 同步为空 |
| `ns_account` | `VARCHAR(100)` | 是 | — | 真实 NS 账套；手工电商主档为空 |
| `ns_internal_id` | `VARCHAR(190)` | 是 | — | 真实 NS 来源身份；电商主档为空 |
| `name`            | `VARCHAR(255)`    | 否   | —                    | 名称原文                                                    |
| `display_name`    | `VARCHAR(255)`    | 是   | —                    | NS 供应商人工维护的本地档案显示名称 |
| `display_name_normalized` | `VARCHAR(255)` | 是 | — | 显示名称的规范值，用于同业务线重名校验 |
| `name_normalized` | `VARCHAR(255)`    | 否   | —                    | 规范化后的名称，用于搜索、比对，不代替原名展示              |
| `is_active`       | `BOOL`            | 否   | 1                    | 当前是否有效；停用保留历史记录，不物理删除                  |
| `created_at`      | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录创建时间，UTC                                       |
| `updated_at`      | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录最后更新时间，UTC；由 DAO 更新                      |

**关联与约束**

- 主键：`id`。
- 唯一约束 `uq_source_supplier_ns`：`(ns_account, ns_internal_id)`。
- 查询索引 `ix_source_supplier_name`：`(ns_account, name_normalized)`；`ix_source_supplier_line_name`：`(business_line, name_normalized)`。
- 同业务线规范化同名在 source 模块写锁内核实，跨线同名不合并。

<a id="source_companies"></a>

### source_contract_stamps｜采购合同印章配置

按采购合同的需方全称配置。结构以[实体](../../backend/modules/source/entity/contract_stamp.py)与[迁移](../../backend/migrations/versions/0082_source_contract_stamps.py)为准。

| 字段 | 含义 |
| --- | --- |
| `title` | 需方全称，主键 |
| `content` | PNG 图片字节 |
| `revision` | 从 1 开始的配置版本，替换时递增 |
| `updated_by` | 最近维护人 |
| `created_at` / `updated_at` | 创建和最近更新时间，UTC |

### source_companies｜采购公司与申报主体目录

一行一个来源公司身份。采购公司与申报主体使用不同来源身份，不能仅因名称相同合并。

结构依据：[表定义](../../backend/modules/source/entity/company.py)；业务说明：[source 模块](../../backend/modules/source/README.md)。

| 字段              | MySQL 类型        | 可空 | 默认                 | 中文含义                                                    |
| ----------------- | ----------------- | ---- | -------------------- | ----------------------------------------------------------- |
| `id`              | `BIGINT UNSIGNED` | 否   | 自增                 | 本地自增主键；与 NS 内部 ID、单号分开保存                   |
| `ns_account`      | `VARCHAR(100)`    | 否   | —                    | NS 账套标识，用于隔离正式、沙箱等来源                       |
| `ns_internal_id`  | `VARCHAR(190)`    | 否   | —                    | NS 来源身份；与账套组合识别记录。公司身份可能带记录类型前缀 |
| `name`            | `VARCHAR(255)`    | 否   | —                    | 名称原文                                                    |
| `name_normalized` | `VARCHAR(255)`    | 否   | —                    | 规范化后的名称，用于搜索、比对，不代替原名展示              |
| `is_active`       | `BOOL`            | 否   | 1                    | 当前是否有效；停用保留历史记录，不物理删除                  |
| `created_at`      | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录创建时间，UTC                                       |
| `updated_at`      | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录最后更新时间，UTC；由 DAO 更新                      |

**关联与约束**

- 主键：`id`。
- 唯一约束 `uq_source_company_ns`：`(ns_account, ns_internal_id)`。

<a id="source_raw_records"></a>

### source_raw_records｜NS 原始数据

一行一个来源身份的一版原始内容；内容变化追加记录，保留追溯证据。

结构依据：[表定义](../../backend/modules/source/entity/raw_record.py)；业务说明：[source 模块](../../backend/modules/source/README.md)。

| 字段             | MySQL 类型        | 可空 | 默认                 | 中文含义                                                    |
| ---------------- | ----------------- | ---- | -------------------- | ----------------------------------------------------------- |
| `id`             | `BIGINT UNSIGNED` | 否   | 自增                 | 本地自增主键；与 NS 内部 ID、单号分开保存                   |
| `ns_account`     | `VARCHAR(100)`    | 否   | —                    | NS 账套标识，用于隔离正式、沙箱等来源                       |
| `record_type`    | `VARCHAR(100)`    | 否   | —                    | NS 原始记录类型；关联依据使用 relation_evidence             |
| `ns_internal_id` | `VARCHAR(190)`    | 否   | —                    | NS 来源身份；与账套组合识别记录。公司身份可能带记录类型前缀 |
| `payload`        | `JSON`            | 否   | —                    | 来源业务原值及关联重建依据 JSON，供追溯                       |
| `payload_sha256` | `CHAR(64)`        | 否   | —                    | 原始内容 SHA-256；相同来源身份及摘要不重复存储              |
| `fetched_at`     | `DATETIME(6)`     | 否   | —                    | 取得该原始数据的时间，UTC                                   |
| `created_at`     | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录创建时间，UTC                                       |
| `updated_at`     | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录最后更新时间，UTC；由 DAO 更新                      |

**关联与约束**

- 主键：`id`。
- 唯一约束 `uq_source_raw_content`：`(ns_account, record_type, ns_internal_id, payload_sha256)`。

<a id="source_parent_orders"></a>

### source_parent_orders｜母采购单

一行一张 NS 母采购单。当前重点同步单头、币种、汇率及原始引用，为子采购继承币种。

结构依据：[表定义](../../backend/modules/source/entity/parent_order.py)；业务说明：[source 模块](../../backend/modules/source/README.md)。

| 字段                   | MySQL 类型        | 可空 | 默认                 | 中文含义                                                                                  |
| ---------------------- | ----------------- | ---- | -------------------- | ----------------------------------------------------------------------------------------- |
| `id`                   | `BIGINT UNSIGNED` | 否   | 自增                 | 本地自增主键；与 NS 内部 ID、单号分开保存                                                 |
| `ns_account`           | `VARCHAR(100)`    | 否   | —                    | NS 账套标识，用于隔离正式、沙箱等来源                                                     |
| `ns_internal_id`       | `VARCHAR(190)`    | 否   | —                    | NS 来源身份；与账套组合识别记录。公司身份可能带记录类型前缀                               |
| `ns_record_type`       | `VARCHAR(100)`    | 否   | —                    | NS 单据记录类型，母采购为 purchaseOrder                                                   |
| `order_no`             | `VARCHAR(150)`    | 是   | —                    | 采购单号，业务展示与检索用                                                                |
| `order_date`           | `DATE`            | 是   | —                    | 采购单业务日期                                                                            |
| `supplier_id`          | `BIGINT UNSIGNED` | 是   | —                    | 供应商本地主键，指向 source_suppliers.id                                                  |
| `company_id`           | `BIGINT UNSIGNED` | 是   | —                    | 采购公司本地主键，指向 source_companies.id                                                |
| `currency`             | `VARCHAR(20)`     | 是   | —                    | 业务币种代码，例如 CNY；不是汇率                                                          |
| `total_amount`         | `DECIMAL(24, 6)`  | 是   | —                    | 来源单头的整单金额；不能与行金额重复累加                                                  |
| `source_modified_at`   | `DATETIME(6)`     | 是   | —                    | 来源系统修改时间，用于识别旧版本                                                          |
| `ns_created_at`        | `DATETIME(6)`     | 是   | —                    | NS 报关单创建时间（created），UTC；归档月份按中国时间取（迁移 0027）                     |
| `synced_at`            | `DATETIME(6)`     | 否   | —                    | 本次成功保存来源数据的时间，UTC                                                           |
| `is_active`            | `BOOL`            | 否   | 1                    | 当前是否有效；停用保留历史记录，不物理删除                                                |
| `raw_record_id`        | `BIGINT UNSIGNED` | 是   | —                    | 对应原始数据版本 ID；source 表指向 source_raw_records，invoice 表指向 invoice_raw_records |
| `currency_internal_id` | `VARCHAR(100)`    | 是   | —                    | NS 币种记录内部 ID，供追溯；与 CNY 等币种代码不同                                         |
| `created_at`           | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录创建时间，UTC                                                                     |
| `updated_at`           | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录最后更新时间，UTC；由 DAO 更新                                                    |
| `exchange_rate`        | `DECIMAL(28, 12)` | 是   | —                    | 母采购单的 NS exchangerate 汇率；当前只保存，不自动换汇                                   |

**关联与约束**

- 主键：`id`。
- 唯一约束 `uq_source_parent_ns`：`(ns_account, ns_internal_id)`。
- 数据库外键：`company_id` → `source_companies.id`。
- 数据库外键：`raw_record_id` → `source_raw_records.id`。
- 数据库外键：`supplier_id` → `source_suppliers.id`。
- 查询索引 `ix_source_parent_no`：`(ns_account, order_no)`。

<a id="source_sales_orders"></a>

### source_sales_orders｜销售单单头

同步时按子采购单的销售单引用读取（迁移 0029，2026-10-23）。报关申报价按其汇率换算为人民币，用于财务核对申报幅度与发票价格校验；不参与报关单内容摘要，汇率变化不触发重审。读取失败时保留原值并提示，不影响单据保存。

结构依据：[表定义](../../backend/modules/source/entity/sales_order.py)；业务说明：[source 模块](../../backend/modules/source/README.md)。

| 字段 | MySQL 类型 | 可空 | 默认 | 中文含义 |
| --- | --- | --- | --- | --- |
| `id` | `BIGINT UNSIGNED` | 否 | 自增 | 本地自增主键 |
| `ns_account` | `VARCHAR(100)` | 否 | — | NS 账套标识 |
| `ns_internal_id` | `VARCHAR(190)` | 否 | — | NS 销售单内部 ID |
| `order_no` | `VARCHAR(150)` | 是 | — | 销售单号（NS tranid），与报关行销售订单号对照 |
| `currency` | `VARCHAR(20)` | 是 | — | 币种代码；无法识别时为空 |
| `currency_name` | `VARCHAR(100)` | 是 | — | NS 返回的币种名称原文 |
| `exchange_rate` | `DECIMAL(28,12)` | 是 | — | NS exchangerate；缺失为空，不以 1 代替 |
| `synced_at` | `DATETIME(6)` | 否 | — | 本次成功保存来源数据的时间，UTC |
| `created_at` | `DATETIME(6)` | 否 | CURRENT_TIMESTAMP(6) | 本地记录创建时间，UTC |
| `updated_at` | `DATETIME(6)` | 否 | CURRENT_TIMESTAMP(6) | 本地记录最后更新时间，UTC；由 DAO 更新 |

**关联与约束**

- 主键：`id`。
- 唯一约束 `uq_source_sales_ns`：`(ns_account, ns_internal_id)`。

<a id="source_parent_order_lines"></a>

### source_parent_order_lines｜母采购明细

一行一个母采购商品行。已有表定义；当前 source 保存链路未发现该表写入，不能据此认定母采购明细已完整入库。

结构依据：[表定义](../../backend/modules/source/entity/parent_order_line.py)；业务说明：[source 模块](../../backend/modules/source/README.md)。

| 字段               | MySQL 类型        | 可空 | 默认                 | 中文含义                                                         |
| ------------------ | ----------------- | ---- | -------------------- | ---------------------------------------------------------------- |
| `id`               | `BIGINT UNSIGNED` | 否   | 自增                 | 本地自增主键；与 NS 内部 ID、单号分开保存                        |
| `parent_order_id`  | `BIGINT UNSIGNED` | 否   | —                    | 母采购单本地主键，指向 source_parent_orders.id                   |
| `source_line_key`  | `VARCHAR(190)`    | 否   | —                    | 同一单据内的稳定来源行身份；与显示行号分开                       |
| `line_no`          | `VARCHAR(40)`     | 是   | —                    | 来源显示行号，不单独作为稳定业务身份                             |
| `item_code`        | `VARCHAR(150)`    | 是   | —                    | 来源商品编码                                                     |
| `item_name`        | `VARCHAR(500)`    | 是   | —                    | 商品名称原文                                                     |
| `declaration_name` | `VARCHAR(500)`    | 是   | —                    | 报关品名，可能不同于采购或发票品名                               |
| `specification`    | `VARCHAR(500)`    | 是   | —                    | 商品规格型号                                                     |
| `quantity`         | `DECIMAL(26, 8)`  | 是   | —                    | 该表所属业务口径的数量，与本行 unit 配套                         |
| `unit`             | `VARCHAR(50)`     | 是   | —                    | 该表所属业务口径的单位，与本行 quantity 配套                     |
| `unit_price`       | `DECIMAL(24, 8)`  | 是   | —                    | 来源单价；税口径以对应来源映射为准，不能据此覆盖来源金额         |
| `amount`           | `DECIMAL(24, 6)`  | 是   | —                    | 母采购来源行金额；当前明细写入未接入，税口径需以后续来源映射核实 |
| `is_active`        | `BOOL`            | 否   | 1                    | 当前是否有效；停用保留历史记录，不物理删除                       |
| `created_at`       | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录创建时间，UTC                                            |
| `updated_at`       | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录最后更新时间，UTC；由 DAO 更新                           |

**关联与约束**

- 主键：`id`。
- 唯一约束 `uq_source_parent_line`：`(parent_order_id, source_line_key)`。
- 数据库外键：`parent_order_id` → `source_parent_orders.id`。

<a id="source_purchase_orders"></a>

### source_purchase_orders｜子采购单

一行一张子采购单，保存供应商、采购公司、母单与币种来源。currency_source 为 parent_order 或 unresolved；人工核实币种保存在 review，不回写本表。

结构依据：[表定义](../../backend/modules/source/entity/purchase_order.py)；业务说明：[source 模块](../../backend/modules/source/README.md)。

| 字段                     | MySQL 类型        | 可空 | 默认                 | 中文含义                                                                                  |
| ------------------------ | ----------------- | ---- | -------------------- | ----------------------------------------------------------------------------------------- |
| `id`                     | `BIGINT UNSIGNED` | 否   | 自增                 | 本地自增主键；与 NS 内部 ID、单号分开保存                                                 |
| `ns_account`             | `VARCHAR(100)`    | 否   | —                    | NS 账套标识，用于隔离正式、沙箱等来源                                                     |
| `ns_internal_id`         | `VARCHAR(190)`    | 否   | —                    | NS 来源身份；与账套组合识别记录。公司身份可能带记录类型前缀                               |
| `order_no`               | `VARCHAR(150)`    | 否   | —                    | 采购单号，业务展示与检索用                                                                |
| `order_date`             | `DATE`            | 是   | —                    | 采购单业务日期                                                                            |
| `pl_no`                  | `VARCHAR(100)`    | 是   | —                    | PL / Packing 编号，用于采购报关查询与关联                                                 |
| `parent_order_id`        | `BIGINT UNSIGNED` | 是   | —                    | 母采购单本地主键，指向 source_parent_orders.id                                            |
| `parent_relation_status` | `VARCHAR(24)`     | 否   | unknown              | 母单关系：unknown 待查明；no_parent 已确认无母单；linked 已关联                           |
| `supplier_id`            | `BIGINT UNSIGNED` | 是   | —                    | 供应商本地主键，指向 source_suppliers.id                                                  |
| `company_id`             | `BIGINT UNSIGNED` | 是   | —                    | 采购公司本地主键，指向 source_companies.id                                                |
| `currency`               | `VARCHAR(20)`     | 是   | —                    | 业务币种代码，例如 CNY；不是汇率                                                          |
| `total_amount`           | `DECIMAL(24, 6)`  | 是   | —                    | 来源单头的整单金额；不能与行金额重复累加                                                  |
| `detail_status`          | `VARCHAR(24)`     | 否   | pending              | 明细完整性：pending 待补齐；complete 完整；failed 失败或身份待核实                        |
| `source_modified_at`     | `DATETIME(6)`     | 是   | —                    | 来源系统修改时间，用于识别旧版本                                                          |
| `synced_at`              | `DATETIME(6)`     | 否   | —                    | 本次成功保存来源数据的时间，UTC                                                           |
| `is_active`              | `BOOL`            | 否   | 1                    | 当前是否有效；停用保留历史记录，不物理删除                                                |
| `raw_record_id`          | `BIGINT UNSIGNED` | 是   | —                    | 对应原始数据版本 ID；source 表指向 source_raw_records，invoice 表指向 invoice_raw_records |
| `currency_raw_record_id` | `BIGINT UNSIGNED` | 是   | —                    | 继承币种所依据的母采购原始快照 ID，逻辑指向 source_raw_records.id                         |
| `created_at`             | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录创建时间，UTC                                                                     |
| `updated_at`             | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录最后更新时间，UTC；由 DAO 更新                                                    |
| `parent_order_no`        | `VARCHAR(150)`    | 是   | —                    | 来源提供的母采购单号文本；与母单本地主键分开                                              |
| `currency_source`        | `VARCHAR(24)`     | 否   | unresolved           | 币种来源，具体可用值见本表说明                                                            |
| `currency_issue`         | `VARCHAR(300)`    | 是   | —                    | 币种待核实原因                                                                            |
| `sales_order_id`         | `BIGINT UNSIGNED` | 是   | —                    | 子采购单对应的销售单本地主键（NS custrecord_swc_subpo_so），指向 source_sales_orders.id（迁移 0029） |

**关联与约束**

- 主键：`id`。
- 唯一约束 `uq_source_purchase_ns`：`(ns_account, ns_internal_id)`。
- 数据库外键：`company_id` → `source_companies.id`。
- 数据库外键：`parent_order_id` → `source_parent_orders.id`。
- 数据库外键：`raw_record_id` → `source_raw_records.id`。
- 数据库外键：`supplier_id` → `source_suppliers.id`。
- 查询索引 `ix_source_purchase_no`：`(ns_account, order_no)`。
- 查询索引 `ix_source_purchase_pl`：`(ns_account, pl_no)`。
- 查询索引 `ix_source_purchase_supplier`：`(supplier_id)`。
- 数据库检查：`currency_source IN ('parent_order','unresolved')`。
- 数据库检查：`detail_status IN ('pending','complete','failed')`。
- 数据库检查：`parent_relation_status IN ('unknown','no_parent','linked')`。

<a id="source_purchase_order_lines"></a>

### source_purchase_order_lines｜子采购明细／开票单元

一行一个子采购商品行，是审核、任务、分配共同跟踪的业务身份。quantity / unit 是采购口径；declared_quantity / declared_unit 只用于报关核对。

结构依据：[表定义](../../backend/modules/source/entity/purchase_order_line.py)；业务说明：[source 模块](../../backend/modules/source/README.md)。

| 字段                   | MySQL 类型        | 可空 | 默认                 | 中文含义                                                                  |
| ---------------------- | ----------------- | ---- | -------------------- | ------------------------------------------------------------------------- |
| `id`                   | `BIGINT UNSIGNED` | 否   | 自增                 | 本地自增主键；与 NS 内部 ID、单号分开保存                                 |
| `purchase_order_id`    | `BIGINT UNSIGNED` | 否   | —                    | 子采购单本地主键，指向 source_purchase_orders.id                          |
| `source_line_key`      | `VARCHAR(190)`    | 否   | —                    | 同一单据内的稳定来源行身份；与显示行号分开                                |
| `line_no`              | `VARCHAR(40)`     | 是   | —                    | 来源显示行号，不单独作为稳定业务身份                                      |
| `item_code`            | `VARCHAR(150)`    | 是   | —                    | 来源商品编码                                                              |
| `item_name`            | `VARCHAR(500)`    | 是   | —                    | 商品名称原文                                                              |
| `item_name_normalized` | `VARCHAR(500)`    | 是   | —                    | 规范化品名，用于比对                                                      |
| `declaration_name`     | `VARCHAR(500)`    | 是   | —                    | 报关品名，可能不同于采购或发票品名                                        |
| `specification`        | `VARCHAR(500)`    | 是   | —                    | 商品规格型号                                                              |
| `quantity`             | `DECIMAL(26, 8)`  | 是   | —                    | 子采购采购数量，是开票口径；与 unit 配套                                  |
| `unit`                 | `VARCHAR(50)`     | 是   | —                    | 采购单位，NS custrecord_swc_subpo_item_unit；未返回时为 NULL              |
| `declared_quantity`    | `DECIMAL(26, 8)`  | 是   | —                    | 报关数量；与 declared_unit 配套，不直接代替采购开票数量                   |
| `declared_unit`        | `VARCHAR(50)`     | 是   | —                    | 报关数量单位                                                              |
| `unit_price`           | `DECIMAL(24, 8)`  | 是   | —                    | 子采购含税单价；NS ratewithrate 是单价，不是汇率                          |
| `amount`               | `DECIMAL(24, 6)`  | 是   | —                    | 该行金额；采购审核、任务分配使用含税口径，来源缺失保留 NULL               |
| `amount_status`        | `VARCHAR(24)`     | 否   | matched              | 金额来源状态：matched 已取得；source_missing 来源缺失；不表示发票匹配通过 |
| `is_active`            | `BOOL`            | 否   | 1                    | 当前是否有效；停用保留历史记录，不物理删除                                |
| `created_at`           | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录创建时间，UTC                                                     |
| `updated_at`           | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录最后更新时间，UTC；由 DAO 更新                                    |

**关联与约束**

- 主键：`id`。
- 唯一约束 `uq_source_purchase_line`：`(purchase_order_id, source_line_key)`。
- 数据库外键：`purchase_order_id` → `source_purchase_orders.id`。
- 数据库检查：`amount_status IN ('matched','source_missing')`。

<a id="source_customs_declarations"></a>

### source_customs_declarations｜报关单

一行一张报关单。content_sha256 覆盖报关与关联子采购的展示内容，供审核检测变化；relation_status 只说明依据完整性。

结构依据：[表定义](../../backend/modules/source/entity/customs_declaration.py)；业务说明：[source 模块](../../backend/modules/source/README.md)。

| 字段                   | MySQL 类型        | 可空 | 默认                 | 中文含义                                                                                  |
| ---------------------- | ----------------- | ---- | -------------------- | ----------------------------------------------------------------------------------------- |
| `id`                   | `BIGINT UNSIGNED` | 否   | 自增                 | 本地自增主键；与 NS 内部 ID、单号分开保存                                                 |
| `ns_account`           | `VARCHAR(100)`    | 否   | —                    | NS 账套标识，用于隔离正式、沙箱等来源                                                     |
| `ns_internal_id`       | `VARCHAR(190)`    | 否   | —                    | NS 来源身份；与账套组合识别记录。公司身份可能带记录类型前缀                               |
| `record_no`            | `VARCHAR(150)`    | 是   | —                    | NS 报关记录的 CD 编号，与真实海关报关单号不同                                             |
| `declaration_no`       | `VARCHAR(150)`    | 是   | —                    | 真实报关单号                                                                              |
| `declaration_date`     | `DATE`            | 是   | —                    | 报关业务日期                                                                              |
| `declarant_company_id` | `BIGINT UNSIGNED` | 是   | —                    | 申报主体本地主键，指向 source_companies.id；不等同于采购公司                              |
| `detail_status`        | `VARCHAR(24)`     | 否   | pending              | 明细完整性：pending 待补齐；complete 完整；failed 失败或身份待核实                        |
| `relation_status`      | `VARCHAR(24)`     | 否   | partial              | 关联依据完整性：partial 不完整；complete 完整；不代表财务审核通过                         |
| `relation_issues`      | `JSON`            | 是   | —                    | 关联依据缺失或冲突的原因列表                                                              |
| `content_sha256`       | `CHAR(64)`        | 是   | —                    | 业务内容 SHA-256，用于版本核对；具体范围见本表说明                                        |
| `source_modified_at`   | `DATETIME(6)`     | 是   | —                    | 来源系统修改时间，用于识别旧版本                                                          |
| `synced_at`            | `DATETIME(6)`     | 否   | —                    | 本次成功保存来源数据的时间，UTC                                                           |
| `is_active`            | `BOOL`            | 否   | 1                    | 当前是否有效；停用保留历史记录，不物理删除                                                |
| `raw_record_id`        | `BIGINT UNSIGNED` | 是   | —                    | 对应原始数据版本 ID；source 表指向 source_raw_records，invoice 表指向 invoice_raw_records |
| `created_at`           | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录创建时间，UTC                                                                     |
| `updated_at`           | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录最后更新时间，UTC；由 DAO 更新                                                    |

**关联与约束**

- 主键：`id`。
- 唯一约束 `uq_source_customs_ns`：`(ns_account, ns_internal_id)`。
- 数据库外键：`declarant_company_id` → `source_companies.id`。
- 数据库外键：`raw_record_id` → `source_raw_records.id`。
- 查询索引 `ix_source_customs_number`：`(ns_account, declaration_no)`。
- 查询索引 `ix_source_customs_record`：`(ns_account, record_no)`。
- 数据库检查：`detail_status IN ('pending','complete','failed')`。
- 数据库检查：`relation_status IN ('partial','complete')`。

<a id="source_customs_lines"></a>

### source_customs_lines｜报关明细

一行一条报关来源明细，保存 PL、销售单、公司、货源地及两组数量单位。数量、单价、金额按 NS 字段映射保存，不直接作为子采购应开值。

结构依据：[表定义](../../backend/modules/source/entity/customs_line.py)；业务说明：[source 模块](../../backend/modules/source/README.md)。

| 字段                     | MySQL 类型        | 可空 | 默认                 | 中文含义                                                                         |
| ------------------------ | ----------------- | ---- | -------------------- | -------------------------------------------------------------------------------- |
| `id`                     | `BIGINT UNSIGNED` | 否   | 自增                 | 本地自增主键；与 NS 内部 ID、单号分开保存                                        |
| `customs_declaration_id` | `BIGINT UNSIGNED` | 否   | —                    | 报关单本地主键，指向 source_customs_declarations.id                              |
| `source_line_key`        | `VARCHAR(190)`    | 否   | —                    | 同一单据内的稳定来源行身份；与显示行号分开                                       |
| `line_no`                | `VARCHAR(40)`     | 是   | —                    | 来源显示行号，不单独作为稳定业务身份                                             |
| `pl_no`                  | `VARCHAR(100)`    | 是   | —                    | PL / Packing 编号，用于采购报关查询与关联                                        |
| `sales_order_no`         | `VARCHAR(150)`    | 是   | —                    | 关联销售订单号                                                                   |
| `company_id`             | `BIGINT UNSIGNED` | 是   | —                    | 采购公司本地主键，指向 source_companies.id                                       |
| `origin_place`           | `VARCHAR(255)`    | 是   | —                    | 货源地                                                                           |
| `item_code`              | `VARCHAR(150)`    | 是   | —                    | 来源商品编码                                                                     |
| `declaration_name`       | `VARCHAR(500)`    | 是   | —                    | 报关品名，可能不同于采购或发票品名                                               |
| `specification`          | `VARCHAR(500)`    | 是   | —                    | 商品规格型号                                                                     |
| `quantity`               | `DECIMAL(26, 8)`  | 是   | —                    | 该表所属业务口径的数量，与本行 unit 配套                                         |
| `unit`                   | `VARCHAR(50)`     | 是   | —                    | 该表所属业务口径的单位，与本行 quantity 配套                                     |
| `declared_quantity`      | `DECIMAL(26, 8)`  | 是   | —                    | 报关数量；与 declared_unit 配套，不直接代替采购开票数量                          |
| `declared_unit`          | `VARCHAR(50)`     | 是   | —                    | 报关数量单位                                                                     |
| `declared_unit_price`    | `DECIMAL(24, 8)`  | 是   | —                    | 申报单价（NS custrecord_swc_grossamountzj），与 declared_quantity / declared_unit 配套；申报幅度与发票单价校验使用它（`0034` 新增） |
| `unit_price`             | `DECIMAL(24, 8)`  | 是   | —                    | 来源单价；税口径以对应来源映射为准，不能据此覆盖来源金额                         |
| `amount`                 | `DECIMAL(24, 6)`  | 是   | —                    | 报关来源行金额，按配置映射；与本行 currency 配套，不能直接代替子采购应开含税金额 |
| `currency`               | `VARCHAR(20)`     | 是   | —                    | 业务币种代码，例如 CNY；不是汇率                                                 |
| `is_active`              | `BOOL`            | 否   | 1                    | 当前是否有效；停用保留历史记录，不物理删除                                       |
| `created_at`             | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录创建时间，UTC                                                            |
| `updated_at`             | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录最后更新时间，UTC；由 DAO 更新                                           |

**关联与约束**

- 主键：`id`。
- 唯一约束 `uq_source_customs_line`：`(customs_declaration_id, source_line_key)`。
- 数据库外键：`company_id` → `source_companies.id`。
- 数据库外键：`customs_declaration_id` → `source_customs_declarations.id`。
- 查询索引 `ix_source_customs_line_pl`：`(pl_no)`。

<a id="source_customs_purchase_links"></a>

### source_customs_purchase_links｜报关与子采购关联

一行一条单头级或行级关联。status：active 当前有效，stale 已过期。ns_reference 和 local_packing 已有实现；ns_v3 为允许的证据类型，模块文档注明尚未生成行级关联，原结果先存原始依据。

结构依据：[表定义](../../backend/modules/source/entity/customs_purchase_link.py)；业务说明：[source 模块](../../backend/modules/source/README.md)。

| 字段                     | MySQL 类型        | 可空 | 默认                 | 中文含义                                                                            |
| ------------------------ | ----------------- | ---- | -------------------- | ----------------------------------------------------------------------------------- |
| `id`                     | `BIGINT UNSIGNED` | 否   | 自增                 | 本地自增主键；与 NS 内部 ID、单号分开保存                                           |
| `customs_declaration_id` | `BIGINT UNSIGNED` | 否   | —                    | 报关单本地主键，指向 source_customs_declarations.id                                 |
| `purchase_order_id`      | `BIGINT UNSIGNED` | 否   | —                    | 子采购单本地主键，指向 source_purchase_orders.id                                    |
| `customs_line_id`        | `BIGINT UNSIGNED` | 是   | —                    | 报关明细 ID，指向 source_customs_lines.id；未定位到行时可为空                       |
| `purchase_line_id`       | `BIGINT UNSIGNED` | 是   | —                    | 子采购明细 ID，指向 source_purchase_order_lines.id；开票业务围绕此身份组织          |
| `evidence`               | `VARCHAR(24)`     | 否   | —                    | 关联证据类别：ns_reference NS 引用；ns_v3 整单关联；local_packing 本地 Packing 定位 |
| `status`                 | `VARCHAR(24)`     | 否   | active               | 本条记录的业务状态，含义见本表状态说明                                              |
| `customs_line_key`       | `BIGINT UNSIGNED` | 是   | 自动生成             | 自动生成：customs_line_id 为空时取 0，避免空值绕过关联唯一约束                      |
| `purchase_line_key`      | `BIGINT UNSIGNED` | 是   | 自动生成             | 自动生成：purchase_line_id 为空时取 0，避免空值绕过关联唯一约束                     |
| `synced_at`              | `DATETIME(6)`     | 否   | —                    | 本次成功保存来源数据的时间，UTC                                                     |
| `created_at`             | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录创建时间，UTC                                                               |
| `updated_at`             | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录最后更新时间，UTC；由 DAO 更新                                              |

**关联与约束**

- 主键：`id`。
- 唯一约束 `uq_source_link`：`(customs_declaration_id, purchase_order_id, customs_line_key, purchase_line_key)`。
- 数据库外键：`customs_declaration_id` → `source_customs_declarations.id`。
- 数据库外键：`customs_line_id` → `source_customs_lines.id`。
- 数据库外键：`purchase_line_id` → `source_purchase_order_lines.id`。
- 数据库外键：`purchase_order_id` → `source_purchase_orders.id`。
- 查询索引 `ix_source_link_purchase`：`(purchase_order_id, status)`。
- 查询索引 `ix_source_link_purchase_line`：`(purchase_line_id)`。
- 数据库检查：`evidence IN ('ns_reference','ns_v3','local_packing')`。
- 数据库检查：`status IN ('active','stale')`。

<a id="review_records"></a>

### review_records｜报关审核记录

一行一次整单审核通过。status：active 当前记录，superseded 被后次审核替代；active 仍须结合来源摘要和开票依据判断是否可继续操作。

结构依据：[表定义](../../backend/modules/review/entity/record.py)；业务说明：[review 模块](../../backend/modules/review/README.md)。

| 字段                     | MySQL 类型        | 可空 | 默认                 | 中文含义                                                                       |
| ------------------------ | ----------------- | ---- | -------------------- | ------------------------------------------------------------------------------ |
| `id`                     | `BIGINT UNSIGNED` | 否   | 自增                 | 本地自增主键；与 NS 内部 ID、单号分开保存                                      |
| `ns_account`             | `VARCHAR(100)`    | 否   | —                    | NS 账套标识，用于隔离正式、沙箱等来源                                          |
| `customs_declaration_id` | `BIGINT UNSIGNED` | 否   | —                    | 报关单本地主键，指向 source_customs_declarations.id                            |
| `record_no`              | `VARCHAR(150)`    | 是   | —                    | NS 报关记录的 CD 编号，与真实海关报关单号不同                                  |
| `revision`               | `INTEGER`         | 否   | —                    | 同一业务对象的递增版本号；具体对象见唯一约束                                   |
| `content_sha256`         | `CHAR(64)`        | 否   | —                    | 业务内容 SHA-256，用于版本核对；具体范围见本表说明                             |
| `status`                 | `VARCHAR(24)`     | 否   | active               | 本条记录的业务状态，含义见本表状态说明                                         |
| `approved_by`            | `VARCHAR(200)`    | 否   | —                    | 审核通过的认证操作者                                                           |
| `approved_at`            | `DATETIME(6)`     | 否   | —                    | 审核通过时间，UTC                                                              |
| `note`                   | `VARCHAR(300)`    | 是   | —                    | 人工备注或登记说明，具体长度见类型                                             |
| `active_declaration_id`  | `BIGINT UNSIGNED` | 是   | 自动生成             | 自动生成：active 审核取报关单 ID，否则为空；保证每张报关单最多一条 active 记录 |
| `created_at`             | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录创建时间，UTC                                                          |
| `updated_at`             | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录最后更新时间，UTC；由 DAO 更新                                         |

**关联与约束**

- 主键：`id`。
- 唯一约束 `uq_review_active`：`(active_declaration_id)`。
- 唯一约束 `uq_review_revision`：`(customs_declaration_id, revision)`。
- 数据库检查：`status IN ('active','superseded')`。

<a id="review_lines"></a>

### review_lines｜审核冻结明细

一行一条本次审核冻结的子采购行。保存当时品名、规格、采购数量单位和含税金额，并引用全局开票依据；同一采购行可出现在多次报关审核中。

结构依据：[表定义](../../backend/modules/review/entity/line.py)；业务说明：[review 模块](../../backend/modules/review/README.md)。

| 字段                | MySQL 类型        | 可空 | 默认                 | 中文含义                                                                   |
| ------------------- | ----------------- | ---- | -------------------- | -------------------------------------------------------------------------- |
| `id`                | `BIGINT UNSIGNED` | 否   | 自增                 | 本地自增主键；与 NS 内部 ID、单号分开保存                                  |
| `review_id`         | `BIGINT UNSIGNED` | 否   | —                    | 报关审核记录 ID，指向 review_records.id                                    |
| `purchase_order_id` | `BIGINT UNSIGNED` | 否   | —                    | 子采购单本地主键，指向 source_purchase_orders.id                           |
| `purchase_line_id`  | `BIGINT UNSIGNED` | 否   | —                    | 子采购明细 ID，指向 source_purchase_order_lines.id；开票业务围绕此身份组织 |
| `customs_line_id`   | `BIGINT UNSIGNED` | 是   | —                    | 报关明细 ID，指向 source_customs_lines.id；未定位到行时可为空              |
| `supplier_id`       | `BIGINT UNSIGNED` | 是   | —                    | 供应商本地主键，指向 source_suppliers.id                                   |
| `company_id`        | `BIGINT UNSIGNED` | 是   | —                    | 采购公司本地主键，指向 source_companies.id                                 |
| `order_no`          | `VARCHAR(150)`    | 否   | —                    | 采购单号，业务展示与检索用                                                 |
| `item_name`         | `VARCHAR(500)`    | 是   | —                    | 商品名称原文                                                               |
| `specification`     | `VARCHAR(500)`    | 是   | —                    | 商品规格型号                                                               |
| `currency`          | `VARCHAR(20)`     | 是   | —                    | 业务币种代码，例如 CNY；不是汇率                                           |
| `quantity`          | `DECIMAL(26, 8)`  | 是   | —                    | 该表所属业务口径的数量，与本行 unit 配套                                   |
| `unit`              | `VARCHAR(50)`     | 是   | —                    | 该表所属业务口径的单位，与本行 quantity 配套                               |
| `amount`            | `DECIMAL(24, 6)`  | 是   | —                    | 该行金额；采购审核、任务分配使用含税口径，来源缺失保留 NULL                |
| `line_sha256`       | `CHAR(64)`        | 否   | —                    | 冻结时的子采购行内容摘要                                                   |
| `purchase_basis_id` | `BIGINT UNSIGNED` | 是   | —                    | 全局子采购行开票依据版本 ID，逻辑指向 review_purchase_bases.id             |
| `created_at`        | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录创建时间，UTC                                                      |
| `updated_at`        | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录最后更新时间，UTC；由 DAO 更新                                     |

**关联与约束**

- 主键：`id`。
- 唯一约束 `uq_review_line`：`(review_id, purchase_line_id)`。
- 数据库外键：`review_id` → `review_records.id`。
- 查询索引 `ix_review_line_purchase`：`(purchase_line_id)`。

<a id="review_purchase_bases"></a>

### review_purchase_bases｜全局开票依据版本

一行一条子采购行的一版开票依据。跨报关审核复用，防止重复增加应开量。status：active 当前依据，review_required 来源变化或历史证据不足待重审，superseded 已替代。币种来源包括 parent_order、manual_verified、unresolved；active 也不代表缺失币种等业务条件自动满足。

结构依据：[表定义](../../backend/modules/review/entity/purchase_basis.py)；业务说明：[review 模块](../../backend/modules/review/README.md)。

| 字段                       | MySQL 类型        | 可空 | 默认                 | 中文含义                                                                                           |
| -------------------------- | ----------------- | ---- | -------------------- | -------------------------------------------------------------------------------------------------- |
| `id`                       | `BIGINT UNSIGNED` | 否   | 自增                 | 本地自增主键；与 NS 内部 ID、单号分开保存                                                          |
| `ns_account`               | `VARCHAR(100)`    | 否   | —                    | NS 账套标识，用于隔离正式、沙箱等来源                                                              |
| `purchase_order_id`        | `BIGINT UNSIGNED` | 否   | —                    | 子采购单本地主键，指向 source_purchase_orders.id                                                   |
| `purchase_line_id`         | `BIGINT UNSIGNED` | 否   | —                    | 子采购明细 ID，指向 source_purchase_order_lines.id；开票业务围绕此身份组织                         |
| `revision`                 | `INTEGER`         | 否   | —                    | 同一业务对象的递增版本号；具体对象见唯一约束                                                       |
| `status`                   | `VARCHAR(24)`     | 否   | —                    | 本条记录的业务状态，含义见本表状态说明                                                             |
| `current_purchase_line_id` | `BIGINT UNSIGNED` | 是   | 自动生成             | 自动生成：未被 superseded 的依据取子采购行 ID；active 和 review_required 均占当前唯一位置          |
| `supplier_id`              | `BIGINT UNSIGNED` | 是   | —                    | 供应商本地主键，指向 source_suppliers.id                                                           |
| `company_id`               | `BIGINT UNSIGNED` | 是   | —                    | 采购公司本地主键，指向 source_companies.id                                                         |
| `currency`                 | `VARCHAR(20)`     | 是   | —                    | 业务币种代码，例如 CNY；不是汇率                                                                   |
| `quantity`                 | `DECIMAL(26, 8)`  | 是   | —                    | 该表所属业务口径的数量，与本行 unit 配套                                                           |
| `unit`                     | `VARCHAR(50)`     | 是   | —                    | 该表所属业务口径的单位，与本行 quantity 配套                                                       |
| `amount`                   | `DECIMAL(24, 6)`  | 是   | —                    | 该行金额；采购审核、任务分配使用含税口径，来源缺失保留 NULL                                        |
| `currency_source`          | `VARCHAR(24)`     | 否   | —                    | 币种来源，具体可用值见本表说明                                                                     |
| `source_sha256`            | `CHAR(64)`        | 否   | —                    | 冻结时子采购来源关键内容摘要；用于检查来源是否变化                                                 |
| `basis_sha256`             | `CHAR(64)`        | 否   | —                    | 开票依据内容摘要，包含冻结值和相关核实证据；相同依据可复用                                         |
| `source_refs`              | `JSON`            | 否   | —                    | 来源版本引用 JSON；当前保存 purchase_raw_record_id、currency_raw_record_id；历史回填另带缺证据原因 |
| `currency_evidence`        | `JSON`            | 是   | —                    | 人工币种核实证据 JSON：reference 引用、note 说明、actor 操作者、at 时间、sourceSha256 来源摘要     |
| `origin_review_id`         | `BIGINT UNSIGNED` | 否   | —                    | 首次建立此依据的报关审核 ID，逻辑指向 review_records.id                                            |
| `approved_by`              | `VARCHAR(200)`    | 否   | —                    | 审核通过的认证操作者                                                                               |
| `approved_at`              | `DATETIME(6)`     | 否   | —                    | 审核通过时间，UTC                                                                                  |
| `created_at`               | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录创建时间，UTC                                                                              |
| `updated_at`               | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录最后更新时间，UTC；由 DAO 更新                                                             |

**关联与约束**

- 主键：`id`。
- 唯一约束 `uq_review_basis_current`：`(current_purchase_line_id)`。
- 唯一约束 `uq_review_basis_revision`：`(purchase_line_id, revision)`。
- 查询索引 `ix_review_basis_order`：`(purchase_order_id)`。
- 数据库检查：`status IN ('active','review_required','superseded')`。

<a id="task_supplier_groups"></a>

### task_supplier_groups｜供应商默认企微群

一行一个供应商的默认群配置。version 是编辑冲突保护，不是群的业务版本。

结构依据：[表定义](../../backend/modules/task/entity/supplier_group.py)；业务说明：[task 模块](../../backend/modules/task/README.md)。

| 字段           | MySQL 类型        | 可空 | 默认                 | 中文含义                                           |
| -------------- | ----------------- | ---- | -------------------- | -------------------------------------------------- |
| `id`           | `BIGINT UNSIGNED` | 否   | 自增                 | 本地自增主键；与 NS 内部 ID、单号分开保存          |
| `supplier_id`  | `BIGINT UNSIGNED` | 否   | —                    | 供应商本地主键，指向 source_suppliers.id           |
| `group_name`   | `VARCHAR(200)`    | 否   | —                    | 供应商默认企业微信群名称                           |
| `chat_id`      | `VARCHAR(190)`    | 否   | —                    | 企业微信群 ID；不能把群名称当作群身份              |
| `owner_name`   | `VARCHAR(100)`    | 否   | —                    | 群主或负责人的显示姓名                             |
| `owner_userid` | `VARCHAR(190)`    | 否   | —                    | 群主或负责人的企业微信用户 ID                      |
| `enabled`      | `BOOL`            | 否   | 1                    | 该供应商群配置是否启用                             |
| `version`      | `INTEGER`         | 否   | 1                    | 版本号；群配置用于乐观锁，通知用于同任务内内容版本 |
| `updated_by`   | `VARCHAR(200)`    | 否   | —                    | 最后修改配置的认证操作者                           |
| `created_at`   | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录创建时间，UTC                              |
| `updated_at`   | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录最后更新时间，UTC；由 DAO 更新             |

**关联与约束**

- 主键：`id`。
- 唯一约束 `uq_task_supplier_group`：`(supplier_id)`。

<a id="task_supplier_settings"></a>

### task_supplier_settings｜供应商通知设置

供应商档案人工维护“是否开启供应商通知”（迁移 0026，2026-10-23）。没有记录视为开启；关闭后之后的财务审核不生成该供应商的开票任务，已有任务不变。

结构依据：[表定义](../../backend/modules/task/entity/supplier_setting.py)；业务说明：[task 模块](../../backend/modules/task/README.md)。

| 字段             | MySQL 类型        | 可空 | 默认                 | 中文含义                                                   |
| ---------------- | ----------------- | ---- | -------------------- | ---------------------------------------------------------- |
| `id`             | `BIGINT UNSIGNED` | 否   | 自增                 | 供应商设置主键                                             |
| `supplier_id`    | `BIGINT UNSIGNED` | 否   | —                    | 供应商本地主键，指向 source_suppliers.id                   |
| `notify_enabled` | `BOOL`            | 否   | 1                    | 是否开启供应商通知；关闭后审核通过不生成该供应商的开票任务 |
| `version`        | `INTEGER`         | 否   | 1                    | 设置乐观锁版本，防止并发编辑覆盖                           |
| `updated_by`     | `VARCHAR(200)`    | 否   | —                    | 最后修改设置的认证操作者                                   |
| `created_at`     | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录创建时间，UTC                                      |
| `updated_at`     | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录最后更新时间，UTC；由 DAO 更新                     |

**关联与约束**

- 主键：`id`。
- 唯一约束 `uq_task_supplier_setting`：`(supplier_id)`。

<a id="task_tasks"></a>

### task_tasks｜开票任务

一行一次审核分组产生的开票跟进任务。外贸按供应商 × 采购公司 × 币种分组，电商按子采购单生成；依据变化可整体替代任务并记录前驱。0080 起电商使用独立的海关审核、物流来源与环境引用，外贸审核及 NS 字段为空；旧电商引用由迁移保留转换。状态含义见后文。

结构依据：[表定义](../../backend/modules/task/entity/task.py)；业务说明：[task 模块](../../backend/modules/task/README.md)。

| 字段                     | MySQL 类型        | 可空 | 默认                 | 中文含义                                                       |
| ------------------------ | ----------------- | ---- | -------------------- | -------------------------------------------------------------- |
| `id`                     | `BIGINT UNSIGNED` | 否   | 自增                 | 本地自增主键；与 NS 内部 ID、单号分开保存                      |
| `review_id` | `BIGINT UNSIGNED` | 是 | — | 外贸财务审核记录 ID，逻辑指向 review_records.id；电商为空 |
| `business_line` | `VARCHAR(20)` | 否 | trade | 生成任务时冻结的业务归属：trade 外贸、ecommerce 电商 |
| `ns_account` | `VARCHAR(100)` | 是 | — | 外贸 NS 账套标识；电商为空，环境读取 source_scope |
| `customs_declaration_id` | `BIGINT UNSIGNED` | 是 | — | 外贸报关单本地主键，逻辑指向 source_customs_declarations.id；电商为空 |
| `customs_approval_id` | `BIGINT UNSIGNED` | 是 | — | 电商海关审核记录 ID，逻辑指向 review_customs_approvals.id；外贸为空 |
| `logistics_declaration_id` | `BIGINT UNSIGNED` | 是 | — | 电商物流来源主键，逻辑指向 source_logistics_declarations.id；外贸为空 |
| `source_scope` | `VARCHAR(100)` | 是 | — | 电商物流环境摘要；与物流来源主键共同定位当前来源，外贸为空 |
| `record_no`              | `VARCHAR(150)`    | 是   | —                    | NS 报关记录的 CD 编号，与真实海关报关单号不同                  |
| `supplier_id`            | `BIGINT UNSIGNED` | 是   | —                    | 供应商本地主键，指向 source_suppliers.id                       |
| `company_id`             | `BIGINT UNSIGNED` | 是   | —                    | 采购公司本地主键，指向 source_companies.id                     |
| `currency`               | `VARCHAR(20)`     | 是   | —                    | 业务币种代码，例如 CNY；不是汇率                               |
| `group_key`              | `CHAR(64)`        | 否   | —                    | 供应商 × 采购公司 × 币种的分组摘要；身份缺失时按子采购单隔离   |
| `status`                 | `VARCHAR(24)`     | 否   | documents_pending    | 本条记录的业务状态，含义见本表状态说明                         |
| `completed_at`           | `DATETIME(6)`     | 是   | —                    | 任务完成时间；后续撤销或失效可使任务回退，历史另见 task_events |
| `predecessor_task_ids`   | `JSON`            | 是   | —                    | 前驱任务 ID 数组；依据变化后用新任务承接历史，不覆盖旧任务     |
| `created_at`             | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录创建时间，UTC                                          |
| `updated_at`             | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录最后更新时间，UTC；由 DAO 更新                         |
| `review_revision`        | `INTEGER`         | 否   | 1                    | 生成任务时的报关审核版本号                                     |

**关联与约束**

- 主键：`id`。
- 唯一约束 `uq_task_review_group`：`(review_id, group_key)`，保护外贸审核分组。
- 唯一约束 `uq_task_customs_group`：`(customs_approval_id, group_key)`，保护电商审核分组。
- 查询索引 `ix_task_logistics`：`(source_scope, logistics_declaration_id)`。
- 查询索引 `ix_task_declaration`：`(customs_declaration_id)`。
- 查询索引 `ix_task_status_supplier`：`(status, supplier_id)`。
- 数据库检查：`status IN ('documents_pending','notify_pending','awaiting_invoice','partially_received','documents_incomplete','completed','superseded')`（迁移 0028 新增 documents_incomplete）。

<a id="task_lines"></a>

### task_lines｜任务应开与收票进度

一行一条任务中的子采购行。status：open 未收，partial 部分收票，received 已收齐或有效差异结束，superseded 已替代。received*\* 是有效收票缓存，pending*\* 是待复核占用；二者不能混用。

结构依据：[表定义](../../backend/modules/task/entity/task_line.py)；业务说明：[task 模块](../../backend/modules/task/README.md)。

| 字段                      | MySQL 类型        | 可空 | 默认                 | 中文含义                                                                   |
| ------------------------- | ----------------- | ---- | -------------------- | -------------------------------------------------------------------------- |
| `id`                      | `BIGINT UNSIGNED` | 否   | 自增                 | 本地自增主键；与 NS 内部 ID、单号分开保存                                  |
| `task_id`                 | `BIGINT UNSIGNED` | 否   | —                    | 开票任务 ID，指向 task_tasks.id                                            |
| `review_line_id` | `BIGINT UNSIGNED` | 是 | — | 外贸审核冻结行 ID，逻辑指向 review_lines.id；电商为空，应开来源为对应子采购行 |
| `purchase_order_id`       | `BIGINT UNSIGNED` | 否   | —                    | 子采购单本地主键，指向 source_purchase_orders.id                           |
| `purchase_line_id`        | `BIGINT UNSIGNED` | 否   | —                    | 子采购明细 ID，指向 source_purchase_order_lines.id；开票业务围绕此身份组织 |
| `expected_quantity`       | `DECIMAL(26, 8)`  | 是   | —                    | 审核冻结的应开采购数量                                                     |
| `unit`                    | `VARCHAR(50)`     | 是   | —                    | 该表所属业务口径的单位，与本行 quantity 配套                               |
| `expected_amount`         | `DECIMAL(24, 6)`  | 是   | —                    | 审核冻结的应开含税金额；来源缺失为 NULL，不能当作 0                        |
| `received_quantity`       | `DECIMAL(26, 8)`  | 否   | 0                    | 有效分配按采购口径汇总的已收数量缓存，可由台账重算                         |
| `received_amount`         | `DECIMAL(24, 6)`  | 否   | 0                    | 有效分配汇总的已收含税金额缓存，可由台账重算                               |
| `status`                  | `VARCHAR(24)`     | 否   | open                 | 本条记录的业务状态，含义见本表状态说明                                     |
| `over_invoiced`           | `BOOL`            | 否   | 0                    | 是否超过应开数量或金额；超开标记不等于任务完成                             |
| `closed_with_difference`  | `BOOL`            | 否   | 0                    | 当前是否依据人工差异结束决定结案；台账变化后会重算                         |
| `active_purchase_line_id` | `BIGINT UNSIGNED` | 是   | 自动生成             | 自动生成：未被 superseded 的任务行取子采购行 ID；已收齐行仍占唯一位置      |
| `purchase_basis_id`       | `BIGINT UNSIGNED` | 是   | —                    | 全局子采购行开票依据版本 ID，逻辑指向 review_purchase_bases.id             |
| `ledger_sha256`           | `CHAR(64)`        | 是   | —                    | 分配台账摘要，绑定当前差异结束决定并检测台账变化                           |
| `requires_review`         | `BOOL`            | 否   | 0                    | 是否存在待复核占用或依据问题；此时不能显示为完成                           |
| `closure_event_id`        | `BIGINT UNSIGNED` | 是   | —                    | 当前有效差异结束事件 ID，逻辑指向 task_events.id                           |
| `pending_quantity`        | `DECIMAL(26, 8)`  | 否   | 0                    | 已确认但不能计入有效收票的待复核采购数量；不是剩余应开数量                 |
| `pending_amount`          | `DECIMAL(24, 6)`  | 否   | 0                    | 已确认但不能计入有效收票的待复核含税金额；不是剩余应开金额                 |
| `created_at`              | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录创建时间，UTC                                                      |
| `updated_at`              | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录最后更新时间，UTC；由 DAO 更新                                     |

**关联与约束**

- 主键：`id`。
- 唯一约束 `uq_task_line_active`：`(active_purchase_line_id)`。
- 唯一约束 `uq_task_line_task`：`(task_id, purchase_line_id)`。
- 数据库外键：`task_id` → `task_tasks.id`。
- 查询索引 `ix_task_line_purchase`：`(purchase_line_id)`。
- 数据库检查：`status IN ('open','partial','received','superseded')`。

<a id="task_documents"></a>

### task_documents｜合同归档记录

一行一个任务下某张子采购单的合同。status：pending 待归档，archived 已归档，failed 失败；只存文件元数据和共享盘路径。

结构依据：[表定义](../../backend/modules/task/entity/document.py)；业务说明：[task 模块](../../backend/modules/task/README.md)。

| 字段                | MySQL 类型        | 可空 | 默认                 | 中文含义                                         |
| ------------------- | ----------------- | ---- | -------------------- | ------------------------------------------------ |
| `id`                | `BIGINT UNSIGNED` | 否   | 自增                 | 本地自增主键；与 NS 内部 ID、单号分开保存        |
| `task_id`           | `BIGINT UNSIGNED` | 否   | —                    | 开票任务 ID，指向 task_tasks.id                  |
| `purchase_order_id` | `BIGINT UNSIGNED` | 否   | —                    | 子采购单本地主键，指向 source_purchase_orders.id |
| `order_no`          | `VARCHAR(150)`    | 否   | —                    | 采购单号，业务展示与检索用                       |
| `ns_environment`    | `VARCHAR(100)`    | 否   | —                    | 合同下载使用的 NS 环境标识                       |
| `ns_file_id`        | `VARCHAR(40)`     | 是   | —                    | NS 合同文件 ID                                   |
| `filename`          | `VARCHAR(255)`    | 是   | —                    | 合同文件名                                       |
| `sha256`            | `CHAR(64)`        | 是   | —                    | 合同文件内容摘要，用于校验与防止静默覆盖         |
| `archive_path`      | `VARCHAR(2048)`   | 是   | —                    | 合同共享盘路径；PDF 文件正文不存数据库           |
| `status`            | `VARCHAR(24)`     | 否   | pending              | 本条记录的业务状态，含义见本表状态说明           |
| `error_message`     | `VARCHAR(500)`    | 是   | —                    | 归档失败原因                                     |
| `archived_at`       | `DATETIME(6)`     | 是   | —                    | 合同成功归档时间，UTC                            |
| `created_at`        | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录创建时间，UTC                            |
| `updated_at`        | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录最后更新时间，UTC；由 DAO 更新           |

**关联与约束**

- 主键：`id`。
- 唯一约束 `uq_task_document`：`(task_id, purchase_order_id)`。
- 数据库外键：`task_id` → `task_tasks.id`。
- 数据库检查：`status IN ('pending','archived','failed')`。

<a id="task_notifications"></a>

### task_notifications｜开票通知版本

一行一个任务的一版通知。status：draft 草稿，sent 已登记发送，failed 失败。当前是人工发送登记；存在 wecom 字段不表示自动发送已接入。

结构依据：[表定义](../../backend/modules/task/entity/notification.py)；业务说明：[task 模块](../../backend/modules/task/README.md)。

| 字段                 | MySQL 类型        | 可空 | 默认                 | 中文含义                                              |
| -------------------- | ----------------- | ---- | -------------------- | ----------------------------------------------------- |
| `id`                 | `BIGINT UNSIGNED` | 否   | 自增                 | 本地自增主键；与 NS 内部 ID、单号分开保存             |
| `task_id`            | `BIGINT UNSIGNED` | 否   | —                    | 开票任务 ID，指向 task_tasks.id                       |
| `version`            | `INTEGER`         | 否   | —                    | 版本号；群配置用于乐观锁，通知用于同任务内内容版本    |
| `channel`            | `VARCHAR(24)`     | 否   | manual               | 通知渠道：manual 人工登记；wecom 企业微信自动发送预留 |
| `chat_id`            | `VARCHAR(190)`    | 是   | —                    | 企业微信群 ID；不能把群名称当作群身份                 |
| `recipient_name`     | `VARCHAR(200)`    | 是   | —                    | 通知接收对象或群的显示名称快照                        |
| `content`            | `TEXT`            | 否   | —                    | 本版本开票通知正文                                    |
| `status`             | `VARCHAR(24)`     | 否   | draft                | 本条记录的业务状态，含义见本表状态说明                |
| `sent_by`            | `VARCHAR(200)`    | 是   | —                    | 登记发送的认证操作者；与实际发送员工 sender_name 分开 |
| `sent_at`            | `DATETIME(6)`     | 是   | —                    | 登记的实际发送时间，统一保存 UTC                      |
| `channel_message_id` | `VARCHAR(190)`    | 是   | —                    | 渠道消息回执 ID；0022 起用于企微目标群成功回执             |
| `created_by`         | `VARCHAR(200)`    | 否   | —                    | 创建通知版本的认证操作者                              |
| `created_at`         | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录创建时间，UTC                                 |
| `updated_at`         | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录最后更新时间，UTC；由 DAO 更新                |
| `sender_name`        | `VARCHAR(100)`    | 是   | —                    | 负责实际发送的员工姓名                                |
| `note`               | `VARCHAR(500)`    | 是   | —                    | 人工备注或登记说明，具体长度见类型                    |

**关联与约束**

- 主键：`id`。
- 唯一约束 `uq_task_notification_version`：`(task_id, version)`。
- 数据库外键：`task_id` → `task_tasks.id`。
- 数据库检查：`channel IN ('manual','wecom')`。
- 数据库检查：`status IN ('draft','sent','failed')`。

<a id="task_events"></a>

### task_events｜任务事件历史

一行一次任务事件，只追加。既记录状态变化，也记录追加报关证据、差异结束决定；并非每行都发生状态跳转。

结构依据：[表定义](../../backend/modules/task/entity/event.py)；业务说明：[task 模块](../../backend/modules/task/README.md)。

| 字段           | MySQL 类型        | 可空 | 默认                 | 中文含义                                                                                     |
| -------------- | ----------------- | ---- | -------------------- | -------------------------------------------------------------------------------------------- |
| `id`           | `BIGINT UNSIGNED` | 否   | 自增                 | 本地自增主键；与 NS 内部 ID、单号分开保存                                                    |
| `task_id`      | `BIGINT UNSIGNED` | 否   | —                    | 开票任务 ID，指向 task_tasks.id                                                              |
| `from_status`  | `VARCHAR(24)`     | 是   | —                    | 事件发生前任务状态；首次创建可为空                                                           |
| `to_status`    | `VARCHAR(24)`     | 否   | —                    | 事件发生后任务状态；证据类事件可与原状态相同                                                 |
| `reason`       | `VARCHAR(300)`    | 是   | —                    | 状态变化或人工决定的中文原因                                                                 |
| `actor`        | `VARCHAR(200)`    | 否   | —                    | 事件操作者或 system                                                                          |
| `occurred_at`  | `DATETIME(6)`     | 否   | —                    | 事件发生时间，UTC                                                                            |
| `event_type`   | `VARCHAR(40)`     | 否   | status_changed       | 事件类型：如 status_changed 状态变化、evidence_linked 补关联证据、difference_closed 差异结束 |
| `task_line_id` | `BIGINT UNSIGNED` | 是   | —                    | 事件涉及的任务行 ID，逻辑指向 task_lines.id                                                  |
| `details`      | `JSON`            | 是   | —                    | 结构化事件详情；差异结束保存依据 ID、台账摘要、数量差和金额差                                |
| `request_id`   | `CHAR(36)`        | 是   | —                    | 幂等请求编号，防止同一操作重试时重复生成记录                                                 |
| `created_at`   | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录创建时间，UTC                                                                        |
| `updated_at`   | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录最后更新时间，UTC；由 DAO 更新                                                       |

**关联与约束**

- 主键：`id`。
- 数据库外键：`task_id` → `task_tasks.id`。
- 查询索引 `ix_task_event_task`：`(task_id, occurred_at)`。
- 唯一索引 `uq_task_event_request`：`(request_id)`。

<a id="invoice_raw_records"></a>

### invoice_raw_records｜发票原始来源

一行一版来源内容。source 设计支持 lemon_excel / lemon_open2；当前主链路只接入 Excel，open2 待接入。

结构依据：[表定义](../../backend/modules/invoice/entity/raw_record.py)；业务说明：[invoice 模块](../../backend/modules/invoice/README.md)。

| 字段             | MySQL 类型        | 可空 | 默认                 | 中文含义                                                                   |
| ---------------- | ----------------- | ---- | -------------------- | -------------------------------------------------------------------------- |
| `id`             | `BIGINT UNSIGNED` | 否   | 自增                 | 本地自增主键；与 NS 内部 ID、单号分开保存                                  |
| `source`         | `VARCHAR(24)`     | 否   | —                    | 数据来源；具体取值见本表说明                                               |
| `lemon_account`  | `VARCHAR(100)`    | 否   | —                    | 柠檬云来源账套命名空间；当前 Excel 固定为 lemon，不能直接视为任意 API 账套 |
| `external_id`    | `VARCHAR(190)`    | 否   | —                    | 外部来源记录 ID；原始 Excel 记录使用发票去重键，票头 API ID 可为空         |
| `payload`        | `JSON`            | 否   | —                    | 发票来源身份、金额和税率等业务原值 JSON，供核对                                |
| `payload_sha256` | `CHAR(64)`        | 否   | —                    | 原始内容 SHA-256；相同来源身份及摘要不重复存储                             |
| `fetched_at`     | `DATETIME(6)`     | 否   | —                    | 取得该原始数据的时间，UTC                                                  |
| `created_at`     | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录创建时间，UTC                                                      |
| `updated_at`     | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录最后更新时间，UTC；由 DAO 更新                                     |

**关联与约束**

- 主键：`id`。
- 唯一约束 `uq_invoice_raw_content`：`(source, lemon_account, external_id, payload_sha256)`。

<a id="invoice_headers"></a>

### invoice_headers｜发票当前票头

一行一张逻辑发票的当前查询数据。status：normal 正常，red_offset 红冲，void 作废，unknown 未知。本期 Excel 币种明确适配为 CNY；不可据此推断所有来源永远为人民币。

结构依据：[表定义](../../backend/modules/invoice/entity/header.py)；业务说明：[invoice 模块](../../backend/modules/invoice/README.md)。

| 字段                     | MySQL 类型        | 可空 | 默认                 | 中文含义                                                                                  |
| ------------------------ | ----------------- | ---- | -------------------- | ----------------------------------------------------------------------------------------- |
| `id`                     | `BIGINT UNSIGNED` | 否   | 自增                 | 本地自增主键；与 NS 内部 ID、单号分开保存                                                 |
| `source`                 | `VARCHAR(24)`     | 否   | —                    | 数据来源；具体取值见本表说明                                                              |
| `lemon_account`          | `VARCHAR(100)`    | 否   | —                    | 柠檬云来源账套命名空间；当前 Excel 固定为 lemon，不能直接视为任意 API 账套                |
| `external_id`            | `VARCHAR(190)`    | 是   | —                    | 柠檬云 API 发票记录 ID；当前 Excel 导入票头可为空                                         |
| `invoice_code`           | `VARCHAR(50)`     | 是   | —                    | 发票代码；当前数电发票没有该代码，可为空                                                  |
| `invoice_no`             | `VARCHAR(100)`    | 否   | —                    | 发票号码，按字符串保存，避免数字精度损失                                                  |
| `invoice_key`            | `VARCHAR(160)`    | 否   | —                    | 发票代码与号码构成的稳定去重键；在 lemon_account 范围内唯一                               |
| `invoice_date`           | `DATE`            | 是   | —                    | 开票日期                                                                                  |
| `invoice_type`           | `VARCHAR(100)`    | 是   | —                    | 票种名称                                                                                  |
| `business_type`          | `VARCHAR(100)`    | 是   | —                    | 业务类型，例如采购固定资产；当前 Excel 导入仅接受该类型                                   |
| `status`                 | `VARCHAR(24)`     | 否   | normal               | 本条记录的业务状态，含义见本表状态说明                                                    |
| `seller_name`            | `VARCHAR(255)`    | 是   | —                    | 票面销售方名称，对照 NS 供应商                                                            |
| `seller_name_normalized` | `VARCHAR(255)`    | 是   | —                    | 规范化销售方名称，用于供应商比对                                                          |
| `seller_tax_no`          | `VARCHAR(100)`    | 是   | —                    | 销售方纳税人识别号；NS 供应商当前无对应税号列，保留备用                                   |
| `buyer_name`             | `VARCHAR(255)`    | 是   | —                    | 票面购买方名称，对照采购公司；当前 Excel 未提供时为空                                     |
| `buyer_name_normalized`  | `VARCHAR(255)`    | 是   | —                    | 规范化购买方名称                                                                          |
| `buyer_tax_no`           | `VARCHAR(100)`    | 是   | —                    | 购买方纳税人识别号                                                                        |
| `currency`               | `VARCHAR(20)`     | 否   | CNY                  | 业务币种代码，例如 CNY；不是汇率                                                          |
| `amount_excluding_tax`   | `DECIMAL(18, 2)`  | 是   | —                    | 不含税金额；票头为整票，商品行为该行                                                      |
| `tax_amount`             | `DECIMAL(18, 2)`  | 是   | —                    | 税额；票头为整票，商品行为该行                                                            |
| `amount_including_tax`   | `DECIMAL(18, 2)`  | 是   | —                    | 价税合计；票头为整票，商品行为该行                                                        |
| `remark`                 | `TEXT`            | 是   | —                    | 票面备注；用于提取、比对子采购单号                                                        |
| `raw_record_id`          | `BIGINT UNSIGNED` | 是   | —                    | 对应原始数据版本 ID；source 表指向 source_raw_records，invoice 表指向 invoice_raw_records |
| `imported_at`            | `DATETIME(6)`     | 否   | —                    | 最近一次导入该发票的时间，UTC                                                             |
| `current_version_id`     | `BIGINT UNSIGNED` | 是   | —                    | 当前发票不可变版本 ID，逻辑指向 invoice_versions.id；票头和商品行是当前查询投影           |
| `detail_status`          | `VARCHAR(24)`     | 否   | complete             | 明细完整性：pending 待补齐；complete 完整；failed 失败或身份待核实                        |
| `created_at`             | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录创建时间，UTC                                                                     |
| `updated_at`             | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录最后更新时间，UTC；由 DAO 更新                                                    |

**关联与约束**

- 主键：`id`。
- 唯一约束 `uq_invoice_key`：`(lemon_account, invoice_key)`。
- 数据库外键：`raw_record_id` → `invoice_raw_records.id`。
- 查询索引 `ix_invoice_date`：`(invoice_date)`。
- 查询索引 `ix_invoice_seller`：`(seller_name_normalized)`。
- 数据库检查：`status IN ('normal','red_offset','void','unknown')`。

<a id="invoice_items"></a>

### invoice_items｜发票逻辑商品行

一行一条发票逻辑明细的当前数据。行停用保留 ID 与历史分配；历史内容查 invoice_versions.items_snapshot。

结构依据：[表定义](../../backend/modules/invoice/entity/item.py)；业务说明：[invoice 模块](../../backend/modules/invoice/README.md)。

| 字段                   | MySQL 类型        | 可空 | 默认                 | 中文含义                                                 |
| ---------------------- | ----------------- | ---- | -------------------- | -------------------------------------------------------- |
| `id`                   | `BIGINT UNSIGNED` | 否   | 自增                 | 本地自增主键；与 NS 内部 ID、单号分开保存                |
| `invoice_id`           | `BIGINT UNSIGNED` | 否   | —                    | 本地发票 ID，指向 invoice_headers.id                     |
| `source_line_key`      | `VARCHAR(190)`    | 否   | —                    | 同一单据内的稳定来源行身份；与显示行号分开               |
| `line_no`              | `VARCHAR(40)`     | 是   | —                    | 来源显示行号，不单独作为稳定业务身份                     |
| `item_name`            | `VARCHAR(500)`    | 是   | —                    | 商品名称原文                                             |
| `item_name_normalized` | `VARCHAR(500)`    | 是   | —                    | 规范化品名，用于比对                                     |
| `specification`        | `VARCHAR(500)`    | 是   | —                    | 商品规格型号                                             |
| `quantity`             | `DECIMAL(26, 8)`  | 是   | —                    | 该表所属业务口径的数量，与本行 unit 配套                 |
| `unit`                 | `VARCHAR(50)`     | 是   | —                    | 该表所属业务口径的单位，与本行 quantity 配套             |
| `unit_price`           | `DECIMAL(24, 8)`  | 是   | —                    | 来源单价；税口径以对应来源映射为准，不能据此覆盖来源金额 |
| `amount_excluding_tax` | `DECIMAL(18, 2)`  | 是   | —                    | 不含税金额；票头为整票，商品行为该行                     |
| `tax_rate`             | `DECIMAL(8, 6)`   | 是   | —                    | 税率小数，例如 0.13 表示 13%；不是单位换算比例           |
| `tax_amount`           | `DECIMAL(18, 2)`  | 是   | —                    | 税额；票头为整票，商品行为该行                           |
| `amount_including_tax` | `DECIMAL(18, 2)`  | 是   | —                    | 价税合计；票头为整票，商品行为该行                       |
| `is_active`            | `BOOL`            | 否   | 1                    | 当前是否有效；停用保留历史记录，不物理删除               |
| `created_at`           | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录创建时间，UTC                                    |
| `updated_at`           | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录最后更新时间，UTC；由 DAO 更新                   |

**关联与约束**

- 主键：`id`。
- 唯一约束 `uq_invoice_item`：`(invoice_id, source_line_key)`。
- 数据库外键：`invoice_id` → `invoice_headers.id`。

<a id="invoice_versions"></a>

### invoice_versions｜发票不可变业务版本

一行一张发票的一版完整业务快照。content_sha256 为规范化业务摘要，与原始来源摘要不同。当前 currency_source 为 source_rule，规则为 lemon_cny_v1；历史无法确定来源时可为 unresolved。

结构依据：[表定义](../../backend/modules/invoice/entity/version.py)；业务说明：[invoice 模块](../../backend/modules/invoice/README.md)。

| 字段                  | MySQL 类型        | 可空 | 默认                 | 中文含义                                                     |
| --------------------- | ----------------- | ---- | -------------------- | ------------------------------------------------------------ |
| `id`                  | `BIGINT UNSIGNED` | 否   | 自增                 | 本地自增主键；与 NS 内部 ID、单号分开保存                    |
| `invoice_id`          | `BIGINT UNSIGNED` | 否   | —                    | 本地发票 ID，指向 invoice_headers.id                         |
| `revision`            | `INTEGER`         | 否   | —                    | 同一业务对象的递增版本号；具体对象见唯一约束                 |
| `content_sha256`      | `CHAR(64)`        | 否   | —                    | 业务内容 SHA-256，用于版本核对；具体范围见本表说明           |
| `raw_record_id`       | `BIGINT UNSIGNED` | 是   | —                    | 生成此版本的发票原始记录 ID，逻辑指向 invoice_raw_records.id |
| `source`              | `VARCHAR(40)`     | 否   | —                    | 数据来源；具体取值见本表说明                                 |
| `external_id`         | `VARCHAR(255)`    | 是   | —                    | 生成该版本的外部身份；当前 Excel 使用发票去重键              |
| `currency_source`     | `VARCHAR(24)`     | 否   | —                    | 币种来源，具体可用值见本表说明                               |
| `source_rule_version` | `VARCHAR(40)`     | 是   | —                    | 来源适配规则版本；当前人民币 Excel 规则为 lemon_cny_v1       |
| `header_snapshot`     | `JSON`            | 否   | —                    | 该版本票头 JSON 快照，含票面状态、币种和完整性等             |
| `items_snapshot`      | `JSON`            | 否   | —                    | 该版本全部商品行 JSON 快照，保存逻辑行 ID；精确小数用字符串  |
| `created_at`          | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录创建时间，UTC                                        |
| `updated_at`          | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录最后更新时间，UTC；由 DAO 更新                       |

**关联与约束**

- 主键：`id`。
- 唯一约束 `uq_invoice_version_revision`：`(invoice_id, revision)`。
- 数据库外键：`invoice_id` → `invoice_headers.id`。
- 查询索引 `ix_invoice_version_content`：`(invoice_id, content_sha256)`。

<a id="matching_allocations"></a>

### matching_allocations｜发票与采购行分配台账

一行一条发票行分给一条子采购行的数量、含税金额与审核证据。status：proposed 建议、confirmed 已通过、rejected 已驳回、cancelled 已取消；是否有效还须看 verification_status、当前依据与版本。

结构依据：[表定义](../../backend/modules/matching/entity/allocation.py)；业务说明：[matching 模块](../../backend/modules/matching/README.md)。

| 字段                     | MySQL 类型        | 可空 | 默认                 | 中文含义                                                                                      |
| ------------------------ | ----------------- | ---- | -------------------- | --------------------------------------------------------------------------------------------- |
| `id`                     | `BIGINT UNSIGNED` | 否   | 自增                 | 本地自增主键；与 NS 内部 ID、单号分开保存                                                     |
| `invoice_id`             | `BIGINT UNSIGNED` | 否   | —                    | 本地发票 ID，指向 invoice_headers.id                                                          |
| `invoice_item_id`        | `BIGINT UNSIGNED` | 否   | —                    | 发票逻辑商品行 ID，指向 invoice_items.id；版本变化不应借此重复占用额度                        |
| `purchase_line_id`       | `BIGINT UNSIGNED` | 否   | —                    | 子采购明细 ID，指向 source_purchase_order_lines.id；开票业务围绕此身份组织                    |
| `quantity`               | `DECIMAL(26, 8)`  | 否   | —                    | 发票口径的分配数量，用于占用发票行额度；与 purchase_quantity 分开                             |
| `amount`                 | `DECIMAL(24, 6)`  | 否   | —                    | 本次分配的含税金额；发票额度与采购收票均按此计量，不做跨币种换算                              |
| `status`                 | `VARCHAR(24)`     | 否   | proposed             | 本条记录的业务状态，含义见本表状态说明                                                        |
| `confidence`             | `DECIMAL(5, 2)`   | 是   | —                    | 建议置信度 0–100；高为 80 及以上，中为 50–79，低于 50 为低；人工新建可为空                    |
| `checks`                 | `JSON`            | 是   | —                    | 逐项比对结果 JSON，含发票值、采购值、结果、差额及相关校验上下文                               |
| `exceeds_expected`       | `BOOL`            | 否   | 0                    | 本次分配是否造成采购超开；不允许借此超过发票行本身的额度                                      |
| `closes_purchase_line`   | `BOOL`            | 否   | 0                    | 保留的旧差异结束标志；当前结束依据为 task_events + closure_event_id，不能凭此永久关闭后继任务 |
| `proposed_by`            | `VARCHAR(200)`    | 否   | —                    | 建议创建人：system 或认证操作者                                                               |
| `proposed_at`            | `DATETIME(6)`     | 否   | —                    | 建议创建时间，UTC                                                                             |
| `reviewed_by`            | `VARCHAR(200)`    | 是   | —                    | 通过或驳回该分配的操作者；后续复核另追加历史                                                  |
| `reviewed_at`            | `DATETIME(6)`     | 是   | —                    | 通过或驳回时间，UTC                                                                           |
| `review_note`            | `VARCHAR(300)`    | 是   | —                    | 审核说明；不一致、超开等情形需要记录原因                                                      |
| `cancelled_by`           | `VARCHAR(200)`    | 是   | —                    | 取消分配的认证操作者                                                                          |
| `cancelled_at`           | `DATETIME(6)`     | 是   | —                    | 取消分配时间，UTC                                                                             |
| `cancel_reason`          | `VARCHAR(300)`    | 是   | —                    | 取消原因                                                                                      |
| `request_id`             | `CHAR(36)`        | 否   | —                    | 幂等请求编号，防止同一操作重试时重复生成记录                                                  |
| `active_invoice_item_id` | `BIGINT UNSIGNED` | 是   | 自动生成             | 自动生成：proposed 或 confirmed 取发票行 ID；配合 purchase_line_id 保证一对行最多一条有效记录 |
| `invoice_version_id`     | `BIGINT UNSIGNED` | 是   | —                    | 分配原绑定的不可变发票版本，逻辑指向 invoice_versions.id                                      |
| `purchase_basis_id`      | `BIGINT UNSIGNED` | 是   | —                    | 全局子采购行开票依据版本 ID，逻辑指向 review_purchase_bases.id                                |
| `purchase_quantity`      | `DECIMAL(26, 8)`  | 是   | —                    | 折算后的采购口径数量，任务按此累计收票                                                        |
| `invoice_unit`           | `VARCHAR(50)`     | 是   | —                    | 分配时发票数量的单位快照                                                                      |
| `purchase_unit`          | `VARCHAR(50)`     | 是   | —                    | 分配时采购数量的单位快照                                                                      |
| `conversion_numerator`   | `DECIMAL(28, 12)` | 是   | —                    | 换算分子；采购数量 = 发票数量 × 分子 ÷ 分母                                                   |
| `conversion_denominator` | `DECIMAL(28, 12)` | 是   | —                    | 换算分母，业务校验要求大于 0                                                                  |
| `conversion_evidence`    | `JSON`            | 是   | —                    | 换算证据 JSON：reference 引用、invoiceVersionId、purchaseBasisId；不同单位必须有据换算        |
| `verification_status`    | `VARCHAR(24)`     | 否   | needs_review         | 复核有效性：valid 有效；needs_review 待复核；invalid 已失效；与分配 status 独立               |
| `verification_issues`    | `JSON`            | 是   | —                    | 待解决问题列表，如依据变化、发票换版或作废原因                                                |
| `verification_history`   | `JSON`            | 是   | —                    | 追加的失效、复核、依据承接历史；有效版本可由最新历史确定，原绑定版本保留                      |
| `rule_version`           | `VARCHAR(40)`     | 否   | ledger_v2            | 分配规则版本，当前为 ledger_v2                                                                |
| `created_at`             | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录创建时间，UTC                                                                         |
| `updated_at`             | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录最后更新时间，UTC；由 DAO 更新                                                        |

**关联与约束**

- 主键：`id`。
- 唯一约束 `uq_matching_active_pair`：`(active_invoice_item_id, purchase_line_id)`。
- 唯一约束 `uq_matching_request`：`(request_id)`。
- 查询索引 `ix_matching_invoice_item`：`(invoice_item_id, status)`。
- 查询索引 `ix_matching_purchase`：`(purchase_line_id, status)`。
- 查询索引 `ix_matching_queue`：`(status, confidence)`。
- 数据库检查：`status IN ('proposed','confirmed','rejected','cancelled')`。

<a id="sync_runs"></a>

### sync_runs｜同步运行记录

一行一次后台同步批次，目前只有柠檬云后台拉票写入（source=lemon_invoice）。`0023` 增加批次身份、计划和阶段字段；`0025` 删除与其重复的 status、account、window_start、window_end，`phase` 成为唯一批次状态，日期范围只存 `configuration`。每个日期分片是一条带 `run_id` 的 [sync_lemon_runs](#sync_lemon_runs) 记录，批次统计由分片结果汇总写入。

结构依据：[基线](../../backend/migrations/versions/0001_baseline.py)、[0023](../../backend/migrations/versions/0023_sync_background.py)、[0025](../../backend/migrations/versions/0025_sync_merge_lemon_jobs.py)、[实体](../../backend/modules/sync/entity/sync_run.py)；业务说明：[后台同步](../lemon-background-sync.md)。

| 字段            | MySQL 类型        | 可空 | 默认                 | 中文含义                                     |
| --------------- | ----------------- | ---- | -------------------- | -------------------------------------------- |
| `id`            | `BIGINT UNSIGNED` | 否   | 自增                 | 本地自增主键                                 |
| `source`        | `VARCHAR(32)`     | 否   | —                    | 同步来源；当前为 lemon_invoice               |
| `trigger_type`  | `VARCHAR(16)`     | 否   | —                    | 触发方式：schedule 定时；manual 手动或重试   |
| `fetched_count` | `INTEGER`         | 否   | 0                    | 已完成分片取得的来源记录数合计               |
| `created_count` | `INTEGER`         | 否   | 0                    | 已完成分片新增记录数合计                     |
| `updated_count` | `INTEGER`         | 否   | 0                    | 已完成分片更新记录数合计                     |
| `failed_count`  | `INTEGER`         | 否   | 0                    | 明确失败的分片数                             |
| `message`       | `TEXT`            | 是   | —                    | 批次结果或失败原因，不记录凭据               |
| `started_by`    | `VARCHAR(200)`    | 否   | —                    | 发起操作者                                   |
| `started_at`    | `DATETIME(6)`     | 否   | —                    | 批次提交时间，UTC                            |
| `finished_at`   | `DATETIME(6)`     | 是   | —                    | 批次结束时间，UTC；执行中或待核实时为空      |
| `scope_key`     | `VARCHAR(64)`     | 是   | —                    | 应用、环境与管理员身份摘要，区分大小写       |
| `request_id`    | `VARCHAR(36)`     | 是   | —                    | 幂等提交编号，区分大小写                     |
| `plan_id`       | `BIGINT UNSIGNED` | 是   | —                    | 来源计划，手动提交为空                       |
| `ns_plan_id`    | `BIGINT UNSIGNED` | 是   | —                    | NS 来源计划（`0040`），柠檬云及手动批次为空 |
| `phase`         | `VARCHAR(20)`     | 否   | —                    | 唯一批次状态，取值见下                       |
| `configuration` | `JSON`            | 是   | —                    | 不可变执行条件（账套范围、日期、业务类型）及授权绑定摘要 |
| `created_at`    | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录创建时间，UTC                        |
| `updated_at`    | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录最后更新时间，UTC；由 DAO 更新       |

**关联与约束**

- 主键：`id`；`plan_id` 外键指向 [sync_lemon_plans](#sync_lemon_plans)；`ns_plan_id` 外键指向 [sync_ns_plans](#sync_ns_plans)（`0040`，NS 批次 `source` 为 `ns_customs`/`ns_purchase`，`plan_id` 保持为空）。
- 唯一键 `uq_sync_run_request`：`(scope_key, request_id)`；查询索引 `ix_sync_run_scope_phase`：`(scope_key, phase)`。
- 数据库检查：`phase IN ('queued','discovering','running','completed','partial','failed','unknown')`，依次为排队、查询授权账套、执行中、完成、部分成功、失败、存在待核实分片。
- 数据库检查：`trigger_type IN ('schedule','manual')`。

<a id="sync_cursors"></a>

### sync_cursors｜增量同步水位

一行一类来源、一个账套的增量位置。以 source + account 为联合主键，没有 id 列。表已在基线迁移定义，当前增量游标尚未接入。

结构依据：[表定义](../../backend/migrations/versions/0001_baseline.py)；业务说明：[sync 模块](../../backend/modules/sync/README.md)。

| 字段               | MySQL 类型        | 可空 | 默认                 | 中文含义                                       |
| ------------------ | ----------------- | ---- | -------------------- | ---------------------------------------------- |
| `source`           | `VARCHAR(32)`     | 否   | —                    | 来源类别，设计与 sync_runs.source 一致         |
| `account`          | `VARCHAR(100)`    | 否   | —                    | 同步来源账套；随 source 表示 NS 或柠檬云账套   |
| `last_modified_at` | `DATETIME(6)`     | 是   | —                    | 已完整处理的来源修改时间水位；用于下次增量同步 |
| `last_run_id`      | `BIGINT UNSIGNED` | 是   | —                    | 最近关联同步运行 ID，指向 sync_runs.id         |
| `created_at`       | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录创建时间，UTC                          |
| `updated_at`       | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录最后更新时间，UTC；由 DAO 更新         |

**关联与约束**

- 主键：`source, account`。
- 数据库外键：`last_run_id` → `sync_runs.id`。

## 4. 最容易混淆的概念

### 4.1 四种数量分别是什么

| 字段位置                                                        | 业务意思               | 影响                   |
| --------------------------------------------------------------- | ---------------------- | ---------------------- |
| `source_purchase_order_lines.quantity / unit`                   | 采购数量、采购单位     | 财务冻结后的应开口径   |
| `source_purchase_order_lines.declared_quantity / declared_unit` | 报关数量、报关单位     | 用于报关核对           |
| `matching_allocations.quantity / invoice_unit`                  | 此次分配消耗的发票数量 | 控制发票不能重复使用   |
| `matching_allocations.purchase_quantity / purchase_unit`        | 按证据折算的采购数量   | 累加到任务有效收票数量 |

例如采购是 10 箱，发票是 100 个，合同证明每箱 10 个，则分配保存 `quantity=100`、`purchase_quantity=10`、`conversion_numerator=1`、`conversion_denominator=10`。这是单位换算，不是汇率换算。

### 4.2 已通过不一定仍是有效收票

| 分配状态                                      | 占用发票额度             | 计入有效收票   |
| --------------------------------------------- | ------------------------ | -------------- |
| `proposed` 建议、`rejected` 驳回              | 否                       | 否             |
| `confirmed + valid`，且当前依据有效、版本兼容 | 是                       | 是             |
| `confirmed + needs_review`                    | 是                       | 否，单列待复核 |
| `confirmed + invalid`                         | 保留至有审计的取消或处理 | 否             |
| `cancelled`                                   | 否                       | 否             |

不能只筛 `status='confirmed'` 就算有效已收，也不能把待复核占用清零后重新用一次发票。依据承接和复核时，原 `purchase_basis_id`、`invoice_version_id` 保留历史含义，当前有效引用还需要结合 `verification_history`，以 matching 服务规则为准。

### 4.3 “当前数据”“原始内容”“业务版本”为什么都要存

| 存储                                            | 回答的问题                                 |
| ----------------------------------------------- | ------------------------------------------ |
| `source_*` 单头、明细与 `invoice_headers/items` | 现在页面应展示什么？                       |
| `source_raw_records`、`invoice_raw_records`     | 外部系统或文件当时提供了什么原始内容？     |
| `review_records/lines`                          | 财务那一次审核了什么？                     |
| `review_purchase_bases`                         | 这条子采购行当前及历史的应开依据是什么？   |
| `invoice_versions`                              | 人工分配时使用的是哪一版发票内容？         |
| `matching_allocations`、`task_events`           | 谁做了分配、复核、取消、差异结束，为什么？ |

来源变化不能直接改掉历史冻结值。`task_lines.received_*` 是由分配计算的缓存，原始收票事实在 `matching_allocations` 中。

### 4.4 任务状态与资料状态各有含义

| `task_tasks.status`  | 中文含义                   |
| -------------------- | -------------------------- |
| `documents_pending`  | 待保存合同                 |
| `notify_pending`     | 待通知供应商               |
| `awaiting_invoice`   | 等待开票                   |
| `partially_received` | 部分收票                   |
| `documents_incomplete` | 发票已收齐，资料待补齐（2026-10-23 新增） |
| `completed`          | 发票收齐且资料全部到齐（2026-10-23 前完成的任务按原口径保留） |
| `superseded`         | 已被后继任务替代，保留历史 |

收票可能早于合同归档或通知。2026-10-23 起任务完结还要求子采购合同、报关单、销售合同、发票、回签合同全部到齐，否则停在 `documents_incomplete`。发票取消、作废、待复核等可以使任务回退。数量相等且金额差在每行 0.01 元容差内才按收齐处理；超开另作标记，不能代替完成条件。显式差异结束绑定当前依据和台账摘要，后续变化后要重新判断。

## 5. 技术版本表与历史表

`schema_version` 是 Alembic 迁移管理表，不计入 26 张业务表，也没有业务公共时间列。

| 字段          | MySQL 类型                 | 含义                                                                                  |
| ------------- | -------------------------- | ------------------------------------------------------------------------------------- |
| `version_num` | `VARCHAR(128)`，主键、非空 | 当前已执行的迁移版本标识；当前代码链头为 `0015_sync_comments`。目标库实际值本次未查询 |

定义及扩宽兼容逻辑见 [version_table.py](../../backend/migrations/version_table.py)。identity 当前使用内存会话，没有对应持久表。

旧 `purchase_orders`、`purchase_order_lines`、`invoices`、`invoice_lines` 等无模块前缀表，及旧审核、任务、匹配表，属于历史实现。它们可能仍在数据库中，但当前主线已不使用；不计入上述 26 张表。`ns_previews`、`ns_target_locks`、`ns_audit` 为保留的历史回写表。完整清单及人工处理要求见[数据库设计第 9.1 节](../architecture/database.md#91-4e-退役表核对清单)。本次没有删除表或数据。

## 6. 当前实现与设计文档的边界

| 核对项                 | 当前结论                                                                                                                       |
| ---------------------- | ------------------------------------------------------------------------------------------------------------------------------ |
| 基线 24 表与当前 26 表 | `0006` 新增 `review_purchase_bases`，`0008` 新增 `invoice_versions`；`0005`—`0009` 追加版本、证据、复核与任务字段              |
| 设计第 4 节 DDL        | 主要保留初版结构，不能只看该节列数判断当前字段；新增设计见第 10 节，实际字段见实体与迁移                                       |
| 设计中 JSON 子字段     | 本字典按当前服务实际写入说明，例如来源引用为 `purchase_raw_record_id` / `currency_raw_record_id`；不把 JSON 子字段算成数据库列 |
| 母采购明细             | 表与外键已定义，但当前保存链路未发现写入；母采购单头与币种证据已接入                                                           |
| 同步记录、增量水位     | `sync_runs/cursors` 有迁移结构，尚未接入持久同步；现有手动拉取保存走 source                                                    |
| 柠檬云 API 与企微发送  | 数据结构保留扩展字段，基础字典时 open2 自动拉票、企微自动发送尚未接入；企微当前实现见文末 0022 增量说明                                                                     |
| 数据库内实际结构       | 未连业务库核对；本字典不能替代目标库版本、列定义及数据检查                                                                     |

## 7. 核对依据与维护

中文备注迁移在隔离 MySQL 8.4 验证：26 表、422 列全部存在中文备注；升级、降级恢复原备注和再次升级后，字段声明、默认值、自增、生成列、索引、外键与样例数据保持一致。`schema_version` 是工具管理表，不在本次业务字段备注范围。目标业务库尚未执行本次迁移。

- 结构：[迁移目录](../../backend/migrations/versions/)、各表上方实体链接、[公共字段类型](../../backend/core/schema.py)。本次静态核对覆盖 26 表全部 422 列；同步两表取自基线迁移，其余取自当前实体。
- 语义：[source](../../backend/modules/source/README.md)、[review](../../backend/modules/review/README.md)、[task](../../backend/modules/task/README.md)、[invoice](../../backend/modules/invoice/README.md)、[matching](../../backend/modules/matching/README.md)、[sync](../../backend/modules/sync/README.md) 的服务、规则与模块文档。
- 后续增减字段应同步更新本字典。新增迁移表示代码具备升级路径，只有目标环境成功执行后才可称该环境已升级。


<a id="sync_lemon_bindings"></a>

### sync_lemon_bindings｜柠檬云已有账号绑定状态

迁移 `0016_sync_lemon_bindings` 新增并带中文字段备注。一行对应官方环境、应用与管理员身份；密码、授权码及令牌不落库。绑定流程、失败恢复与部署约束见[账号绑定说明](../lemon-account-binding.md)。

| 字段 | 类型 | 可空 | 默认 | 说明 |
| --- | --- | --- | --- | --- |
| id | BIGINT UNSIGNED | 否 | 自增 | 主键 |
| scope_key | VARCHAR(64) | 否 | — | 环境、应用与 owner 摘要，唯一约束 |
| owner | VARCHAR(190) | 否 | — | 发起绑定的认证身份 |
| mobile | VARCHAR(32) | 否 | — | 已有账号手机号 |
| status | VARCHAR(20) | 否 | — | CHECK：unbound、binding、unknown、bound |
| verified_at | DATETIME(6) | 是 | — | 最近明确成功或查询核实时间，UTC |
| created_at | DATETIME(6) | 否 | CURRENT_TIMESTAMP(6) | 记录创建时间，UTC |
| updated_at | DATETIME(6) | 否 | CURRENT_TIMESTAMP(6) | DAO 更新的最近修改时间，UTC |

## 企微通知增量字段（0022，2026-10-19）

现有 `task_notifications.channel` 的 wecom 表示渠道已确认发送，`channel_message_id` 保存目标群成功回执对应消息 ID。尚在准备、提交、待确认或结果未知时仅写入以下执行台账。

### `task_notification_deliveries`

企微通知执行及恢复证据。

| 字段 | 类型 | 可空 | 含义 |
| --- | --- | --- | --- |
| `id` | BIGINT | 否 | 发送执行主键 |
| `task_id` | BIGINT | 否 | 所属任务 |
| `notification_id` | BIGINT | 否 | 通知版本 |
| `request_id` | VARCHAR(64) | 否 | 客户端幂等编号 |
| `request_sha256` | VARCHAR(64) | 否 | 提交请求摘要 |
| `corp_id` | VARCHAR(190) | 否 | 冻结企微企业身份 |
| `chat_id` | VARCHAR(190) | 否 | 冻结目标群 |
| `sender_userid` | VARCHAR(190) | 否 | 冻结实际群主 |
| `group_binding_id` | BIGINT | 否 | 冻结的供应商级群绑定，指向 task_supplier_groups.id；0074 起不再与抬头配置二选一 |
| `group_binding_version` | BIGINT | 否 | 冻结绑定版本 |
| `snapshot_json` | JSON | 否 | 正文、依据与合同清单快照，不含文件字节 |
| `snapshot_sha256` | VARCHAR(64) | 否 | 冻结快照摘要 |
| `status` | VARCHAR(32) | 否 | 发送状态：preparing/submitting/pending_confirmation/sent/failed/unknown |
| `created_by` | VARCHAR(190) | 否 | 认证提交身份 |
| `submitted_at` | DATETIME | 是 | 进入创建阶段时间 UTC |
| `channel_message_id` | VARCHAR(190) | 是 | 渠道 msgid |
| `channel_status` | VARCHAR(32) | 是 | 目标群渠道状态 |
| `sent_at` | DATETIME | 是 | 目标群实际发送时间 UTC |
| `last_checked_at` | DATETIME | 是 | 最近查询时间 UTC |
| `next_check_at` | DATETIME | 是 | 允许下次查询时间 UTC |
| `error_code` | VARCHAR(64) | 是 | 脱敏错误码 |
| `error_message` | VARCHAR(500) | 是 | 脱敏说明 |
| `evidence_json` | JSON | 否 | 素材编号与核实证据 |
| `lease_token` | VARCHAR(64) | 否 | 执行领取令牌 |
| `lease_expires_at` | DATETIME | 否 | 领取有效期，不代表可以重发 |
| `resolved_by` | VARCHAR(190) | 是 | 核实操作者 |
| `resolved_at` | DATETIME | 是 | 核实时间 UTC |
| `resolution_reason` | VARCHAR(500) | 是 | 核实原因 |
| `created_at` | DATETIME | 否 | 本地记录创建时间，UTC |
| `updated_at` | DATETIME | 否 | 本地记录最后更新时间，UTC；由 DAO 更新 |

### `task_notification_group_guards`

同群跨任务发送互斥守卫。

| 字段 | 类型 | 可空 | 含义 |
| --- | --- | --- | --- |
| `corp_id` | VARCHAR(190) | 否 | 企微企业身份 |
| `chat_id` | VARCHAR(190) | 否 | 客户群身份 |
| `active_delivery_id` | BIGINT | 是 | 未决发送执行 |
| `created_at` | DATETIME | 否 | 本地记录创建时间，UTC |
| `updated_at` | DATETIME | 否 | 本地记录最后更新时间，UTC；由 DAO 更新 |

notification_id、request_id 各自唯一；企业和非空 channel_message_id 联合唯一。群守卫以企业和群作为复合主键。两表均不允许通过降级清除发送证据。结构与状态规则以[数据库设计第 13 节](../architecture/database.md#13-企微通知执行与群守卫2026-10-19)为准。


## NS 后台保存批次（0024，2026-10-19）

### `sync_ns_runs`

NS 来源按批后台保存记录与结果，不保存令牌。

| 字段 | 类型 | 可空 | 含义 |
| --- | --- | --- | --- |
| `id` | BIGINT | 否 | 同步批次记录主键 |
| `scope_key` | VARCHAR(64) | 否 | NS 账户与认证身份摘要 |
| `request_id` | VARCHAR(36) | 否 | 调用方请求编号，重复提交只查询原结果 |
| `kind` | VARCHAR(32) | 否 | sub-purchase-orders 或 customs-declarations |
| `request` | JSON | 否 | 本批分页与日期条件快照 |
| `status` | VARCHAR(20) | 否 | running / completed / partial / interrupted / failed / unknown |
| `result` | JSON | 是 | 本批实际保存结果，含逐单状态 |
| `error` | VARCHAR(500) | 是 | 脱敏失败原因 |
| `run_id` | BIGINT | 是 | 所属定时计划批次（`0040`），外键指向 `sync_runs`；手动按批保存为空 |
| `created_at` | DATETIME | 否 | 本地记录创建时间，UTC |
| `updated_at` | DATETIME | 否 | 本地记录最后更新时间，UTC；由 DAO 更新 |

`scope_key` 与 `request_id` 联合唯一；按 `scope_key, status`、`run_id, status` 建索引。定时计划的分页记录 `scope_key` 为 NS 账户摘要，由所属批次统计一次，近 14 天同步情况不重复计数。running 记录在当前进程无执行时按待核实展示，迁移不允许降级删除。接口与状态说明见[同步模块](../../backend/modules/sync/README.md#后台保存批次与耗时日志2026-10-19)。

## 漏录表补齐（2026-10-19 核对）

以下 6 张表此前已由迁移建表，但本字典未收录；字段取自实体定义（`entity/`），其中 `sync_lemon_runs` 已按 `0025` 更新，`sync_lemon_jobs` 为停用前结构。标注“区分大小写”的字段使用 `utf8mb4_bin` 排序规则。各表由哪个迁移新建或修改见[表与迁移对照](schema-map.md)。

<a id="task_external_groups"></a>

### task_external_groups｜Excel 导入的外部群目录

迁移 `0017` 新建，`0019`、`0020` 将群创建时间、群人数改为可空。一行一个企微外部群，供应商关联由人工维护。`chat_id` 唯一。

| 字段 | 类型 | 可空 | 默认 | 说明 |
| --- | --- | --- | --- | --- |
| id | BIGINT UNSIGNED | 否 | 自增 | 主键 |
| chat_id | VARCHAR(190) | 否 | — | 企微外部群身份，区分大小写，唯一 |
| group_name | VARCHAR(200) | 否 | — | 导入群名 |
| owner_name | VARCHAR(100) | 否 | — | 导入群主姓名 |
| owner_userid | VARCHAR(190) | 否 | — | 群主企微用户 ID，区分大小写 |
| member_count | INT | 是 | — | 导入时群人数，文件未提供时为空 |
| department | VARCHAR(255) | 否 | — | 群主所在部门 |
| group_created_at | DATETIME(6) | 是 | — | 群创建时间，UTC；文件未提供时为空 |
| filename | VARCHAR(255) | 否 | — | 最近一次导入的文件名 |
| version | INT | 否 | — | 目录乐观版本 |
| updated_by | VARCHAR(200) | 否 | — | 最后确认导入的认证身份 |
| created_at | DATETIME(6) | 否 | CURRENT_TIMESTAMP(6) | 记录创建时间，UTC |
| updated_at | DATETIME(6) | 否 | CURRENT_TIMESTAMP(6) | DAO 更新的最近修改时间，UTC |

<a id="task_group_imports"></a>

### task_group_imports｜外部群导入预览与确认留痕

迁移 `0017` 新建。一行一次导入预览；不保存原始文件，只保存服务端解析后的不可变快照，确认结果用于幂等重放。

| 字段 | 类型 | 可空 | 默认 | 说明 |
| --- | --- | --- | --- | --- |
| id | VARCHAR(36) | 否 | — | 随机导入预览编号，区分大小写，主键 |
| owner | VARCHAR(200) | 否 | — | 创建预览的认证身份 |
| filename | VARCHAR(255) | 否 | — | 原始文件名 |
| status | VARCHAR(20) | 否 | — | pending 待确认、confirmed 已确认 |
| snapshot | LONGTEXT | 否 | — | 解析行与候选的不可变 JSON 快照 |
| confirmation | LONGTEXT | 是 | — | 确认请求与真实结果 JSON |
| created_at | DATETIME(6) | 否 | CURRENT_TIMESTAMP(6) | 记录创建时间，UTC |
| updated_at | DATETIME(6) | 否 | CURRENT_TIMESTAMP(6) | DAO 更新的最近修改时间，UTC |

<a id="task_declaration_documents"></a>

### task_declaration_documents｜报关资料归档记录

一行一张报关单的一类资料（报关单、销售合同、发票），由 NS 下载，同一报关单的各供应商任务共用（迁移 0028，2026-10-23）。文件正文不存数据库。

结构依据：[表定义](../../backend/modules/task/entity/declaration_document.py)；业务说明：[task 模块](../../backend/modules/task/README.md)。

| 字段 | MySQL 类型 | 可空 | 默认 | 中文含义 |
| --- | --- | --- | --- | --- |
| `id` | `BIGINT UNSIGNED` | 否 | 自增 | 报关资料记录主键 |
| `customs_declaration_id` | `BIGINT UNSIGNED` | 否 | — | 报关单本地主键，指向 source_customs_declarations.id |
| `ns_account` | `VARCHAR(100)` | 否 | — | NS 账套标识 |
| `record_no` | `VARCHAR(150)` | 是 | — | 报关单 CD 编号，下载时按此在 NS 重新定位 |
| `doc_type` | `VARCHAR(30)` | 否 | — | customs_declaration 报关单；sales_contract 销售合同；invoice 发票 |
| `status` | `VARCHAR(20)` | 否 | pending | pending 待下载；archived 已保存到共享盘；failed 失败待人工重试 |
| `files` | `JSON` | 是 | — | 已归档文件列表 [{filename, sha256, path}] |
| `ns_id` | `VARCHAR(40)` | 是 | — | 下载环境中的报关单内部 ID |
| `error_message` | `VARCHAR(500)` | 是 | — | 脱敏失败原因，成功后清空 |
| `requested_by` | `VARCHAR(200)` | 否 | — | 最近一次登记或人工重试的认证身份 |
| `attempts` | `INTEGER` | 否 | 0 | 已尝试下载次数 |
| `archived_at` | `DATETIME(6)` | 是 | — | 最近一次成功归档时间，UTC |
| `created_at` | `DATETIME(6)` | 否 | CURRENT_TIMESTAMP(6) | 本地记录创建时间，UTC |
| `updated_at` | `DATETIME(6)` | 否 | CURRENT_TIMESTAMP(6) | 本地记录最后更新时间，UTC；由 DAO 更新 |

**关联与约束**

- 主键：`id`。
- 唯一约束 `uq_task_declaration_document`：`(customs_declaration_id, doc_type)`。
- 查询索引 `ix_task_declaration_doc_status`：`(status, id)`。
- 数据库检查：`doc_type IN ('customs_declaration','sales_contract','invoice')`；`status IN ('pending','archived','failed')`。

<a id="task_signed_contracts"></a>

### task_signed_contracts｜回签合同上传记录

每行是一份回签合同版本。子采购单与有效标志联合唯一，最多一份有效。撤销后保留旧行和原件，操作者、时间及版本编号记入任务事件。文件正文不存数据库。

结构依据：[表定义](../../backend/modules/task/entity/signed_contract.py)；业务说明：[task 模块](../../backend/modules/task/README.md)。

| 字段 | MySQL 类型 | 可空 | 默认 | 中文含义 |
| --- | --- | --- | --- | --- |
| `id` | `BIGINT UNSIGNED` | 否 | 自增 | 回签合同记录主键 |
| `purchase_order_id` | `BIGINT UNSIGNED` | 否 | — | 子采购单本地主键，指向 source_purchase_orders.id |
| `customs_declaration_id` | `BIGINT UNSIGNED` | 是 | — | 外贸 NS 报关单本地主键 |
| `logistics_declaration_id` | `BIGINT UNSIGNED` | 是 | — | 电商物流报关单本地主键，0091 起与外贸报关单二选一 |
| `order_no` | `VARCHAR(150)` | 否 | — | 子采购单号 |
| `original_filename` | `VARCHAR(255)` | 否 | — | 上传时的原文件名 |
| `filename` | `VARCHAR(255)` | 否 | — | 归档文件名，电商为柜号_供应商简称_子采购单号 |
| `active` | `SMALLINT` | 是 | 1 | 有效登记为 1，已撤销为 NULL，允许保留多次撤销历史 |
| `sha256` | `CHAR(64)` | 否 | — | 文件内容摘要，用于防止静默覆盖 |
| `archive_path` | `VARCHAR(2048)` | 否 | — | 共享盘路径 |
| `uploaded_by` | `VARCHAR(200)` | 否 | — | 上传的认证身份 |
| `created_at` | `DATETIME(6)` | 否 | CURRENT_TIMESTAMP(6) | 本地记录创建时间，UTC |
| `updated_at` | `DATETIME(6)` | 否 | CURRENT_TIMESTAMP(6) | 本地记录最后更新时间，UTC；由 DAO 更新 |

**关联与约束**

- 主键：`id`。
- 唯一约束 `uq_task_signed_contract_order`：`(purchase_order_id)`。

<a id="task_contract_jobs"></a>

### task_contract_jobs｜合同自动归档队列

迁移 `0021` 新建。财务审核提交时在同一事务登记，一行对应“任务 × 子采购单”（联合唯一）；不保存 PDF。`task_id` 外键指向 `task_tasks`，`purchase_order_id` 属于 source 模块，只存 ID。按 `status, id` 建索引供后台取待处理作业。

| 字段 | 类型 | 可空 | 默认 | 说明 |
| --- | --- | --- | --- | --- |
| id | BIGINT UNSIGNED | 否 | 自增 | 主键 |
| task_id | BIGINT UNSIGNED | 否 | — | 开票任务 ID |
| purchase_order_id | BIGINT UNSIGNED | 否 | — | 子采购单 ID，不建跨模块外键 |
| actor | VARCHAR(190) | 否 | — | 触发归档的财务审核身份 |
| status | VARCHAR(20) | 否 | pending | CHECK：pending 待处理、completed 已归档、failed 失败待人工重试 |
| error_message | VARCHAR(500) | 是 | — | 脱敏失败原因，成功后清空 |
| created_at | DATETIME(6) | 否 | CURRENT_TIMESTAMP(6) | 记录创建时间，UTC |
| updated_at | DATETIME(6) | 否 | CURRENT_TIMESTAMP(6) | DAO 更新的最近修改时间，UTC |

<a id="sync_lemon_runs"></a>

### sync_lemon_runs｜柠檬云拉票记录

迁移 `0018` 新建；`0025` 新增 `run_id`、`queued`/`split` 状态并删除 `0023` 的 `background`。一行一次单账套日期范围拉票：手动拉票 `run_id` 为空；后台批次的每个日期分片也是一行，`run_id` 指向 [sync_runs](#sync_runs)，排队时即建行，领取后转为 running，提交结果写在同一行。不保存令牌。`scope_key, request_id` 联合唯一，重复提交只返回原结果；按 `scope_key, status` 与 `run_id, status` 建索引。running 记录不能当作普通失败重发；后台分片 running 而不在本进程执行时按“结果待核实”展示。

| 字段 | 类型 | 可空 | 默认 | 说明 |
| --- | --- | --- | --- | --- |
| id | BIGINT UNSIGNED | 否 | 自增 | 主键 |
| scope_key | VARCHAR(64) | 否 | — | 环境、应用与认证身份摘要，区分大小写 |
| request_id | VARCHAR(36) | 否 | — | 调用方请求编号，区分大小写 |
| asid | VARCHAR(32) | 否 | — | 授权账套编号 |
| account_name | VARCHAR(255) | 否 | — | 账套名称快照 |
| start_date | DATE | 否 | — | 起始开票日期 |
| end_date | DATE | 否 | — | 结束开票日期（含当天） |
| status | VARCHAR(20) | 否 | — | queued 后台分片待执行、running 执行中或待核实、completed 已提交、failed 未保存、split 超量已拆分为两个子分片 |
| result | JSON | 是 | — | 请求快照（业务类型、补拉发票 ID）及已提交的实际保存统计 |
| error | VARCHAR(500) | 是 | — | 脱敏失败原因；split 行保留原超量原因 |
| run_id | BIGINT UNSIGNED | 是 | — | 所属后台批次，手动拉票为空；外键指向 sync_runs |
| created_at | DATETIME(6) | 否 | CURRENT_TIMESTAMP(6) | 记录创建时间，UTC |
| updated_at | DATETIME(6) | 否 | CURRENT_TIMESTAMP(6) | DAO 更新的最近修改时间，UTC |

<a id="sync_lemon_plans"></a>

### sync_lemon_plans｜柠檬云每日同步计划

迁移 `0023` 新建。一行对应一个应用、环境与管理员身份（`scope_key` 唯一）；配置快照不含凭据。计划规则见[后台同步说明](../lemon-background-sync.md)。

| 字段 | 类型 | 可空 | 默认 | 说明 |
| --- | --- | --- | --- | --- |
| id | BIGINT UNSIGNED | 否 | 自增 | 主键 |
| scope_key | VARCHAR(64) | 否 | — | 应用、环境与管理员身份摘要，区分大小写，唯一 |
| owner | VARCHAR(190) | 否 | — | 计划授权身份 |
| enabled | BOOLEAN | 否 | — | 是否启用 |
| revision | INT | 否 | — | 编辑版本，防止覆盖并发修改 |
| configuration | JSON | 否 | — | 账套范围、每日时间与滚动天数快照 |
| next_run_at | DATETIME(6) | 是 | — | 下一次触发时间，UTC |
| created_at | DATETIME(6) | 否 | CURRENT_TIMESTAMP(6) | 记录创建时间，UTC |
| updated_at | DATETIME(6) | 否 | CURRENT_TIMESTAMP(6) | DAO 更新的最近修改时间，UTC |

<a id="sync_ns_plans"></a>

### sync_ns_plans｜NS 来源每日定时同步计划

迁移 `0040` 新建。一行对应一个 NS 账户（`scope_key` 唯一，为账户摘要），系统管理员共同管理；配置只含单据范围（报关单、子采购单）、每日执行时间与回扫天数，不含凭据。到期后按单据类型在 `sync_runs` 各生成一个批次（`ns_plan_id` 指向本表），每页执行记录写入 `sync_ns_runs`（`run_id` 指向批次）。规则见[同步模块](../../backend/modules/sync/README.md#ns-定时同步计划2026-10-29)。

| 字段 | 类型 | 可空 | 默认 | 说明 |
| --- | --- | --- | --- | --- |
| id | BIGINT UNSIGNED | 否 | 自增 | 主键 |
| scope_key | VARCHAR(64) | 否 | — | NS 账户摘要，区分大小写，唯一 |
| owner | VARCHAR(190) | 否 | — | 最近保存计划的管理员，后台执行沿用该身份并在执行前复核 |
| enabled | BOOLEAN | 否 | — | 是否启用 |
| revision | INT | 否 | — | 编辑版本，防止覆盖并发修改 |
| configuration | JSON | 否 | — | `kinds`、`times`、`lookbackDays`；自动暂停时另含 `pausedReason` |
| next_run_at | DATETIME(6) | 是 | — | 下一次触发时间，UTC；暂停时为空 |
| created_at | DATETIME(6) | 否 | CURRENT_TIMESTAMP(6) | 记录创建时间，UTC |
| updated_at | DATETIME(6) | 否 | CURRENT_TIMESTAMP(6) | DAO 更新的最近修改时间，UTC |

<a id="sync_lemon_jobs"></a>

### sync_lemon_jobs｜柠檬云后台账套拉取分片（已停用）

迁移 `0023` 新建；**`0025` 起停用**：每行数据已并入 [sync_lemon_runs](#sync_lemon_runs)（`run_id` 指向批次），代码不再读写，也没有实体定义。表与数据保留在库中，由管理员核对后手工删除。以下为停用前结构，供核对历史数据：后台批次（`sync_runs`）按账套与日期拆成分片，一行一个分片；`run_id` 外键指向 `sync_runs`，`request_id` 唯一并对应 `sync_lemon_runs` 的请求编号。按 `run_id, status` 建索引。

| 字段 | 类型 | 可空 | 默认 | 说明 |
| --- | --- | --- | --- | --- |
| id | BIGINT UNSIGNED | 否 | 自增 | 主键 |
| run_id | BIGINT UNSIGNED | 否 | — | 所属批次 |
| request_id | VARCHAR(36) | 否 | — | 对应 `sync_lemon_runs.request_id`，区分大小写，唯一 |
| asid | VARCHAR(32) | 否 | — | 授权账套编号 |
| account_name | VARCHAR(255) | 否 | — | 发现时的账套名称 |
| start_date | DATE | 否 | — | 起始开票日期 |
| end_date | DATE | 否 | — | 结束开票日期（含当天） |
| status | VARCHAR(20) | 否 | — | queued、running、completed、failed、unknown、split |
| error | VARCHAR(500) | 是 | — | 脱敏原因 |
| created_at | DATETIME(6) | 否 | CURRENT_TIMESTAMP(6) | 记录创建时间，UTC |
| updated_at | DATETIME(6) | 否 | CURRENT_TIMESTAMP(6) | DAO 更新的最近修改时间，UTC |


### task_signed_upload_jobs｜回签合同上传队列

| 字段 | 说明 |
| --- | --- |
| id | 服务端文件 UUID 主键 |
| batch_id / actor / position | 客户端批次 UUID、认证操作者和文件顺序；联合唯一 |
| business_line | 0086 上传所属业务端，VARCHAR(16)，历史记录允许为空 |
| task_scope | 0097 详情上传时核实的任务范围，JSON，包含锚点及合并视图成员和分组参数，历史与列表批次为空 |
| manifest_sha256 | 原始批次清单摘要，约束请求重试幂等 |
| filename / order_no | 文件名与指定或匹配到的子采购单号 |
| size_bytes / received_bytes / sha256 | 声明大小、持久接收进度与完整文件摘要 |
| status / reason | 上传、排队、归档及逐文件结果；中文原因 |
| archive_path | 最终共享盘路径，上传文件正文不入库 |
| created_at / updated_at | 本地创建和更新时间，UTC |

迁移 `0030_task_signed_upload_jobs` 新建；拥有 `(status, created_at)` 索引，状态检查约束包括 uploading、queued、running、saved、unmatched、ambiguous、conflict、failed。


<a id="matching_invoice_archive_jobs"></a>

### matching_invoice_archive_jobs｜进项发票自动归档任务

迁移 `0098_matching_archive_jobs`。一张发票一条当前任务。按状态、下次处理时间和主键读取到期任务。每次有效比对变化递增轮次，旧轮次不能写回新任务。

| 字段 | 类型 | 可空 | 含义 |
| --- | --- | --- | --- |
| id | BIGINT UNSIGNED | 否 | 自增主键 |
| invoice_id | BIGINT UNSIGNED | 否 | 本地发票 ID，唯一 |
| version_id | BIGINT UNSIGNED | 否 | 触发时的本地发票版本 ID |
| revision | INT | 否 | 任务轮次 |
| status | VARCHAR(16) | 否 | pending 等待处理或重试，saved 已归档，skipped 已失效，failed 须人工处理，不再自动重试 |
| attempts | INT | 否 | 本轮处理次数，连接类故障不设上限 |
| next_attempt_at | DATETIME(6) | 是 | UTC 下次处理时间，结束时为空 |
| reason | VARCHAR(255) | 否 | 脱敏结果或失败说明 |
| created_at / updated_at | DATETIME(6) | 否 | 创建及最近更新时间，UTC |

<a id="matching_invoice_files"></a>

### matching_invoice_files｜发票文件归档记录

一行一张发票在一个报关单文件夹中的归档文件（迁移 `0031_matching_invoice_files`，2026-10-26）。比对通过的发票自动归档或人工批量上传，按发票号码找到分配的子采购单及所属报关单；发票跨报关单时各存一份。内容不同不覆盖，文件正文不存数据库。

结构依据：[表定义](../../backend/modules/matching/entity/invoice_file.py)；业务说明：[matching 模块](../../backend/modules/matching/README.md)。

| 字段 | MySQL 类型 | 可空 | 默认 | 中文含义 |
| --- | --- | --- | --- | --- |
| `id` | `BIGINT UNSIGNED` | 否 | 自增 | 发票文件记录主键 |
| `invoice_id` | `BIGINT UNSIGNED` | 否 | — | 本地发票 ID，指向 invoice_headers.id |
| `customs_declaration_id` | `BIGINT UNSIGNED` | 是 | — | 外贸 NS 报关单本地主键 |
| `logistics_declaration_id` | `BIGINT UNSIGNED` | 是 | — | 电商物流报关单本地主键，0091 起与外贸报关单二选一 |
| `invoice_no` | `VARCHAR(100)` | 否 | — | 发票号码 |
| `original_filename` | `VARCHAR(255)` | 否 | — | 上传时的原文件名 |
| `filename` | `VARCHAR(255)` | 否 | — | 归档文件名：发票_发票号码 |
| `sha256` | `CHAR(64)` | 否 | — | 文件内容摘要，用于防止静默覆盖 |
| `archive_path` | `VARCHAR(2048)` | 否 | — | 共享盘路径 |
| `uploaded_by` | `VARCHAR(200)` | 否 | — | 上传的认证身份 |
| `created_at` | `DATETIME(6)` | 否 | CURRENT_TIMESTAMP(6) | 本地记录创建时间，UTC |
| `updated_at` | `DATETIME(6)` | 否 | CURRENT_TIMESTAMP(6) | 本地记录最后更新时间，UTC；由 DAO 更新 |

**关联与约束**

- 主键：`id`。
- 唯一约束 `uq_matching_invoice_file`：`(invoice_id, customs_declaration_id)`。
- 跨模块只存 ID，不建外键。

## 财务后台计算与查询快照（0032，2026-10-27）

计算队列与投影归 review 所有；跨模块只记录来源 ID。来源、审批及冻结历史不被重建命令修改。

<a id="review_calculation_jobs"></a>

### review_calculation_jobs｜财务后台计算队列，按账套合并请求并持久重试

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `id` | `BIGINT` | 计算队列本地主键 |
| `ns_account` | `VARCHAR(100)` | 需要更新财务查询快照的 NS 账套 |
| `requested_revision` | `INTEGER` | 同步或审核提交时递增的请求代次 |
| `completed_revision` | `INTEGER` | 已原子发布的代次 |
| `calculation_key` | `VARCHAR(100)` | 算法版本及人民币容差 |
| `attempts` | `INTEGER` | 当前代次连续失败次数 |
| `retry_at` | `DATETIME` | 失败后最早重试时间，UTC |
| `last_error` | `VARCHAR(300)` | 计算失败的中文说明 |
| `created_at` | `DATETIME` | 本地记录创建时间，UTC |
| `updated_at` | `DATETIME` | 本地记录最后更新时间，UTC；由 DAO 更新 |


<a id="review_declaration_snapshots"></a>

### review_declaration_snapshots｜财务报关单查询快照，后台计算后原子更新，列表只读取本表

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `id` | `BIGINT` | 财务查询快照本地主键 |
| `customs_declaration_id` | `BIGINT` | 来源报关单本地主键；跨模块不建外键 |
| `ns_account` | `VARCHAR(100)` | 来源 NS 账套 |
| `declaration_date` | `DATE` | 申报日期，用于稳定分页排序 |
| `review_status` | `VARCHAR(24)` | 审核状态：pending 或 approved |
| `source_changed` | `BOOLEAN` | 来源是否变化且需要重审 |
| `approved_at` | `DATETIME` | 有效审核时间，UTC；用于北京时间自然月统计 |
| `margin_alert` | `BOOLEAN` | 兼容早期混合告警的展示字段 |
| `margin_negative` | `BOOLEAN` | 独立申报幅度异常标记，空值兼容尚未回填的历史快照 |
| `unit_mismatch` | `BOOLEAN` | 独立单位不一致标记，空值兼容尚未回填的历史快照 |
| `auto_eligible` | `BOOLEAN` | 是否满足自动审核预判条件；不代表自动批准 |
| `search_text` | `TEXT` | CD、报关单号、PL、子采购单号和品名搜索文本 |
| `payload` | `LONGTEXT` | 完整展示快照 JSON，包含行级金额和审核计算明细 |
| `calculated_at` | `DATETIME` | 后台计算时间，UTC |
| `created_at` | `DATETIME` | 本地记录创建时间，UTC |
| `updated_at` | `DATETIME` | 本地记录最后更新时间，UTC；由 DAO 更新 |


<a id="review_snapshot_suppliers"></a>

### review_snapshot_suppliers｜财务查询快照的供应商筛选投影

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `id` | `BIGINT` | 财务快照供应商关联主键 |
| `declaration_id` | `BIGINT` | 财务快照对应的来源报关单 ID |
| `supplier_id` | `BIGINT` | 来源供应商 ID；跨模块不建外键 |
| `ns_account` | `VARCHAR(100)` | 来源 NS 账套 |
| `name` | `VARCHAR(500)` | 来源供应商名称快照 |
| `created_at` | `DATETIME` | 本地记录创建时间，UTC |
| `updated_at` | `DATETIME` | 本地记录最后更新时间，UTC；由 DAO 更新 |

队列按 `ns_account` 唯一，快照按 `customs_declaration_id` 唯一，供应商关联按 `declaration_id + supplier_id` 唯一。快照到队列、供应商关联到快照设本模块外键；来源 ID 不设跨模块外键。列表按账套／审核状态／申报日期／来源 ID 索引分页，另设异常、自动审核、供应商筛选索引。

## 飞书登录与人员权限（0033，2026-10-27）

人员与部门以飞书为准，本地只保存副本；部门默认角色与个人角色由系统管理员在“权限管理”页配置。会话仍在 API 进程内存中。方案见 [飞书登录、部门同步与权限方案](../feishu-identity-plan.md)，结构依据：[identity 表定义](../../backend/modules/identity/entity/)。

<a id="identity_departments"></a>

### identity_departments｜飞书部门副本

飞书部门副本，用于选择同步范围与配置部门默认角色

| 字段                 | MySQL 类型        | 可空 | 默认                 | 中文含义                                               |
| -------------------- | ----------------- | ---- | -------------------- | ------------------------------------------------------ |
| `id`                 | `BIGINT UNSIGNED` | 否   | 自增                 | 部门本地主键                                           |
| `open_department_id` | `VARCHAR(64)`     | 否   | —                    | 飞书部门 ID（open_department_id，od- 开头）            |
| `parent_open_id`     | `VARCHAR(64)`     | 是   | —                    | 上级飞书部门 ID；0 表示企业根部门，空表示未知          |
| `name`               | `VARCHAR(200)`    | 否   | —                    | 部门名称，以飞书为准                                   |
| `active`             | `BOOL`            | 否   | 1                    | 是否仍在飞书通讯录权限范围内且未删除；否时不再同步成员 |
| `synced_at`          | `DATETIME(6)`     | 否   | —                    | 最近一次从飞书读到该部门的时间，UTC                    |
| `created_at`         | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录创建时间，UTC                                  |
| `updated_at`         | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录最后更新时间，UTC；由 DAO 更新                 |

**关联与约束**

- 主键：`id`。
- 唯一约束 `uq_identity_department_open`：`(open_department_id)`。
- 查询索引 `ix_identity_department_parent`：`(parent_open_id)`。

<a id="identity_sync_scopes"></a>

### identity_sync_scopes｜成员同步范围

成员同步范围：只同步这些部门及其下级部门的成员，范围外的人不能登录

| 字段            | MySQL 类型        | 可空 | 默认                 | 中文含义                                             |
| --------------- | ----------------- | ---- | -------------------- | ---------------------------------------------------- |
| `id`            | `BIGINT UNSIGNED` | 否   | 自增                 | 同步范围主键                                         |
| `department_id` | `BIGINT UNSIGNED` | 否   | —                    | 同步根部门，指向 identity_departments.id；含全部下级 |
| `created_by`    | `VARCHAR(200)`    | 否   | —                    | 设置该范围的认证操作者                               |
| `created_at`    | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录创建时间，UTC                                |
| `updated_at`    | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录最后更新时间，UTC；由 DAO 更新               |

**关联与约束**

- 主键：`id`。
- 唯一约束 `uq_identity_sync_scope`：`(department_id)`。

<a id="identity_department_roles"></a>

### identity_department_roles｜部门默认角色

部门默认角色：该部门及其下级部门的成员自动获得

| 字段            | MySQL 类型        | 可空 | 默认                 | 中文含义                                    |
| --------------- | ----------------- | ---- | -------------------- | ------------------------------------------- |
| `id`            | `BIGINT UNSIGNED` | 否   | 自增                 | 部门默认角色主键                            |
| `department_id` | `BIGINT UNSIGNED` | 否   | —                    | 部门，指向 identity_departments.id          |
| `role`          | `VARCHAR(40)`     | 否   | —                    | 角色代码，见 identity/policy/role_policy.py |
| `granted_by`    | `VARCHAR(200)`    | 否   | —                    | 授予该角色的认证操作者                      |
| `created_at`    | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录创建时间，UTC                       |
| `updated_at`    | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录最后更新时间，UTC；由 DAO 更新      |

**关联与约束**

- 主键：`id`。
- 唯一约束 `uq_identity_department_role`：`(department_id, role)`。

<a id="identity_users"></a>

### identity_users｜飞书人员与本地账号

飞书人员按同步范围校验。本地账号由系统管理员单独开通，使用随机的 `local:<UUID>` 作为人员标识，无飞书部门。0087 的唯一索引 `uq_identity_local_username` 保留已删除用户名，飞书成员登录名为空。

0035 新增 `enabled BOOL NOT NULL DEFAULT 0`：管理员是否启用。升级时为已有人员设为 1 保留原登录行为；新导入为 0，只有在职、处于范围内、有角色且 enabled 为 1 才能登录。同步不覆盖此字段。

| 字段              | MySQL 类型        | 可空 | 默认                 | 中文含义                                                   |
| ----------------- | ----------------- | ---- | -------------------- | ---------------------------------------------------------- |
| `id`              | `BIGINT UNSIGNED` | 否   | 自增                 | 人员本地主键                                               |
| `user_id`         | `VARCHAR(64)`     | 否   | —                    | 飞书企业内用户 ID（user_id）；操作者记为 user:fs:<user_id> |
| `open_id`         | `VARCHAR(64)`     | 是   | —                    | 飞书应用内用户 ID（open_id）                               |
| `union_id`        | `VARCHAR(64)`     | 是   | —                    | 飞书开发者维度用户 ID（union_id）                          |
| `name`            | `VARCHAR(200)`    | 否   | —                    | 姓名，以飞书为准                                           |
| `avatar_url`      | `VARCHAR(1024)`   | 是   | —                    | 头像地址（72×72）                                          |
| `active`          | `BOOL`            | 否   | 1                    | 是否可登录：在职、未冻结且在同步范围内；否时其会话立即失效 |
| `inactive_reason` | `VARCHAR(200)`    | 是   | —                    | 不可登录的原因，例如已离职、已移出同步范围                 |
| `custom_roles`    | `BOOL`            | 否   | 0                    | 是否只按个人角色授权；否时为部门默认角色与个人角色的并集   |
| `purchase_business_lines` | `JSON` | 否 | `[]` | 0069 旧采购业务资料；0070 后保留供核实，正式读写使用 business_lines |
| `finance_business_lines` | `JSON` | 否 | `[]` | 0069 旧财务业务资料；0070 后保留供核实，正式读写使用 business_lines |
| `business_lines` | `JSON` | 否 | `[]` | 统一负责业务：trade 外贸、ecommerce 电商；岗位类型由飞书部门识别，不重复存储 |
| `access_lines` | `JSON` | 否 | `[]` | 0085 显式业务授权，与负责业务独立，系统管理员默认两端 |
| `access_revision` | `INT` | 否 | `0` | 0085 授权变更版本，保存时校验 |
| `local_username` | `VARCHAR(48)` | 是 | — | 0087 独立登录名，统一小写 |
| `password_digest` | `VARCHAR(255)` | 是 | — | 0087 含算法、参数、盐的密码摘要，删除时清空 |
| `credential_revision` | `INT` | 否 | `0` | 0087 本地密码和会话版本 |
| `temporary_until` | `DATETIME(6)` | 是 | — | 0087 临时密码失效时间，UTC，改为个人密码后清空 |
| `business_revision` | `INT` | 否 | 0 | 人员业务分工独立版本；并发保存校验 |
| `synced_at`       | `DATETIME(6)`     | 否   | —                    | 最近一次从飞书读到该人员的时间，UTC                        |
| `last_login_at`   | `DATETIME(6)`     | 是   | —                    | 最近一次飞书登录时间，UTC                                  |
| `created_at`      | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录创建时间，UTC                                      |
| `updated_at`      | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录最后更新时间，UTC；由 DAO 更新                     |

**关联与约束**

- 主键：`id`。
- 唯一约束 `uq_identity_user_id`：`(user_id)`。

<a id="identity_user_departments"></a>

### identity_user_departments｜人员所属部门

人员所属部门，以飞书为准；每次同步整体替换

| 字段            | MySQL 类型        | 可空 | 默认                 | 中文含义                               |
| --------------- | ----------------- | ---- | -------------------- | -------------------------------------- |
| `id`            | `BIGINT UNSIGNED` | 否   | 自增                 | 人员部门关系主键                       |
| `user_id`       | `BIGINT UNSIGNED` | 否   | —                    | 人员，指向 identity_users.id           |
| `department_id` | `BIGINT UNSIGNED` | 否   | —                    | 部门，指向 identity_departments.id     |
| `created_at`    | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录创建时间，UTC                  |
| `updated_at`    | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录最后更新时间，UTC；由 DAO 更新 |

**关联与约束**

- 主键：`id`。
- 唯一约束 `uq_identity_user_department`：`(user_id, department_id)`。

<a id="identity_user_roles"></a>

### identity_user_roles｜个人角色

管理员给个人追加的角色；人员 custom_roles 为是时只按这些角色授权

| 字段         | MySQL 类型        | 可空 | 默认                 | 中文含义                                    |
| ------------ | ----------------- | ---- | -------------------- | ------------------------------------------- |
| `id`         | `BIGINT UNSIGNED` | 否   | 自增                 | 个人角色主键                                |
| `user_id`    | `BIGINT UNSIGNED` | 否   | —                    | 人员，指向 identity_users.id                |
| `role`       | `VARCHAR(40)`     | 否   | —                    | 角色代码，见 identity/policy/role_policy.py |
| `granted_by` | `VARCHAR(200)`    | 否   | —                    | 授予该角色的认证操作者                      |
| `created_at` | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录创建时间，UTC                       |
| `updated_at` | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录最后更新时间，UTC；由 DAO 更新      |

**关联与约束**

- 主键：`id`。
- 唯一约束 `uq_identity_user_role`：`(user_id, role)`。

<a id="identity_login_flows"></a>

### identity_login_flows｜飞书登录流程

飞书登录流程：state 只能使用一次

| 字段           | MySQL 类型        | 可空 | 默认                 | 中文含义                                                                   |
| -------------- | ----------------- | ---- | -------------------- | -------------------------------------------------------------------------- |
| `id`           | `BIGINT UNSIGNED` | 否   | 自增                 | 登录流程主键                                                               |
| `state_hash`   | `CHAR(64)`        | 否   | —                    | state 的 SHA-256；原文只发给飞书，不入库                                   |
| `browser_hash` | `CHAR(64)`        | 否   | —                    | 登录流程 Cookie 的 SHA-256；回调时须一致，防止把他人的授权码登录到本浏览器 |
| `return_to`    | `VARCHAR(500)`    | 否   | —                    | 登录成功后回到的站内路径                                                   |
| `status`       | `VARCHAR(20)`     | 否   | —                    | pending 待回调；checking 正在向飞书核实；success 已登录；failed 失败       |
| `reason`       | `VARCHAR(300)`    | 是   | —                    | 失败原因，登录页展示                                                       |
| `user_id`      | `VARCHAR(64)`     | 是   | —                    | 完成登录的飞书 user_id                                                     |
| `expires_at`   | `DATETIME(6)`     | 否   | —                    | state 过期时间，UTC；创建后 10 分钟                                        |
| `finished_at`  | `DATETIME(6)`     | 是   | —                    | 回调处理完成时间，UTC                                                      |
| `created_at`   | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录创建时间，UTC                                                      |
| `updated_at`   | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录最后更新时间，UTC；由 DAO 更新                                     |

**关联与约束**

- 主键：`id`。
- 唯一约束 `uq_identity_login_state`：`(state_hash)`。

<a id="identity_sync_runs"></a>

### identity_sync_runs｜飞书同步记录

飞书部门与成员同步记录

| 字段                | MySQL 类型        | 可空 | 默认                 | 中文含义                                    |
| ------------------- | ----------------- | ---- | -------------------- | ------------------------------------------- |
| `id`                | `BIGINT UNSIGNED` | 否   | 自增                 | 同步记录主键                                |
| `trigger`           | `VARCHAR(20)`     | 否   | —                    | manual 手动；schedule 定时                  |
| `started_by`        | `VARCHAR(200)`    | 否   | —                    | 发起的认证操作者；定时为 system             |
| `status`            | `VARCHAR(20)`     | 否   | —                    | running 进行中；succeeded 成功；failed 失败 |
| `departments`       | `INTEGER`         | 否   | 0                    | 读取到的部门数                              |
| `users_added`       | `INTEGER`         | 否   | 0                    | 新增人员数                                  |
| `users_updated`     | `INTEGER`         | 否   | 0                    | 信息或部门有变化的人员数                    |
| `users_deactivated` | `INTEGER`         | 否   | 0                    | 改为不可登录的人员数                        |
| `error`             | `VARCHAR(500)`    | 是   | —                    | 失败原因；失败时不停用任何人员              |
| `started_at`        | `DATETIME(6)`     | 否   | —                    | 开始时间，UTC                               |
| `finished_at`       | `DATETIME(6)`     | 是   | —                    | 结束时间，UTC                               |
| `created_at`        | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录创建时间，UTC                       |
| `updated_at`        | `DATETIME(6)`     | 否   | CURRENT_TIMESTAMP(6) | 本地记录最后更新时间，UTC；由 DAO 更新      |

**关联与约束**

- 主键：`id`。

<a id="identity_audit"></a>

### identity_audit｜身份与权限审计

身份与权限审计记录，只追加

| 字段         | MySQL 类型        | 可空 | 默认 | 中文含义                                                                                              |
| ------------ | ----------------- | ---- | ---- | ----------------------------------------------------------------------------------------------------- |
| `id`         | `BIGINT UNSIGNED` | 否   | 自增 | 审计主键                                                                                              |
| `actor`      | `VARCHAR(200)`    | 否   | —    | 操作者；登录失败时为飞书 user_id 或 anonymous                                                         |
| `action`     | `VARCHAR(40)`     | 否   | —    | login 登录成功；login_failed 登录失败；scope 同步范围；department_roles 部门角色；user_roles 个人角色 |
| `target`     | `VARCHAR(200)`    | 是   | —    | 操作对象，例如部门或人员本地 ID                                                                       |
| `detail`     | `JSON`            | 是   | —    | 变更前后或失败原因                                                                                    |
| `created_at` | `DATETIME(6)`     | 否   | —    | 发生时间，UTC                                                                                         |

**关联与约束**

- 主键：`id`。
- 查询索引 `ix_identity_audit_created`：`(created_at)`。

### identity_directory_previews｜飞书组织预览

0035 新增，归属 identity；只保存授权管理员本次读取的必要字段。预览十分钟有效，下次创建时清理过期记录。

| 字段 | 类型 | 含义 |
| --- | --- | --- |
| `id` | VARCHAR(64)，主键 | 随机预览标识 |
| `actor` | VARCHAR(200)，非空 | 预览所属认证管理员 |
| `version` | VARCHAR(64)，非空 | 读取前人员、范围与角色的摘要 |
| `payload` | JSON，非空 | 部门及成员不可变快照，不含令牌、手机号、邮箱 |
| `expires_at` | DATETIME(6)，非空 | UTC 过期时间 |
| `result` | JSON，可空 | 确认范围与返回结果，用于重复提交幂等 |
| `created_at`、`updated_at` | DATETIME(6)，非空 | 创建与更新 UTC 时间 |

### identity_user_sync_scopes｜个人同步范围

0035 新增，归属 identity。与整部门及全部下级范围取并集；以稳定用户 ID 跟踪人员，不随新增同事扩大。

| 字段 | 类型 | 含义 |
| --- | --- | --- |
| `user_id` | VARCHAR(64)，主键 | 单独选择的飞书 user_id，非本地人员主键 |
| `created_by` | VARCHAR(200)，非空 | 设置范围的认证管理员 |
| `created_at`、`updated_at` | DATETIME(6)，非空 | 创建与更新 UTC 时间 |


## 回写准备（0036）

只读准备任务与不可变方案；未实现 NS 写操作。

### writeback_tasks｜发票回写准备任务，不执行 NS 写操作

| 字段 | 类型 | 可空 | 说明 |
| --- | --- | --- | --- |
| id | BIGINT | 否 | 回写任务主键 |
| task_no | VARCHAR(40) | 否 | 唯一任务编号 |
| business_line | VARCHAR(20) | 否 | 审核入队时冻结的业务归属，默认 trade；首期只生成外贸，保留原快照与指纹 |
| invoice_id | BIGINT | 否 | 发票逻辑引用 |
| fingerprint | VARCHAR(64) | 否 | 审核快照摘要 |
| ns_account | VARCHAR(100) | 否 | 目标账套 |
| vendor_id | VARCHAR(20) | 否 | 供应商内部编号 |
| vendor_name | VARCHAR(255) | 否 | 供应商名称 |
| invoice_no | VARCHAR(100) | 否 | 发票号码 |
| amount | NUMERIC(18, 2) | 否 | 整票含税金额 |
| state | VARCHAR(32) | 否 | 准备任务状态 |
| reason | VARCHAR(500) | 否 | 当前状态原因 |
| historical | BOOLEAN | 否 | 是否历史扫描入队 |
| snapshot | JSON | 否 | 不可变审核快照 |
| candidates | JSON | 是 | 最近完整候选查询结果 |
| revision | INTEGER | 否 | 乐观并发版本 |
| current_plan_id | BIGINT | 是 | 当前目标方案逻辑引用 |
| lease_token | VARCHAR(36) | 是 | 只读查询租约标识 |
| lease_until | DATETIME | 是 | 只读查询租约到期时间 |
| next_query_at | DATETIME | 是 | 下次只读查询时间 |
| queried_at | DATETIME | 是 | 最近完成查询时间 |
| created_at | DATETIME | 否 | 本地记录创建时间，UTC |
| updated_at | DATETIME | 否 | 本地记录最后更新时间，UTC；由 DAO 更新 |

### writeback_invoice_guards｜同一发票当前准备任务

| 字段 | 类型 | 可空 | 说明 |
| --- | --- | --- | --- |
| id | BIGINT | 否 | 整票指针主键 |
| invoice_id | BIGINT | 否 | 唯一发票逻辑引用 |
| task_id | BIGINT | 否 | 当前任务 |
| created_at | DATETIME | 否 | 本地记录创建时间，UTC |
| updated_at | DATETIME | 否 | 本地记录最后更新时间，UTC；由 DAO 更新 |

### writeback_plans｜仅追加的账单分配方案

| 字段 | 类型 | 可空 | 说明 |
| --- | --- | --- | --- |
| id | BIGINT | 否 | 方案主键 |
| task_id | BIGINT | 否 | 所属准备任务 |
| revision | INTEGER | 否 | 确认时任务版本 |
| request_id | VARCHAR(36) | 否 | 幂等确认请求编号 |
| request_hash | VARCHAR(64) | 否 | 确认正文与操作者摘要 |
| body | JSON | 否 | 不可变目标和候选证据 |
| confirmed_by | VARCHAR(200) | 否 | 确认身份 |
| created_at | DATETIME | 否 | 本地记录创建时间，UTC |
| updated_at | DATETIME | 否 | 本地记录最后更新时间，UTC；由 DAO 更新 |

### writeback_audit｜回写准备审计

| 字段 | 类型 | 可空 | 说明 |
| --- | --- | --- | --- |
| id | BIGINT | 否 | 审计主键 |
| task_id | BIGINT | 否 | 所属任务 |
| action | VARCHAR(40) | 否 | 操作类型 |
| actor | VARCHAR(200) | 否 | 操作身份 |
| detail | JSON | 否 | 审计事实，不含密钥 |
| created_at | DATETIME | 否 | 本地记录创建时间，UTC |
| updated_at | DATETIME | 否 | 本地记录最后更新时间，UTC；由 DAO 更新 |

### writeback_requests｜发票回写的 NS 写入请求

| 字段 | 类型 | 可空 | 说明 |
| --- | --- | --- | --- |
| id | BIGINT | 否 | 写入请求主键 |
| task_id | BIGINT | 否 | 所属回写任务 |
| plan_id | BIGINT | 否 | 对应冻结方案；唯一 |
| request_id | VARCHAR(36) | 否 | 发送 NS 的请求编号；唯一 |
| payload | JSON | 否 | 发送 NS 的冻结正文 |
| preview | JSON | 否 | 逐账单写前、本次与写后累计预览 |
| needs_confirmation | BOOLEAN | 否 | 账单累计与明细不一致，须人工确认预览 |
| confirmed_by | VARCHAR(200) | 是 | 预览确认身份 |
| confirmed_at | DATETIME | 是 | 预览确认时间，UTC |
| state | VARCHAR(32) | 否 | 请求状态：pending / executing / applied / conflict / rejected / partial / unknown |
| result | JSON | 是 | NS 返回结果或人工核实结论 |
| ns_record_id | VARCHAR(20) | 是 | NS 供应商发票记录内部 ID |
| sent_at | DATETIME | 是 | 最近发送时间，UTC |
| finished_at | DATETIME | 是 | 得到最终结果时间，UTC |
| created_at | DATETIME | 否 | 本地记录创建时间，UTC |
| updated_at | DATETIME | 否 | 本地记录最后更新时间，UTC；由 DAO 更新 |

### writeback_target_locks｜回写目标账单持久锁

| 字段 | 类型 | 可空 | 说明 |
| --- | --- | --- | --- |
| id | BIGINT | 否 | 目标锁主键 |
| ns_account | VARCHAR(100) | 否 | 目标账套 |
| bill_id | VARCHAR(20) | 否 | NS 供应商账单内部 ID；与账套组合唯一 |
| request_id | BIGINT | 否 | 持有锁的写入请求 |
| created_at | DATETIME | 否 | 本地记录创建时间，UTC |
| updated_at | DATETIME | 否 | 本地记录最后更新时间，UTC；由 DAO 更新 |

### identity_role_pages｜角色页面访问权限

| 字段 | 类型 | 可空 | 说明 |
| --- | --- | --- | --- |
| id | BIGINT | 否 | 自增主键 |
| role | VARCHAR(40) | 否 | 固定角色代码，唯一；管理员权限不可改 |
| pages | JSON | 否 | 页面代码数组；空数组明确表示无可访问页面 |
| revision | INTEGER | 否 | 编辑版本；未配置时接口使用 0 |
| updated_by | VARCHAR(200) | 否 | 最近保存的认证管理员 |
| created_at | DATETIME(6) | 否 | 创建时间，UTC |
| updated_at | DATETIME(6) | 否 | 更新时间，UTC |

迁移 `0041_identity_role_pages` 新增；角色绑定仍保存在既有 identity 人员、部门角色表。多角色页面取并集，未配置的角色保留升级前页面范围，已保存为空时不能退回默认值。

## 海关回执（0042，2026-11-12）

海关回执按出口报关单号导入，与 NS 报关单（真实报关单号）比对明细行的品名、单位与数量；境外收货人只来自回执。表归 review 所有，`ns_declaration_id` 只存 source 报关单 ID，不建跨模块外键。重新导入内容变化时 `revision` 加 1，旧版本明细保留。

<a id="review_customs_receipts"></a>

### review_customs_receipts｜海关回执报关单头与比对结果

| 字段 | 类型 | 可空 | 说明 |
| --- | --- | --- | --- |
| id | BIGINT | 否 | 海关回执本地主键 |
| declaration_no | VARCHAR(150) | 否 | 海关出口报关单号，即 NS 真实报关单号 |
| revision | INTEGER | 否 | 当前明细版本号；内容变化的重新导入递增 |
| content_sha256 | CHAR(64) | 否 | 当前版本回执内容摘要，相同内容重复导入不换版 |
| export_date | DATE | 是 | 出口日期（海关回执） |
| title_id | VARCHAR(32) | 是 | 导入批次选定的柠檬云账套编号；0059 新增，历史不推断归属 |
| title_name | VARCHAR(255) | 是 | 提交时经后端核实的抬头名称快照；0059 新增 |
| consignee | VARCHAR(500) | 是 | 境外收货人（仅来自海关回执；回执为空时为 NULL） |
| file_name | VARCHAR(255) | 否 | 当前版本来源文件名 |
| imported_by | VARCHAR(190) | 否 | 当前版本导入人（认证身份） |
| imported_at | DATETIME | 否 | 当前版本导入时间，UTC |
| ns_declaration_id | BIGINT | 是 | 匹配到的 NS 报关单本地 ID（source_customs_declarations.id，跨模块不建外键） |
| match_status | VARCHAR(24) | 否 | 比对结果：matched 一致；split_matched 拆行/合并后一致；different 有差异；ns_missing 未找到 NS 报关单；ns_duplicate NS 有多张同号报关单 |
| match_result | JSON | 是 | 比对明细（分组、NS 报关行快照与差异说明），用于展示 |
| matched_at | DATETIME | 否 | 最近一次比对时间，UTC |
| quantity_mismatch | BOOLEAN | 否 | 比对含数量不一致的分组（含 NS 报关数量缺失）；默认 0（0056） |
| unit_mismatch | BOOLEAN | 否 | 比对含同品名单位不一致的分组；默认 0（0056） |
| total_mismatch | BOOLEAN | 否 | 比对含一对一行数量一致但总价不同的分组；默认 0（0056） |
| line_missing | BOOLEAN | 否 | 比对含单边缺行的分组（NS 无对应行或海关无对应项）；默认 0（0056） |
| created_at | DATETIME | 否 | 本地记录创建时间，UTC |
| updated_at | DATETIME | 否 | 本地记录最后更新时间，UTC；由 DAO 更新 |

- 唯一约束 `uq_review_customs_receipt_no`：`(declaration_no)`。
- 查询索引 `ix_review_customs_receipt_title`：`(title_id)`；导入已属其他抬头的同号回执时整份拒绝。
- 四个差异标记由比对结果派生（`customs_match_policy.difference_kinds`），可随时重算；一张回执可同时有多个标记。

<a id="review_customs_receipt_lines"></a>

### review_customs_receipt_lines｜海关回执报关明细，按版本保留

| 字段 | 类型 | 可空 | 说明 |
| --- | --- | --- | --- |
| id | BIGINT | 否 | 海关回执明细本地主键 |
| receipt_id | BIGINT | 否 | 所属海关回执，指向 review_customs_receipts.id |
| revision | INTEGER | 否 | 所属回执版本号 |
| item_no | VARCHAR(20) | 否 | 项号（两位数字文本） |
| source_row | INTEGER | 否 | 来源文件中的行号，便于核对 |
| hs_code | VARCHAR(20) | 是 | 商品代码 |
| name | VARCHAR(500) | 否 | 海关商品名称 |
| specification | VARCHAR(500) | 是 | 规格型号 |
| contract_no | VARCHAR(100) | 是 | 出口合同号 |
| tax_type | VARCHAR(40) | 是 | 征免类型，如征税、退税 |
| check_status | VARCHAR(40) | 是 | 数据检查状态 |
| deal_unit | VARCHAR(50) | 否 | 成交单位，与 NS 报关单位比较 |
| deal_quantity | DECIMAL(26, 8) | 否 | 成交数量，与 deal_unit 配套 |
| currency | VARCHAR(20) | 是 | 成交币制 |
| deal_total | DECIMAL(24, 6) | 是 | 成交总价，与 currency 配套 |
| usd_fob | DECIMAL(24, 6) | 是 | 美元离岸价 |
| legal_unit | VARCHAR(50) | 是 | 法定单位，仅展示不参与比对 |
| legal_quantity | DECIMAL(26, 8) | 是 | 法定数量，与 legal_unit 配套，仅展示 |
| customs_doc | VARCHAR(20) | 是 | 关单信息，如存在、不存在 |
| usage_flag | VARCHAR(20) | 是 | 使用标志，如未使用 |
| created_at | DATETIME | 否 | 本地记录创建时间，UTC |
| updated_at | DATETIME | 否 | 本地记录最后更新时间，UTC；由 DAO 更新 |

- 唯一约束 `uq_review_customs_receipt_line`：`(receipt_id, revision, item_no)`。


## 海关审核与双审核放行（0044，2026-11-13）

### review_ecommerce_finance_approvals｜电商财务审核不可变记录

迁移 `0088_review_ecommerce_finance`。财务审核绑定唯一海关版本。历史单审不自动补记录，财务人员补审后按实际审核人和时间新增。

| 字段 | MySQL 类型 | 可空 | 说明 |
| --- | --- | --- | --- |
| customs_approval_id | BIGINT UNSIGNED | 否 | 主键，外键指向 review_customs_approvals.id |
| purchase_sha256 | CHAR(64) | 否 | 海关审核 ID、物流版本与整单采购来源摘要 |
| approved_by | VARCHAR(190) | 否 | 财务审核人认证身份 |
| approved_at | DATETIME(6) | 否 | 财务审核时间，UTC |
| note | VARCHAR(300) | 是 | 审核说明 |
| created_at | DATETIME(6) | 否 | 本地记录创建时间，UTC |
| updated_at | DATETIME(6) | 否 | 本地记录最后更新时间，UTC |

### review_customs_approvals｜海关审核不可变版本

| 字段 | 类型 | 可空 | 说明 |
| --- | --- | --- | --- |
| id | BIGINT | 否 | 本地自增主键 |
| receipt_id | BIGINT | 否 | 海关回执 ID，本模块外键 |
| receipt_revision | INTEGER | 否 | 审核时回执版本 |
| receipt_sha256 | CHAR(64) | 否 | 审核时回执内容摘要 |
| customs_declaration_id | BIGINT | 否 | source 报关单 ID，跨模块不建外键 |
| source_sha256 | CHAR(64) | 否 | 审核时 NS 来源摘要 |
| method | VARCHAR(20) | 否 | auto 自动审核；manual 人工审核 |
| approved_by | VARCHAR(190) | 否 | 审核人认证身份 |
| approved_at | DATETIME(6) | 否 | 审核通过时间，UTC |
| note | VARCHAR(300) | 是 | 人工审核说明，差异单必填 |
| created_at / updated_at | DATETIME(6) | 否 | 本地创建与更新时间，UTC |

唯一约束 `(receipt_id, receipt_revision, customs_declaration_id, source_sha256)`；旧审核不覆盖、不删除。

### review_records 新增放行依据字段

| 字段 | 类型 | 可空 | 说明 |
| --- | --- | --- | --- |
| customs_approval_id | BIGINT UNSIGNED | 是 | 双审核放行采用的海关审核 ID，逻辑指向 review_customs_approvals.id；空表示尚未放行，只设置一次 |

放行依据与最后一项审核、任务生成、匹配重算在同一账本事务中提交；新增一张审核表和上述一个可空字段，不回填历史任务。


## 供应商人员关联与归属（0043，2026-11-13）

仅新增一张历史表；任务负责人快照及交接记录复用既有 `task_events.details.owner`，不新增表或字段。

### task_supplier_owners｜供应商采购分工历史

外贸按供应商维护负责人，电商可维护供应商默认分工及采购抬头的独立分工。0090 起更换或取消采购抬头以新增版本记录，保留原人员及日期供追溯。历史 `company_id` 原值保留，新记录使用 `purchase_title`。分工查询索引为 `supplier_id, purchase_title, effective_date, id`。

| 字段 | 类型 | 可空 | 说明 |
| --- | --- | --- | --- |
| id | BIGINT UNSIGNED | 否 | 记录主键，同时用于并发版本校验 |
| supplier_id | BIGINT UNSIGNED | 否 | source 供应商本地主键，跨模块不建外键 |
| company_id | BIGINT UNSIGNED | 是 | 历史采购公司 ID，新记录为空 |
| purchase_title | VARCHAR(120) | 是 | 电商采购抬头全称，空为供应商默认分工 |
| enabled | TINYINT(1) | 否 | 1 为负责人分工版本，0 为取消该抬头分工的版本 |
| member_id | BIGINT UNSIGNED | 否 | identity 人员本地主键，跨模块不建外键 |
| member_name | VARCHAR(200) | 否 | 人员姓名快照，保留历史显示 |
| effective_date | DATE | 否 | 人员分工生效日期，北京时间；同日取较新记录 |
| reason | VARCHAR(300) | 否 | 新增或调整原因 |
| actor | VARCHAR(200) | 否 | 来自认证身份的操作者 |
| created_at | DATETIME(6) | 否 | 记录保存时间，UTC；历史只追加 |

### settlement_batches｜结汇批次

一笔回款一个批次。香港中转（贸易国为香港）：香港到账建批次 → 资料已出 → 汇回境内对平后已结汇，批次与汇回一一对应；直接收汇（贸易国为真实客户国家）：境内到账（NS 已核销）对平后已结汇。差额只认手续费：到账金额 + 手续费 = 报关合计才通过。

| 字段 | 类型 | 可空 | 说明 |
| --- | --- | --- | --- |
| id | BIGINT | 否 | 本地自增主键 |
| batch_no | VARCHAR(40) | 是 | 批次号 SB+日期-主键，插入后生成；唯一 |
| request_id | VARCHAR(64) | 否 | 创建请求幂等号；唯一 |
| route | VARCHAR(20) | 否 | hk_transit 香港中转；direct 直接收汇 |
| status | VARCHAR(20) | 否 | collected 已收款；documents_ready 资料已出（仅香港中转）；settled 已结汇；cancelled 已作废 |
| consignee | VARCHAR(500) | 否 | 境外收货人，批次内一致 |
| currency | VARCHAR(20) | 否 | 币种，批次内一致 |
| declared_total | DECIMAL(24,6) | 否 | 报关成交总价合计（建批次时冻结） |
| payer / receiving_account | VARCHAR | 是 | 付款方、收款账户 |
| received_on / received_amount / received_fee / received_reference | DATE / DECIMAL / DECIMAL / VARCHAR | 否/否/否/是 | 到账日期、到账金额、到账手续费、凭证号 |
| remitted_on / remitted_amount / remitted_fee / remitted_reference | DATE / DECIMAL / DECIMAL / VARCHAR | 是 | 香港汇回境内的日期、金额、手续费、流水号（仅香港中转） |
| note | VARCHAR(500) | 是 | 经办说明 |
| created_by | VARCHAR(190) | 否 | 创建人认证身份 |
| documents_ready_by / documents_ready_at | VARCHAR(190) / DATETIME(6) | 是 | 确认资料已出的操作人与时间 |
| settled_by / settled_at | VARCHAR(190) / DATETIME(6) | 是 | 确认已结汇的操作人与时间 |
| cancelled_by / cancelled_at / cancel_reason | VARCHAR / DATETIME(6) / VARCHAR(300) | 是 | 作废人、时间与原因 |
| created_at / updated_at | DATETIME(6) | 否 | 本地创建与更新时间，UTC |

### settlement_batch_items｜结汇批次明细

| 字段 | 类型 | 可空 | 说明 |
| --- | --- | --- | --- |
| id | BIGINT | 否 | 本地自增主键 |
| batch_id | BIGINT | 否 | 所属批次，本模块外键 |
| declaration_no | VARCHAR(150) | 否 | 真实报关单号 |
| active_declaration_no | VARCHAR(150) | 是 | 有效占用；批次作废后置空。唯一约束保证同一报关单只在一个有效批次中 |
| record_no | VARCHAR(150) | 是 | NS CD 编号（展示） |
| receipt_id / receipt_revision | BIGINT / INTEGER | 是 | 海关回执 ID 与版本，跨模块不建外键 |
| sales_orders | VARCHAR(500) | 是 | 出口合同号 / 销售订单号 |
| consignee | VARCHAR(500) | 否 | 境外收货人 |
| export_date | DATE | 是 | 出口日期 |
| currency | VARCHAR(20) | 否 | 成交币制 |
| declared_amount | DECIMAL(24,6) | 否 | 建批次时冻结的成交总价合计 |
| created_at / updated_at | DATETIME(6) | 否 | 本地创建与更新时间，UTC |

### settlement_bills｜结汇批次提单

文件本体保存在结汇资料目录（`SETTLEMENT_DOCUMENT_ROOT`），本表只记录文件标识与字段。移除为软删除。当前支持香港批次、直接收汇单票或资料组三种来源，三者恰有一个非空；保留历史单票资料。

| 字段                                | 类型                       | 可空 | 说明                                             |
| ----------------------------------- | -------------------------- | ---- | ------------------------------------------------ |
| id                                  | BIGINT                     | 否   | 本地自增主键                                     |
| batch_id                            | BIGINT UNSIGNED            | 是   | 所属批次，指向 settlement_batches.id；三种来源之一 |
| direct_declaration_no               | VARCHAR(150)               | 是   | 历史单票直接收汇报关号；与批次、资料组三选一 |
| document_group_id                   | BIGINT UNSIGNED            | 是   | 所属直接收汇资料组，指向 settlement_document_groups.id；与批次、单票三选一 |
| file_id / file_name                 | VARCHAR(36) / VARCHAR(255) | 否   | 资料目录中的文件标识（UUID）与上传时的原文件名   |
| sha256 / size_bytes                 | CHAR(64) / INTEGER         | 否   | 文件校验值与大小；同一批次内按校验值拒绝重复上传 |
| bl_no                               | VARCHAR(100)               | 是   | 提单号，解析得到或人工填写                       |
| port_of_loading / port_of_discharge | VARCHAR(200)               | 是   | 装运口岸、目的口岸（英文，取自提单）             |
| on_board_date                       | DATE                       | 是   | 装船日期                                         |
| declaration_nos                     | JSON                       | 否   | 该提单对应的报关单号列表，须属于本批次           |
| parse_note                          | VARCHAR(500)               | 是   | 自动解析说明，如未识别的字段                     |
| uploaded_by / uploaded_at           | VARCHAR(190) / DATETIME(6) | 否   | 上传人与时间                                     |
| confirmed_by                        | VARCHAR(190)               | 是   | 最近一次人工修改字段的操作人                     |
| removed_by / removed_at             | VARCHAR(190) / DATETIME(6) | 是   | 移除人与时间；非空表示已移除                     |
| created_at / updated_at             | DATETIME(6)                | 否   | 本地创建与更新时间，UTC                          |

### settlement_contracts｜结汇批次销售合同

平台按模板生成的销售合同 PDF。支持香港批次、直接收汇单票或资料组三种来源，三者恰有一个非空。批次内按出口合同号唯一，单票按报关号与合同号唯一；资料组按资料组 ID 与 document_key 唯一，以区分同号但不同申报抬头的合同。历史资料保留。

| 字段                                  | 类型                             | 可空 | 说明                                                             |
| ------------------------------------- | -------------------------------- | ---- | ---------------------------------------------------------------- |
| id                                    | BIGINT                           | 否   | 本地自增主键                                                     |
| batch_id                              | BIGINT UNSIGNED                  | 是   | 所属批次，指向 settlement_batches.id；三种来源之一；与 contract_no 联合唯一 |
| direct_declaration_no                 | VARCHAR(150)                     | 是   | 历史单票直接收汇报关号；与批次、资料组三选一；与 contract_no 联合唯一 |
| document_group_id                     | BIGINT UNSIGNED                  | 是   | 所属直接收汇资料组，指向 settlement_document_groups.id；与批次、单票三选一 |
| document_key                          | VARCHAR(64)                      | 是   | 组内申报抬头与出口合同号的稳定标识；与 document_group_id 联合唯一 |
| contract_no                           | VARCHAR(100)                     | 否   | 合同编号，即海关回执的出口合同号                                 |
| contract_date                         | DATE                             | 否   | 签订日期：最早出口日期往前推 `SETTLEMENT_CONTRACT_LEAD_DAYS` 天  |
| declaration_nos                       | JSON                             | 否   | 该合同覆盖的报关单号列表                                         |
| buyer_party_id / seller_party_id      | BIGINT                           | 否   | 买方、卖方抬头，指向 settlement_parties.id                       |
| trade_term                            | VARCHAR(20)                      | 否   | 成交方式，如 FOB                                                 |
| payment_terms_cn / payment_terms_en   | VARCHAR(300)                     | 否   | 付款条件（中、英文）                                             |
| port_of_loading / port_of_destination | VARCHAR(200)                     | 否   | 装运口岸、目的口岸，取自提单                                     |
| currency / amount                     | VARCHAR(20) / DECIMAL(24,6)      | 否   | 币种与合同金额（该合同号下海关回执成交总价合计）                 |
| source_digest                         | CHAR(64)                         | 否   | 生成时输入内容摘要；明细、口岸、抬头、印章、条款变化后须重新生成 |
| file_id / sha256 / size_bytes         | VARCHAR(36) / CHAR(64) / INTEGER | 否   | PDF 文件标识、校验值与大小                                       |
| stamp_note                            | VARCHAR(200)                     | 是   | 未盖章的一方说明；双方均已盖章为空                               |
| generated_by / generated_at           | VARCHAR(190) / DATETIME(6)       | 否   | 生成人与时间                                                     |
| created_at / updated_at               | DATETIME(6)                      | 否   | 本地创建与更新时间，UTC                                          |

### settlement_parties｜销售合同抬头

| 字段                                           | 类型                                 | 可空    | 说明                                          |
| ---------------------------------------------- | ------------------------------------ | ------- | --------------------------------------------- |
| id                                             | BIGINT                               | 否      | 本地自增主键                                  |
| name                                           | VARCHAR(300)                         | 否      | 匹配用名称；买方须与海关回执境外收货人一致    |
| name_key                                       | VARCHAR(300)                         | 否      | 名称规范化键，唯一                            |
| name_cn / name_en                              | VARCHAR(255)                         | 是 / 否 | 合同上的中、英文名称                          |
| address_cn / address_en                        | VARCHAR(500)                         | 是 / 否 | 中、英文地址                                  |
| phone                                          | VARCHAR(100)                         | 是      | 电话                                          |
| stamp_file_id / stamp_sha256 / stamp_extension | VARCHAR(36) / CHAR(64) / VARCHAR(10) | 是      | 印章图片文件标识、校验值与扩展名（png / jpg） |
| updated_by                                     | VARCHAR(190)                         | 否      | 最近维护人                                    |
| created_at / updated_at                        | DATETIME(6)                          | 否      | 本地创建与更新时间，UTC                       |

### settlement_bank_receipts｜银行收汇明细

迁移 `0047_settlement_bank_receipts` 创建银行收汇表，`0048_settlement_receipt_import` 增加交易时间和导入去重摘要。直接收汇明细按 `customer_key` 把收汇归到境外收货人；`payer_key` 与 `customer_key` 不同即三方代付，只作标记。

| 字段                                  | 类型                        | 可空    | 说明                                                             |
| ------------------------------------- | --------------------------- | ------- | ---------------------------------------------------------------- |
| id                                    | BIGINT                      | 否      | 本地自增主键                                                     |
| receipt_date                          | DATE                        | 否      | 取导入表「交易日期」，不另推算银行入账日                          |
| receipt_time                          | TIME                        | 是      | 银行交易时间                                                     |
| receiving_company / receiving_account | VARCHAR(200)                | 否 / 是 | 收汇抬头（我方收款主体，如上海毅鑫）与收款账户                   |
| payer_name / payer_key                | VARCHAR(500)                | 否      | 付款人户名原文及其规范化名称                                     |
| customer_name / customer_key          | VARCHAR(500)                | 否      | 实际客户（境外收货人，取导入表格）及其规范化名称，用于归属收货人 |
| currency / amount                     | VARCHAR(20) / DECIMAL(24,6) | 否      | 取「交易货币」三字母大写代码与「交易金额」；按原币种记账，不换汇 |
| reference                             | VARCHAR(200)                | 是      | 银行流水号，源表未提供时为空                                     |
| source_file / source_row              | VARCHAR(255) / INTEGER      | 是      | 导入来源文件名与行号                                             |
| import_key                            | CHAR(64)                    | 是      | 导入去重摘要，有值时唯一                                         |
| imported_by / imported_at             | VARCHAR(190) / DATETIME(6)  | 否      | 导入人（认证身份）与导入时间，UTC                                |
| created_at / updated_at               | DATETIME(6)                 | 否      | 本地创建与更新时间，UTC                                          |

### settlement_direct_allocations｜直接收汇历史分配

已退役的逐笔匹配表，由迁移 `0049_settlement_direct_allocations` 保留在库中。应用不读写此表。


### settlement_document_groups｜直接收汇资料组

`0051_settlement_document_groups` 新增，`0052_settlement_group_comments` 补中文备注。同一境外收货人、同币种可跨 NS 申报抬头组织提单与销售合同，不登记收款。

| 字段 | 类型 | 可空 | 说明 |
| --- | --- | --- | --- |
| id | BIGINT | 否 | 自增主键 |
| group_no | VARCHAR(40) | 否 | 自动资料组编号，唯一 |
| request_id | VARCHAR(36) | 否 | UUID 幂等请求，唯一 |
| consignee / currency | VARCHAR(200) / VARCHAR(10) | 否 | 创建时客户与币种，当前依据变化时阻止生成资料 |
| created_by | VARCHAR(190) | 否 | 认证创建人 |
| created_at / updated_at | DATETIME(6) | 否 | UTC 创建及更新时间 |

### settlement_document_group_items｜直接收汇资料组成员

| 字段 | 类型 | 可空 | 说明 |
| --- | --- | --- | --- |
| id | BIGINT | 否 | 自增主键 |
| group_id | BIGINT | 否 | 本模块外键，所属资料组 |
| declaration_no | VARCHAR(150) | 否 | 报关单号，唯一，一票只能属于一组 |
| created_at | DATETIME(6) | 否 | UTC 归组时间 |

资料归属增量：`settlement_bills`、`settlement_contracts` 的 `batch_id` 已允许为空；`direct_declaration_no VARCHAR(150)` 表示旧单票资料，`document_group_id BIGINT` 表示直接资料组，与批次归属三选一。`settlement_contracts.document_key VARCHAR(64)` 为资料组内“申报抬头＋出口合同号”的稳定摘要，与组 ID 联合唯一；原 `contract_no` 保持来源编号。历史单票和香港资料不会自动改归属，手动建组时保留所选单票的已有资料。


资料组后继字段（`0053_settlement_group_merge`，补充 `settlement_document_groups`）：

| 字段 | 类型 | 可空 | 说明 |
| --- | --- | --- | --- |
| initial_declaration_nos | JSON | 是 | 创建时成员快照，旧组首次合并时补齐，不丢失原始范围 |
| merged_into_id | BIGINT | 是 | 后继资料组，本模块自引用外键；非空的旧组不再参与当前列表 |
| merged_at / merged_by | DATETIME(6) / VARCHAR(190) | 是 | UTC 合并时间和认证操作人 |
| basis_history | JSON | 是 | 0055：人工确认来源更新的前后依据、成员回执版本、UTC 时间和认证操作者；已有历史时拒绝降级 |


### sync_lemon_accounts｜本地柠檬云账套抬头目录（0060）

所属模块 sync。人工确认的公司抬头供回执选择使用，不授予上游访问权限，不修改历史回执归属。

| 字段 | 类型 | 可空 | 说明 |
| --- | --- | --- | --- |
| id | BIGINT UNSIGNED | 否 | 自增主键 |
| scope_key | VARCHAR(64) | 否 | 沿用系统共享绑定的作用域摘要，与 asid 联合唯一 |
| asid | VARCHAR(32) | 否 | 柠檬云账套编号 |
| name | VARCHAR(255) | 否 | 人工确认的公司抬头全称 |
| edition | VARCHAR(20) | 否 | professional 专业版或 free 免费版，CHECK 约束 |
| imported_by | VARCHAR(190) | 否 | 最近实际更新该记录的人工导入来源或身份 |
| created_at / updated_at | DATETIME(6) | 否 | UTC 创建与更新时间；相同内容重复导入不更新时间 |

### settlement_hk_slips｜香港到账水单原件（0054）

香港到账人工登记的可选银行水单原件，不存识别字段；所属模块为 settlement。

| 字段 | 类型 | 可空 | 说明 |
| --- | --- | --- | --- |
| batch_id | BIGINT | 否 | 主键，本模块 settlement_batches 外键，一批次一份水单 |
| file_name | VARCHAR(255) | 否 | 银行水单原文件名 |
| file_id | VARCHAR(36) | 否 | 服务端生成的 PDF 存储标识 |
| sha256 | VARCHAR(64) | 否 | 原件完整性校验摘要 |
| uploaded_by | VARCHAR(190) | 否 | 来自认证身份的登记人 |
| created_at / updated_at | DATETIME(6) | 否 | UTC 创建与更新时间 |


### sync_logistics_jobs｜物流当前资料完整拉取作业

迁移：`0061_sync_logistics`（sync）或 `0062_source_logistics`（source）；本地定义不代表目标库已升级。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `protocol` | `VARCHAR(32)` | 接口代际：returns-v1 旧回传；customs-final-v2 两表最终版 |
| `id` | `BIGINT` | 作业主键 |
| `scope_key` | `VARCHAR(64)` | 物流基础域名摘要，隔离环境 |
| `request_id` | `VARCHAR(36)` | 幂等请求编号 |
| `owner` | `VARCHAR(190)` | 发起管理员身份 |
| `container_no` | `VARCHAR(190)` | 柜号，空为当前全部资料 |
| `start_date` / `end_date` | `VARCHAR(10)` | 实际装柜日期起止，含当天；均为空表示不限日期。迁移 `0078` 新增 |
| `page_limit` | `INTEGER` | 每页资料份数上限；旧回传历史按分组扫描 |
| `trigger_type` | `VARCHAR(20)` | manual 手动或 schedule 定时 |
| `phase` | `VARCHAR(20)` | 作业状态：queued/running/completed/failed |
| `cursor` | `VARCHAR(4096)` | 本轮下一页游标，不是增量水位 |
| `page_count` | `INTEGER` | 已暂存页数 |
| `read_count` | `INTEGER` | 已读取资料份数 |
| `result` | `JSON` | 来源对账统计，不含商品明细 |
| `error` | `VARCHAR(500)` | 安全中文失败原因 |
| `finished_at` | `DATETIME` | 结束时间，UTC |
| `created_at` | `DATETIME` | 本地记录创建时间，UTC |
| `updated_at` | `DATETIME` | 本地记录最后更新时间，UTC；由 DAO 更新 |


### sync_logistics_pages｜物流分页暂存与请求追踪证据，不代表有效来源

迁移：`0061_sync_logistics`（sync）或 `0062_source_logistics`（source）；本地定义不代表目标库已升级。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `id` | `BIGINT` | 暂存分页主键 |
| `job_id` | `BIGINT` | 所属作业 |
| `page_no` | `INTEGER` | 从零开始的页号 |
| `cursor_sha256` | `VARCHAR(64)` | 请求游标摘要，用于检测循环 |
| `payload` | `JSON` | 校验后的完整上游响应，保留字符串金额 |
| `created_at` | `DATETIME` | 本地记录创建时间，UTC |
| `updated_at` | `DATETIME` | 本地记录最后更新时间，UTC；由 DAO 更新 |


### sync_logistics_plans｜物流每日检查当前全部 BR 回传资料计划

迁移：`0061_sync_logistics`（sync）或 `0062_source_logistics`（source）；本地定义不代表目标库已升级。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `protocol` | `VARCHAR(32)` | 计划接口代际，旧计划不能自动启用新版 |
| `pause_reason` | `VARCHAR(500)` | 协议切换或权限变化的停用原因 |
| `mapping_confirmation` | `JSON` | 旧来源人工核对的摘要、审核依据、确认人及时间；不自动迁移票据关联 |
| `id` | `BIGINT` | 计划主键 |
| `scope_key` | `VARCHAR(64)` | 物流基础域名摘要 |
| `owner` | `VARCHAR(190)` | 最近保存管理员 |
| `revision` | `INTEGER` | 编辑版本 |
| `enabled` | `BOOLEAN` | 是否启用 |
| `times` | `JSON` | 北京时间 HH:mm 时点列表 |
| `lookback_days` | `INTEGER` | 空为全量扫描（默认），填写时取最近 N 个北京时间自然日。迁移 `0078` 新增 |
| `next_run_at` | `DATETIME` | 下次执行时间，UTC |
| `created_at` | `DATETIME` | 本地记录创建时间，UTC |
| `updated_at` | `DATETIME` | 本地记录最后更新时间，UTC；由 DAO 更新 |


### source_logistics_declarations｜物流最终回传来源当前状态；不参与 NS 采购开票放行

迁移：`0061_sync_logistics`（sync）或 `0062_source_logistics`（source）；本地定义不代表目标库已升级。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `protocol` | `VARCHAR(32)` | 来源接口代际，旧回传与两表最终版分别保存身份 |
| `id` | `BIGINT` | 物流来源主键 |
| `scope_key` | `VARCHAR(64)` | 物流环境摘要 |
| `external_id` | `VARCHAR(190)` | 稳定 declarationId |
| `version_id` | `VARCHAR(190)` | 当前 returnVersionId |
| `content_sha256` | `VARCHAR(64)` | 当前完整快照摘要 |
| `basis_version_id` | `VARCHAR(190)` | 开票口径版本：最近一次开票字段变化时的 returnVersionId，供审核与开票依据核对（迁移 `0095_source_logistics_basis`） |
| `basis_sha256` | `VARCHAR(64)` | 开票口径摘要：最近一次开票字段变化时的快照摘要，其他字段变化时保持不变 |
| `container_no` | `VARCHAR(190)` | 柜号 |
| `declaration_no` | `VARCHAR(190)` | 真实报关号，非唯一 |
| `customs_title` | `VARCHAR(500)` | 上游报关抬头原文，不自动映射本地主体 |
| `is_active` | `BOOLEAN` | 最近成功完整轮次中是否出现 |
| `review_required` | `BOOLEAN` | 版本变化、消失或恢复后需人工复核 |
| `review_reason` | `VARCHAR(300)` | 待复核原因；本期不自动处理已开票来源 |
| `last_job_id` | `BIGINT` | 最近出现的 sync 作业 ID，无跨模块外键 |
| `revision` | `INTEGER` | 本地观察版本 |
| `snapshot` | `JSON` | 当前原始快照；金额数量字符串，不计算开票金额 |
| `created_at` | `DATETIME` | 本地记录创建时间，UTC |
| `updated_at` | `DATETIME` | 本地记录最后更新时间，UTC；由 DAO 更新 |


### source_logistics_declaration_sources｜物流报关项与 PO/箱单行的来源分配；多对一 / 多对多关系

迁移：`0076_source_logistics_declaration_sources`；本地定义不代表目标库已升级。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `id` | `BIGINT` | 本地自增主键 |
| `declaration_id` | `BIGINT` | 物流来源主键 |
| `version_id` | `VARCHAR(190)` | 所属最终版本 ID |
| `line_no` | `VARCHAR(40)` | 报关项序号 rows[].sequence |
| `po_line_id` | `VARCHAR(190)` | 采购 PO 行稳定 ID |
| `packing_line_id` | `VARCHAR(190)` | 箱单行稳定 ID |
| `purchase_order_no` | `VARCHAR(150)` | 供应商采购订单号 |
| `custom_order_no` | `VARCHAR(150)` | 自定义订单号 |
| `supplier` | `VARCHAR(255)` | 供应商名称原文 |
| `sku_code` | `VARCHAR(150)` | 来源行 SKU |
| `tax_included_unit_price` | `DECIMAL(24, 8)` | 含税单价（人民币），不参与报关金额换算 |
| `tax_included_amount` | `DECIMAL(24, 6)` | 该 PO/箱单行全额含税金额，不参与报关金额换算 |
| `quantity` | `DECIMAL(26, 8)` | 该 PO/箱单行总数量 |
| `unit` | `VARCHAR(50)` | 该 PO/箱单行单位 |
| `allocated_quantity` | `DECIMAL(26, 8)` | 实际汇入本报关项的数量 |
| `created_at` | `DATETIME` | 本地记录创建时间，UTC |
| `updated_at` | `DATETIME` | 本地记录最后更新时间，UTC；由 DAO 更新 |


### source_logistics_checks｜物流状态变化与同版复核

迁移 `0084_source_logistics_checks`。每轮每份来源至多一条，保留复核线索，不存商品明细。

| 字段 | 说明 |
| --- | --- |
| `id`、`declaration_id` | 本地主键、物流来源主键 |
| `job_id`、`version_id` | 同步作业 ID、所涉正式版本 ID |
| `kind` | missing 消失、restored 同版恢复、refreshed 同版内容变化 |
| `content_sha256`、`previous_no` | 快照摘要与变化前报关单号，消失时保留上次摘要 |
| `created_at`、`updated_at` | 本地创建和更新时间（UTC） |

### source_logistics_versions｜本地观察到的物流更正、消失和恢复历史，不保证捕获上游中间版本

自 0084 起仅首次出现和正式版本 ID 变化追加完整快照，先前的消失、恢复历史原样保留。同版变化另查 `source_logistics_checks`。

迁移：`0061_sync_logistics`（sync）或 `0062_source_logistics`（source）；本地定义不代表目标库已升级。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `protocol` | `VARCHAR(32)` | 观察版本所属接口代际，保留旧响应历史 |
| `id` | `BIGINT` | 观察版本主键 |
| `declaration_id` | `BIGINT` | 物流来源主键 |
| `revision` | `INTEGER` | 本地观察版本 |
| `version_id` | `VARCHAR(190)` | 上游回传版本 |
| `is_active` | `BOOLEAN` | 该观察版本的有效性 |
| `snapshot` | `JSON` | 完整原文快照；消失时保留上一版本 |
| `job_id` | `BIGINT` | 发现变化的同步作业 ID |
| `created_at` | `DATETIME` | 本地记录创建时间，UTC |
| `updated_at` | `DATETIME` | 本地记录最后更新时间，UTC；由 DAO 更新 |

## 历史表：task_supplier_company_configs（0073 新增，0074 已删除）

0073 曾按业务线＋该线供应商＋采购抬头独立维护通知与开票群（supplier_id＋company_id 唯一），并在 `task_notification_deliveries` 增加 `company_config_id` 与 `group_binding_id` 二选一约束。

0074 将供应商配置收敛为「一条业务线内一供应商一群一负责人」，删除该表与 `company_config_id` 列，投递台账只保留非空的 `group_binding_id`。历史配置不自动归并：升级时若该表仍有数据，迁移会直接拒绝并要求人工归并为供应商级。旧表结构与迁移脚本保留在 Git 历史中，本字段字典不再描述其字段。
