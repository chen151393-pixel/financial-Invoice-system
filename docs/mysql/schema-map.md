# 表与迁移对照

> 本文件由 `npm.cmd run db:map` 根据迁移链离线 MySQL DDL、实体定义和字段字典生成，请勿手工修改；迁移或实体变化后重新生成，`backend/tests/test_schema_map.py` 会检查是否过期。
> “修改”含加列、改列、索引与中文备注；数据回填仅在线执行，不在离线 DDL 中体现。

当前最新迁移：`0098_matching_archive_jobs`；共 98 个迁移、90 张实体表。

## 1. 按模块查表

### source

| 表 | 中文说明 | 新建 | 后续修改 | 字段字典 |
| --- | --- | --- | --- | --- |
| `source_companies` | 采购公司（NS 子公司），与发票购买方比对 | `0001` | `0010` | [查看](current-data-dictionary.md#source_companies) |
| `source_contract_stamps` | 采购合同印章配置 | `0082` | — | [查看](current-data-dictionary.md#source_contract_stamps采购合同印章配置) |
| `source_customs_declarations` | 报关单 | `0001` | `0010`、`0027` | [查看](current-data-dictionary.md#source_customs_declarations) |
| `source_customs_lines` | 报关明细 | `0001` | `0010`、`0034` | [查看](current-data-dictionary.md#source_customs_lines) |
| `source_customs_purchase_links` | 报关单与子采购单的关联，支持多对多与行级 | `0001` | `0010` | [查看](current-data-dictionary.md#source_customs_purchase_links) |
| `source_logistics_checks` | 物流同版变化与撤销复核记录，不重复保存明细 | `0084` | — | [查看](current-data-dictionary.md#source_logistics_checks物流状态变化与同版复核) |
| `source_logistics_declaration_sources` | 物流报关项与 PO/箱单行的来源分配；多对一 / 多对多关系 | `0076` | `0079` | [查看](current-data-dictionary.md#source_logistics_declaration_sources物流报关项与-po箱单行的来源分配多对一--多对多关系) |
| `source_logistics_declarations` | 物流最终回传来源当前状态；不参与 NS 采购开票放行 | `0062` | `0065`、`0068`、`0095` | [查看](current-data-dictionary.md#source_logistics_declarations物流最终回传来源当前状态不参与-ns-采购开票放行) |
| `source_logistics_versions` | 本地观察到的物流更正、消失和恢复历史，不保证捕获上游中间版本 | `0062` | `0068` | [查看](current-data-dictionary.md#source_logistics_versions本地观察到的物流更正消失和恢复历史不保证捕获上游中间版本) |
| `source_parent_order_lines` | 母采购行 | `0001` | `0010` | [查看](current-data-dictionary.md#source_parent_order_lines) |
| `source_parent_orders` | 母采购单 | `0001` | `0004`、`0005`、`0010`、`0093` | [查看](current-data-dictionary.md#source_parent_orders) |
| `source_purchase_order_lines` | 子采购行：开票单元 | `0001` | `0010`、`0038`、`0093` | [查看](current-data-dictionary.md#source_purchase_order_lines) |
| `source_purchase_orders` | 子采购单 | `0001` | `0002`、`0004`、`0005`、`0010`、`0029`、`0075`、`0077` | [查看](current-data-dictionary.md#source_purchase_orders) |
| `source_raw_records` | NS 原始数据；内容变化时追加一行，主表指向最新一行 | `0001` | `0010` | [查看](current-data-dictionary.md#source_raw_records) |
| `source_sales_orders` | 销售单单头（币种、汇率），用于申报幅度与发票价格校验；不参与报关单内容摘要 | `0029` | — | [查看](current-data-dictionary.md#source_sales_orders) |
| `source_suppliers` | 供应商（NS vendor） | `0001` | `0010`、`0066`、`0083` | [查看](current-data-dictionary.md#source_suppliers) |

### review

| 表 | 中文说明 | 新建 | 后续修改 | 字段字典 |
| --- | --- | --- | --- | --- |
| `review_calculation_jobs` | 财务后台计算队列，按账套合并请求并持久重试 | `0032` | — | [查看](current-data-dictionary.md#review_calculation_jobs) |
| `review_customs_approvals` | 海关审核不可变版本 | `0044` | — | [查看](current-data-dictionary.md#review_customs_approvals海关审核不可变版本) |
| `review_customs_import_jobs` | 海关回执异步导入队列及结果 | `0057` | `0059`、`0064` | [查看](current-data-dictionary.md#review_customs_import_jobs海关回执后台导入) |
| `review_customs_receipt_lines` | 海关回执报关明细，按版本保留 | `0042` | — | [查看](current-data-dictionary.md#review_customs_receipt_lines) |
| `review_customs_receipts` | 海关回执报关单头与比对结果 | `0042` | `0056`、`0059`、`0064` | [查看](current-data-dictionary.md#review_customs_receipts) |
| `review_declaration_snapshots` | 财务报关单查询快照，后台计算后原子更新，列表只读取本表 | `0032` | `0094` | [查看](current-data-dictionary.md#review_declaration_snapshots) |
| `review_ecommerce_finance_approvals` | 电商财务审核不可变记录 | `0088` | — | [查看](current-data-dictionary.md#review_ecommerce_finance_approvals电商财务审核不可变记录) |
| `review_lines` | 审核冻结的子采购行范围，不可修改 | `0001` | `0006`、`0011` | [查看](current-data-dictionary.md#review_lines) |
| `review_purchase_bases` | 全局开票依据版本 | `0006` | `0011`、`0081` | [查看](current-data-dictionary.md#review_purchase_bases) |
| `review_records` | 审核记录：一次审核通过一行，不可修改，全部行即审核历史 | `0001` | `0011`、`0044` | [查看](current-data-dictionary.md#review_records) |
| `review_snapshot_suppliers` | 财务查询快照的供应商筛选投影 | `0032` | — | [查看](current-data-dictionary.md#review_snapshot_suppliers) |

### task

| 表 | 中文说明 | 新建 | 后续修改 | 字段字典 |
| --- | --- | --- | --- | --- |
| `task_contract_jobs` | 财务审核提交后的合同自动归档队列，不保存 PDF | `0021` | — | [查看](current-data-dictionary.md#task_contract_jobs) |
| `task_declaration_documents` | 报关资料下载与归档记录（报关单、销售合同、发票），不保存 PDF | `0028` | — | [查看](current-data-dictionary.md#task_declaration_documents) |
| `task_documents` | 子采购合同：只记录共享盘路径 | `0001` | `0012` | [查看](current-data-dictionary.md#task_documents) |
| `task_events` | 任务状态历史，只追加 | `0001` | `0007`、`0012` | [查看](current-data-dictionary.md#task_events) |
| `task_external_groups` | Excel 导入外部群目录，待人工维护供应商关联 | `0017` | `0019`、`0020` | [查看](current-data-dictionary.md#task_external_groups) |
| `task_group_imports` | 外部群导入预览和确认留痕，不保存原始文件 | `0017` | — | [查看](current-data-dictionary.md#task_group_imports) |
| `task_lines` | 任务行：每条子采购行的应开与已收 | `0001` | `0007`、`0012`、`0080` | [查看](current-data-dictionary.md#task_lines) |
| `task_notification_deliveries` | 企微通知执行及恢复证据 | `0022` | `0073`、`0074` | [查看](current-data-dictionary.md#task_notification_deliveries) |
| `task_notification_group_guards` | 同群跨任务发送互斥守卫 | `0022` | — | [查看](current-data-dictionary.md#task_notification_group_guards) |
| `task_notifications` | 供应商开票通知：每次保存一个版本 | `0001` | `0003`、`0012`、`0022` | [查看](current-data-dictionary.md#task_notifications) |
| `task_signed_contracts` | 回签合同上传记录，按子采购单一份，不保存文件正文 | `0028` | `0091`、`0096` | [查看](current-data-dictionary.md#task_signed_contracts) |
| `task_signed_upload_jobs` | 回签合同上传及后台归档队列，仅保存元数据，文件另存持久暂存目录 | `0030` | `0086`、`0097` | [查看](current-data-dictionary.md#task_signed_upload_jobs回签合同上传队列) |
| `task_supplier_company_configs` | （无实体定义，代码不读写；说明见字段字典） | `0073` | `0074` | **缺失** |
| `task_supplier_groups` | 供应商默认企微群 | `0001` | `0012` | [查看](current-data-dictionary.md#task_supplier_groups) |
| `task_supplier_owners` | 供应商采购分工历史，不另建当前关系表 | `0043` | `0074`、`0089`、`0090` | [查看](current-data-dictionary.md#task_supplier_owners供应商采购分工历史) |
| `task_supplier_settings` | 供应商档案人工设置：是否开启供应商通知 | `0026` | — | [查看](current-data-dictionary.md#task_supplier_settings) |
| `task_tasks` | 开票任务：审核通过后按 供应商 × 采购公司 × 币种 分组 | `0001` | `0003`、`0007`、`0012`、`0028`、`0071`、`0080` | [查看](current-data-dictionary.md#task_tasks) |
| `task_wecom_directories` | 企微群目录同步状态与持久队列，每个凭证范围一条 | `0039` | — | [查看](current-data-dictionary.md#task_wecom_directories企微群目录同步) |
| `task_wecom_directory_groups` | 企微群识别快照，与 Excel 导入目录分开保存 | `0039` | — | [查看](current-data-dictionary.md#task_wecom_directory_groups企微群识别快照) |

### invoice

| 表 | 中文说明 | 新建 | 后续修改 | 字段字典 |
| --- | --- | --- | --- | --- |
| `invoice_headers` | 进项发票 | `0001` | `0008`、`0013` | [查看](current-data-dictionary.md#invoice_headers) |
| `invoice_items` | 发票行 | `0001` | `0008`、`0013` | [查看](current-data-dictionary.md#invoice_items) |
| `invoice_raw_records` | 柠檬云原始数据 | `0001` | `0013` | [查看](current-data-dictionary.md#invoice_raw_records) |
| `invoice_versions` | 发票不可变业务版本 | `0008` | `0013` | [查看](current-data-dictionary.md#invoice_versions) |

### matching

| 表 | 中文说明 | 新建 | 后续修改 | 字段字典 |
| --- | --- | --- | --- | --- |
| `matching_allocations` | 发票行与子采购行的比对与分配 | `0001` | `0009`、`0014`、`0092` | [查看](current-data-dictionary.md#matching_allocations) |
| `matching_invoice_archive_jobs` | 进项发票自动下载归档任务 | `0098` | — | [查看](current-data-dictionary.md#matching_invoice_archive_jobs) |
| `matching_invoice_files` | 发票文件归档记录，按发票×报关单一份，不保存文件正文 | `0031` | `0091` | [查看](current-data-dictionary.md#matching_invoice_files) |

### sync

| 表 | 中文说明 | 新建 | 后续修改 | 字段字典 |
| --- | --- | --- | --- | --- |
| `sync_cursors` | （无实体定义，代码不读写；说明见字段字典） | `0001` | `0015` | [查看](current-data-dictionary.md#sync_cursors) |
| `sync_lemon_accounts` | 人工确认的本地账套抬头目录；不授予上游访问权限 | `0060` | — | [查看](current-data-dictionary.md#sync_lemon_accounts本地柠檬云账套抬头目录0060) |
| `sync_lemon_bindings` | 柠檬云已有账号绑定状态，不保存凭据 | `0016` | `0018` | [查看](current-data-dictionary.md#sync_lemon_bindings) |
| `sync_lemon_jobs` | （无实体定义，代码不读写；说明见字段字典） | `0023` | — | [查看](current-data-dictionary.md#sync_lemon_jobs) |
| `sync_lemon_plans` | 柠檬云每日同步计划 | `0023` | — | [查看](current-data-dictionary.md#sync_lemon_plans) |
| `sync_lemon_runs` | 柠檬云拉票记录（手动或后台分片）与结果，不保存令牌 | `0018` | `0023`、`0025` | [查看](current-data-dictionary.md#sync_lemon_runs) |
| `sync_logistics_jobs` | 物流当前资料完整拉取作业 | `0061` | `0067`、`0078` | [查看](current-data-dictionary.md#sync_logistics_jobs物流当前资料完整拉取作业) |
| `sync_logistics_pages` | 物流分页暂存与请求追踪证据，不代表有效来源 | `0061` | — | [查看](current-data-dictionary.md#sync_logistics_pages物流分页暂存与请求追踪证据不代表有效来源) |
| `sync_logistics_plans` | 物流每日检查当前全部 BR 回传资料计划 | `0061` | `0067`、`0078` | [查看](current-data-dictionary.md#sync_logistics_plans物流每日检查当前全部-br-回传资料计划) |
| `sync_ns_plans` | NS 来源（报关单、子采购单）每日定时同步计划 | `0040` | — | [查看](current-data-dictionary.md#sync_ns_plans) |
| `sync_ns_runs` | NS 来源按批后台保存记录与结果，不保存令牌 | `0024` | `0040` | [查看](current-data-dictionary.md#sync_ns_runs) |
| `sync_runs` | 同步运行记录 | `0001` | `0015`、`0023`、`0025`、`0040` | [查看](current-data-dictionary.md#sync_runs) |

### identity

| 表 | 中文说明 | 新建 | 后续修改 | 字段字典 |
| --- | --- | --- | --- | --- |
| `identity_audit` | 身份与权限审计记录，只追加 | `0033` | — | [查看](current-data-dictionary.md#identity_audit) |
| `identity_department_roles` | 部门默认角色：该部门及其下级部门的成员自动获得 | `0033` | — | [查看](current-data-dictionary.md#identity_department_roles) |
| `identity_departments` | 飞书部门副本，用于选择同步范围与配置部门默认角色 | `0033` | — | [查看](current-data-dictionary.md#identity_departments) |
| `identity_directory_previews` | 短期飞书组织预览；有效期十分钟 | `0035` | — | [查看](current-data-dictionary.md#identity_directory_previews飞书组织预览) |
| `identity_login_flows` | 飞书登录流程：state 只能使用一次 | `0033` | — | [查看](current-data-dictionary.md#identity_login_flows) |
| `identity_role_pages` | 角色的页面访问范围，多角色取并集，独立于具体业务操作权限 | `0041` | — | [查看](current-data-dictionary.md#identity_role_pages角色页面访问权限) |
| `identity_sync_runs` | 飞书部门与成员同步记录 | `0033` | — | [查看](current-data-dictionary.md#identity_sync_runs) |
| `identity_sync_scopes` | 成员同步范围：只同步这些部门及其下级部门的成员，范围外的人不能登录 | `0033` | — | [查看](current-data-dictionary.md#identity_sync_scopes) |
| `identity_user_departments` | 人员所属部门，以飞书为准；每次同步整体替换 | `0033` | — | [查看](current-data-dictionary.md#identity_user_departments) |
| `identity_user_roles` | 管理员给个人追加的角色；人员 custom_roles 为是时只按这些角色授权 | `0033` | — | [查看](current-data-dictionary.md#identity_user_roles) |
| `identity_user_sync_scopes` | 个人同步范围，与部门范围取并集 | `0035` | — | [查看](current-data-dictionary.md#identity_user_sync_scopes个人同步范围) |
| `identity_users` | 飞书人员副本：同步范围内的成员，登录时按此校验在职与角色 | `0033` | `0035`、`0069`、`0070`、`0085`、`0087` | [查看](current-data-dictionary.md#identity_users) |

### writeback

| 表 | 中文说明 | 新建 | 后续修改 | 字段字典 |
| --- | --- | --- | --- | --- |
| `writeback_audit` | 回写准备审计 | `0036` | — | [查看](current-data-dictionary.md#writeback_audit回写准备审计) |
| `writeback_invoice_guards` | 同一发票当前准备任务 | `0036` | — | [查看](current-data-dictionary.md#writeback_invoice_guards同一发票当前准备任务) |
| `writeback_plans` | 仅追加的账单分配方案 | `0036` | — | [查看](current-data-dictionary.md#writeback_plans仅追加的账单分配方案) |
| `writeback_requests` | 发票回写的 NS 写入请求 | `0037` | — | [查看](current-data-dictionary.md#writeback_requests发票回写的-ns-写入请求) |
| `writeback_target_locks` | 回写目标账单持久锁 | `0037` | — | [查看](current-data-dictionary.md#writeback_target_locks回写目标账单持久锁) |
| `writeback_tasks` | 发票回写准备任务，不执行 NS 写操作 | `0036` | `0072` | [查看](current-data-dictionary.md#writeback_tasks发票回写准备任务不执行-ns-写操作) |

### settlement

| 表 | 中文说明 | 新建 | 后续修改 | 字段字典 |
| --- | --- | --- | --- | --- |
| `settlement_bank_receipts` | 银行收汇明细及实际客户（境外收货人），按收款主体与币种分别对账 | `0047` | `0048`、`0063` | [查看](current-data-dictionary.md#settlement_bank_receipts银行收汇明细) |
| `settlement_batch_items` | 结汇批次包含的报关单，金额按建批次时的海关回执冻结 | `0045` | — | [查看](current-data-dictionary.md#settlement_batch_items结汇批次明细) |
| `settlement_batches` | 结汇批次：一笔回款及其对应的报关单合计、手续费与汇回记录 | `0045` | — | [查看](current-data-dictionary.md#settlement_batches结汇批次) |
| `settlement_bills` | 结汇批次的提单文件及装运口岸、目的口岸、装船日期 | `0046` | `0050`、`0051`、`0063` | [查看](current-data-dictionary.md#settlement_bills结汇批次提单) |
| `settlement_consignees` | 结汇客户名称归并；香港客户展示由环境配置覆盖 | `0058` | — | [查看](current-data-dictionary.md#settlement_consignees结汇客户唯一名称) |
| `settlement_contracts` | 结汇批次按模板生成的销售合同 PDF 及其生成依据 | `0046` | `0050`、`0051`、`0052`、`0063` | [查看](current-data-dictionary.md#settlement_contracts结汇批次销售合同) |
| `settlement_direct_allocations` | （无实体定义，代码不读写；说明见字段字典） | `0049` | — | [查看](current-data-dictionary.md#settlement_direct_allocations直接收汇历史分配) |
| `settlement_document_group_items` | 直接收汇资料组成员，一张报关单只属于一组 | `0051` | `0052` | [查看](current-data-dictionary.md#settlement_document_group_items直接收汇资料组成员) |
| `settlement_document_groups` | 直接收汇资料组，同收货人同币种，可含不同申报抬头 | `0051` | `0052`、`0053`、`0055` | [查看](current-data-dictionary.md#settlement_document_groups直接收汇资料组) |
| `settlement_hk_slips` | 香港到账银行水单原件，随批次留存不写 NS | `0054` | — | [查看](current-data-dictionary.md#settlement_hk_slips香港到账水单原件0054) |
| `settlement_parties` | 销售合同买卖双方抬头与印章 | `0046` | — | [查看](current-data-dictionary.md#settlement_parties销售合同抬头) |

## 2. 按迁移查表

| 迁移 | 新建表 | 修改表 | 说明 |
| --- | --- | --- | --- |
| [`0001_baseline`](../../backend/migrations/versions/0001_baseline.py) | `invoice_headers`、`invoice_items`、`invoice_raw_records`、`matching_allocations`、`review_lines`、`review_records`、`source_companies`、`source_customs_declarations`、`source_customs_lines`、`source_customs_purchase_links`、`source_parent_order_lines`、`source_parent_orders`、`source_purchase_order_lines`、`source_purchase_orders`、`source_raw_records`、`source_suppliers`、`sync_cursors`、`sync_runs`、`task_documents`、`task_events`、`task_lines`、`task_notifications`、`task_supplier_groups`、`task_tasks` | — | 新表结构基线：一次创建 docs/architecture/database.md 第 4 节的 24 张表。 |
| [`0002_source_purchase_parent_order_no`](../../backend/migrations/versions/0002_source_purchase_parent_order_no.py) | — | `source_purchase_orders` | source：子采购单保存母采购单号。 |
| [`0003_task_review_revision_and_notification_fields`](../../backend/migrations/versions/0003_task_review_revision_and_notification_fields.py) | — | `task_notifications`、`task_tasks` | task：任务记录审核版本；通知记录发送员工与人工登记说明。 |
| [`0004_source_purchase_currency`](../../backend/migrations/versions/0004_source_purchase_currency.py) | — | `source_parent_orders`、`source_purchase_orders` | source：子采购单币种取自母采购单，记录币种来源与待核实原因。 |
| [`0005_source_ledger_versions`](../../backend/migrations/versions/0005_source_ledger_versions.py) | — | `source_parent_orders`、`source_purchase_orders` | source 版本化补强；不删除旧表或 v2 数据。上线后不可回退删除版本证据。 |
| [`0006_review_ledger_versions`](../../backend/migrations/versions/0006_review_ledger_versions.py) | `review_purchase_bases` | `review_lines` | review 版本化补强；不删除旧表或 v2 数据。上线后不可回退删除版本证据。 |
| [`0007_task_ledger_versions`](../../backend/migrations/versions/0007_task_ledger_versions.py) | — | `task_events`、`task_lines`、`task_tasks` | task 版本化补强；不删除旧表或 v2 数据。上线后不可回退删除版本证据。 |
| [`0008_invoice_ledger_versions`](../../backend/migrations/versions/0008_invoice_ledger_versions.py) | `invoice_versions` | `invoice_headers`、`invoice_items` | invoice 版本化补强；不删除旧表或 v2 数据。上线后不可回退删除版本证据。 |
| [`0009_matching_ledger_versions`](../../backend/migrations/versions/0009_matching_ledger_versions.py) | — | `matching_allocations` | matching 版本化补强；不删除旧表或 v2 数据。上线后不可回退删除版本证据。 |
| [`0010_source_comments`](../../backend/migrations/versions/0010_source_comments.py) | — | `source_companies`、`source_customs_declarations`、`source_customs_lines`、`source_customs_purchase_links`、`source_parent_order_lines`、`source_parent_orders`、`source_purchase_order_lines`、`source_purchase_orders`、`source_raw_records`、`source_suppliers` | source：补齐中文表与字段备注；降级仅恢复原备注，不删除业务数据。 |
| [`0011_review_comments`](../../backend/migrations/versions/0011_review_comments.py) | — | `review_lines`、`review_purchase_bases`、`review_records` | review：补齐中文表与字段备注；降级仅恢复原备注，不删除业务数据。 |
| [`0012_task_comments`](../../backend/migrations/versions/0012_task_comments.py) | — | `task_documents`、`task_events`、`task_lines`、`task_notifications`、`task_supplier_groups`、`task_tasks` | task：补齐中文表与字段备注；降级仅恢复原备注，不删除业务数据。 |
| [`0013_invoice_comments`](../../backend/migrations/versions/0013_invoice_comments.py) | — | `invoice_headers`、`invoice_items`、`invoice_raw_records`、`invoice_versions` | invoice：补齐中文表与字段备注；降级仅恢复原备注，不删除业务数据。 |
| [`0014_matching_comments`](../../backend/migrations/versions/0014_matching_comments.py) | — | `matching_allocations` | matching：补齐中文表与字段备注；降级仅恢复原备注，不删除业务数据。 |
| [`0015_sync_comments`](../../backend/migrations/versions/0015_sync_comments.py) | — | `sync_cursors`、`sync_runs` | sync：补齐中文表与字段备注；降级仅恢复原备注，不删除业务数据。 |
| [`0016_sync_lemon_bindings`](../../backend/migrations/versions/0016_sync_lemon_bindings.py) | `sync_lemon_bindings` | — | sync：持久化柠檬云绑定结果；降级拒绝丢弃绑定证据。 |
| [`0017_task_external_groups`](../../backend/migrations/versions/0017_task_external_groups.py) | `task_external_groups`、`task_group_imports` | — | task：外部群目录与导入预览；降级保留人工确认记录。 |
| [`0018_sync_lemon_runs`](../../backend/migrations/versions/0018_sync_lemon_runs.py) | `sync_lemon_runs` | `sync_lemon_bindings` | sync：持久保存账套选择与手动拉票结果；保留运行中记录，不能降级丢弃证据。 |
| [`0019_task_optional_group_time`](../../backend/migrations/versions/0019_task_optional_group_time.py) | — | `task_external_groups` | task：创建时间可缺省；无法降级为必填，以免伪造或丢弃已导入群资料。 |
| [`0020_task_optional_group_count`](../../backend/migrations/versions/0020_task_optional_group_count.py) | — | `task_external_groups` | task：群人数可缺省；无法降级为必填，以免伪造或丢弃已导入群资料。 |
| [`0021_task_contract_jobs`](../../backend/migrations/versions/0021_task_contract_jobs.py) | `task_contract_jobs` | — | task：审核事务登记合同自动归档队列，保留历史任务与合同记录。 |
| [`0022_task_notifications`](../../backend/migrations/versions/0022_task_notifications.py) | `task_notification_deliveries`、`task_notification_group_guards` | `task_notifications` | 企微发送台账与群守卫；发送证据不得通过降级删除。 |
| [`0023_sync_background`](../../backend/migrations/versions/0023_sync_background.py) | `sync_lemon_jobs`、`sync_lemon_plans` | `sync_lemon_runs`、`sync_runs` | 同步计划与持久任务队列。降级会丢弃待核实证据，明确禁止破坏性降级。 |
| [`0024_sync_ns_runs`](../../backend/migrations/versions/0024_sync_ns_runs.py) | `sync_ns_runs` | — | sync：NS 来源按批后台保存的持久请求与结果；保留执行中/待核实记录，不能降级丢弃。 |
| [`0025_sync_merge_lemon_jobs`](../../backend/migrations/versions/0025_sync_merge_lemon_jobs.py) | — | `sync_lemon_runs`、`sync_runs` | sync：柠檬云后台分片并入 sync_lemon_runs，sync_runs 只保留 phase 一个批次状态。 |
| [`0026_task_supplier_settings`](../../backend/migrations/versions/0026_task_supplier_settings.py) | `task_supplier_settings` | — | task：供应商档案"是否开启供应商通知"，人工维护，默认开启。 |
| [`0027_source_customs_created_at`](../../backend/migrations/versions/0027_source_customs_created_at.py) | — | `source_customs_declarations` | source：报关单保存 NS 创建时间，用于归档文件夹的月份（2026-10-23 业务确认按报关单创建日期）。 |
| [`0028_task_document_completion`](../../backend/migrations/versions/0028_task_document_completion.py) | `task_declaration_documents`、`task_signed_contracts` | `task_tasks` | task：报关资料与回签合同归档记录；任务新增 documents_incomplete（发票已收齐、资料待补齐）。 |
| [`0029_source_sales_orders`](../../backend/migrations/versions/0029_source_sales_orders.py) | `source_sales_orders` | `source_purchase_orders` | source：销售单单头（币种、汇率）与子采购单的销售单关联，供申报幅度与发票价格校验（2026-10-23）。 |
| [`0030_task_signed_upload_jobs`](../../backend/migrations/versions/0030_task_signed_upload_jobs.py) | `task_signed_upload_jobs` | — | task：回签合同分片上传与持久归档队列，不保存文件正文。 |
| [`0031_matching_invoice_files`](../../backend/migrations/versions/0031_matching_invoice_files.py) | `matching_invoice_files` | — | matching：发票文件归档记录（2026-10-26）。 |
| [`0032_review_calculations`](../../backend/migrations/versions/0032_review_calculations.py) | `review_calculation_jobs`、`review_declaration_snapshots`、`review_snapshot_suppliers` | — | review：后台申报幅度计算队列与数据库分页快照。 |
| [`0033_identity_directory`](../../backend/migrations/versions/0033_identity_directory.py) | `identity_audit`、`identity_department_roles`、`identity_departments`、`identity_login_flows`、`identity_sync_runs`、`identity_sync_scopes`、`identity_user_departments`、`identity_user_roles`、`identity_users` | — | identity：飞书登录、部门与人员同步、角色（2026-10-27）。 |
| [`0034_source_customs_declared_unit_price`](../../backend/migrations/versions/0034_source_customs_declared_unit_price.py) | — | `source_customs_lines` | source：报关明细保存申报单价（2026-10-28）。 |
| [`0035_identity_member_selection`](../../backend/migrations/versions/0035_identity_member_selection.py) | `identity_directory_previews`、`identity_user_sync_scopes` | `identity_users` | 人员选择预览与独立启用开关；保留已有账号，不允许降级丢失权限状态。 |
| [`0036_writeback_prepare`](../../backend/migrations/versions/0036_writeback_prepare.py) | `writeback_audit`、`writeback_invoice_guards`、`writeback_plans`、`writeback_tasks` | — | 新增回写准备队列；只建新表，不触碰旧 NS 回写审计与锁。 |
| [`0037_writeback_execution`](../../backend/migrations/versions/0037_writeback_execution.py) | `writeback_requests`、`writeback_target_locks` | — | 新增 NS 写入请求与账单目标锁；只建新表，不修改准备阶段四张表。 |
| [`0038_source_purchase_line_tax_rate`](../../backend/migrations/versions/0038_source_purchase_line_tax_rate.py) | — | `source_purchase_order_lines` | source：子采购明细保存税率（2026-10-29）。 |
| [`0039_task_wecom_directory`](../../backend/migrations/versions/0039_task_wecom_directory.py) | `task_wecom_directories`、`task_wecom_directory_groups` | — | 企微只读目录与同步状态；按企业及凭证摘要隔离，不存凭证或群成员清单。 |
| [`0040_sync_ns_plans`](../../backend/migrations/versions/0040_sync_ns_plans.py) | `sync_ns_plans` | `sync_ns_runs`、`sync_runs` | sync：NS 来源定时同步计划；批次复用 sync_runs，分页执行记录复用 sync_ns_runs 并指向所属批次。 |
| [`0041_identity_role_pages`](../../backend/migrations/versions/0041_identity_role_pages.py) | `identity_role_pages` | — | identity：角色页面范围；已有人员和角色绑定不变。有配置时拒绝降级丢弃授权。 |
| [`0042_review_customs_receipts`](../../backend/migrations/versions/0042_review_customs_receipts.py) | `review_customs_receipt_lines`、`review_customs_receipts` | — | review：海关回执（按出口报关单号保存海关明细、境外收货人与 NS 比对结果）。 |
| [`0043_task_supplier_owners`](../../backend/migrations/versions/0043_task_supplier_owners.py) | `task_supplier_owners` | — | 供应商人员分工：仅新增一张九字段历史表，任务归属复用 task_events。 |
| [`0044_review_dual_approval`](../../backend/migrations/versions/0044_review_dual_approval.py) | `review_customs_approvals` | `review_records` | 海关审核记录与财务审核放行依据：新增一张表、一个可空字段。 |
| [`0045_settlement_batches`](../../backend/migrations/versions/0045_settlement_batches.py) | `settlement_batch_items`、`settlement_batches` | — | settlement：结汇批次与批次明细（香港中转 / 直接收汇两种回款路径）。 |
| [`0046_settlement_documents`](../../backend/migrations/versions/0046_settlement_documents.py) | `settlement_bills`、`settlement_contracts`、`settlement_parties` | — | settlement：结汇资料包——提单、按模板生成的销售合同、合同抬头与印章。 |
| [`0047_settlement_bank_receipts`](../../backend/migrations/versions/0047_settlement_bank_receipts.py) | `settlement_bank_receipts` | — | settlement：银行收汇明细（直接收汇明细总账的收汇来源）。 |
| [`0048_settlement_receipt_import`](../../backend/migrations/versions/0048_settlement_receipt_import.py) | — | `settlement_bank_receipts` | settlement：保存银行交易时间及流水导入去重摘要。 |
| [`0049_settlement_direct_allocations`](../../backend/migrations/versions/0049_settlement_direct_allocations.py) | `settlement_direct_allocations` | — | 保存直接收汇的确认分配。 |
| [`0050_settlement_direct_documents`](../../backend/migrations/versions/0050_settlement_direct_documents.py) | — | `settlement_bills`、`settlement_contracts` | 直接收汇资料按报关单保存，与香港收款批次独立，保留已有资料。 |
| [`0051_settlement_document_groups`](../../backend/migrations/versions/0051_settlement_document_groups.py) | `settlement_document_group_items`、`settlement_document_groups` | `settlement_bills`、`settlement_contracts` | 直接收汇资料组：保留已有单票与香港资料，新增跨抬头共用提单范围。 |
| [`0052_settlement_group_comments`](../../backend/migrations/versions/0052_settlement_group_comments.py) | — | `settlement_contracts`、`settlement_document_group_items`、`settlement_document_groups` | settlement：补齐资料组中文备注；只改元数据，保留既有资料。 |
| [`0053_settlement_group_merge`](../../backend/migrations/versions/0053_settlement_group_merge.py) | — | `settlement_document_groups` | settlement：单票资料组合并的后继关系与原始范围，不删除旧组或文件。 |
| [`0054_settlement_hk_slips`](../../backend/migrations/versions/0054_settlement_hk_slips.py) | `settlement_hk_slips` | — | settlement：香港到账银行水单原件。 |
| [`0055_settlement_group_basis`](../../backend/migrations/versions/0055_settlement_group_basis.py) | — | `settlement_document_groups` | settlement：资料组人工更新来源的前后依据和操作者留痕。 |
| [`0056_review_customs_difference_kinds`](../../backend/migrations/versions/0056_review_customs_difference_kinds.py) | — | `review_customs_receipts` | review：海关回执按差异类型计数与筛选（2026-11-25）。 |
| [`0057_review_customs_import_jobs`](../../backend/migrations/versions/0057_review_customs_import_jobs.py) | `review_customs_import_jobs` | — | review：后台导入队列；回退前必须确认没有排队、运行或已完成的作业记录。 |
| [`0058_settlement_consignees`](../../backend/migrations/versions/0058_settlement_consignees.py) | `settlement_consignees` | — | 结汇客户唯一名称；存量名称由应用在启动工作线程前幂等补齐。 |
| [`0059_review_customs_titles`](../../backend/migrations/versions/0059_review_customs_titles.py) | — | `review_customs_import_jobs`、`review_customs_receipts` | 海关回执及后台导入作业保存柠檬云账套抬头；不猜测历史数据归属。 |
| [`0060_sync_lemon_accounts`](../../backend/migrations/versions/0060_sync_lemon_accounts.py) | `sync_lemon_accounts` | — | 本地账套抬头目录；有数据时拒绝自动降级删除。 |
| [`0061_sync_logistics`](../../backend/migrations/versions/0061_sync_logistics.py) | `sync_logistics_jobs`、`sync_logistics_pages`、`sync_logistics_plans` | — | 物流接入持久表；有业务证据时拒绝降级，升级不删除任何数据。 |
| [`0062_source_logistics`](../../backend/migrations/versions/0062_source_logistics.py) | `source_logistics_declarations`、`source_logistics_versions` | — | 物流接入持久表；有业务证据时拒绝降级，升级不删除任何数据。 |
| [`0063_settlement_field_comments`](../../backend/migrations/versions/0063_settlement_field_comments.py) | — | `settlement_bank_receipts`、`settlement_bills`、`settlement_contracts` | 结汇字段说明纠偏；只改备注，保留现有字段结构、约束及全部数据。 |
| [`0064_review_title_comments`](../../backend/migrations/versions/0064_review_title_comments.py) | — | `review_customs_import_jobs`、`review_customs_receipts` | 回执及导入作业抬头说明与实体一致；不回填历史空抬头。 |
| [`0065_source_logistics_lookup`](../../backend/migrations/versions/0065_source_logistics_lookup.py) | — | `source_logistics_declarations` | 按真实报关号核实跨系统来源；仅增加索引，不修改或删除资料。 |
| [`0066_source_supplier_lines`](../../backend/migrations/versions/0066_source_supplier_lines.py) | — | `source_suppliers` | 电商供应商独立手工建档；原 NS 供应商保持外贸身份与本地主键。 |
| [`0067_sync_logistics_protocol`](../../backend/migrations/versions/0067_sync_logistics_protocol.py) | — | `sync_logistics_jobs`、`sync_logistics_plans` | 冻结物流接口代际，停用旧计划和旧轮次；保留全部分页证据。 |
| [`0068_source_logistics_protocol`](../../backend/migrations/versions/0068_source_logistics_protocol.py) | — | `source_logistics_declarations`、`source_logistics_versions` | 保留旧物流来源身份和历史；旧资料待人工映射，不按新版缺失当作撤销。 |
| [`0069_identity_business_assignments`](../../backend/migrations/versions/0069_identity_business_assignments.py) | — | `identity_users` | 财务与采购分别维护负责的外贸、电商业务，不改变登录角色与页面权限。 |
| [`0070_identity_business_lines`](../../backend/migrations/versions/0070_identity_business_lines.py) | — | `identity_users` | 负责业务统一为一列；岗位由飞书部门识别，不建立本地岗位档案。 |
| [`0071_task_business_line`](../../backend/migrations/versions/0071_task_business_line.py) | — | `task_tasks` | 冻结采购任务业务归属；既有任务均由 NS 采购双审链路生成，保留全部台账。 |
| [`0072_writeback_business_line`](../../backend/migrations/versions/0072_writeback_business_line.py) | — | `writeback_tasks` | 冻结回写业务归属；原审核快照、指纹、执行状态、锁和审计均不改写。 |
| [`0073_task_supplier_company_config`](../../backend/migrations/versions/0073_task_supplier_company_config.py) | `task_supplier_company_configs` | `task_notification_deliveries` | 按供应商与采购抬头独立维护开票群及通知；原供应商默认资料保留。 |
| [`0074_task_supplier_level_config`](../../backend/migrations/versions/0074_task_supplier_level_config.py) | — | `task_notification_deliveries`、`task_supplier_company_configs`、`task_supplier_owners` | 供应商配置收敛为业务线内一供应商一群一负责人，不再按采购抬头拆分。 |
| [`0075_source_purchase_business_line`](../../backend/migrations/versions/0075_source_purchase_business_line.py) | — | `source_purchase_orders` | 为子采购单冻结业务归属；既有 NS 同步子采购单保持 trade，电商派生的开票单元标记 ecommerce。 |
| [`0076_source_logistics_declaration_sources`](../../backend/migrations/versions/0076_source_logistics_declaration_sources.py) | `source_logistics_declaration_sources` | — | 物流报关项来源行明细表：保留 PO/箱单行与报关项的多对一 / 多对多关系。 |
| [`0077_source_purchase_logistics_link`](../../backend/migrations/versions/0077_source_purchase_logistics_link.py) | — | `source_purchase_orders` | 电商派生子采购单记录所属物流来源，供合同生成与归档标识使用。 |
| [`0078_sync_logistics_loading_dates`](../../backend/migrations/versions/0078_sync_logistics_loading_dates.py) | — | `sync_logistics_jobs`、`sync_logistics_plans` | 物流同步作业冻结实际装柜日期范围，计划保存回扫天数。 |
| [`0079_source_logistics_po_line_nullable`](../../backend/migrations/versions/0079_source_logistics_po_line_nullable.py) | — | `source_logistics_declaration_sources` | 物流来源行的 PO 行 ID 改为可选：上游只保证箱单行 ID + 采购订单号。 |
| [`0080_task_ecommerce_origins`](../../backend/migrations/versions/0080_task_ecommerce_origins.py) | — | `task_lines`、`task_tasks` | 电商任务使用独立的审核、来源与环境引用，保留共用任务台账。 |
| [`0081_ecommerce_purchase_basis`](../../backend/migrations/versions/0081_ecommerce_purchase_basis.py) | — | `review_purchase_bases` | 电商以海关审核冻结开票依据；原任务须通过原审核服务复核来源后补齐。 |
| [`0082_source_contract_stamps`](../../backend/migrations/versions/0082_source_contract_stamps.py) | `source_contract_stamps` | — | 新增采购抬头印章配置。 |
| [`0083_supplier_display_name`](../../backend/migrations/versions/0083_supplier_display_name.py) | — | `source_suppliers` | 为 NS 供应商保存独立的本地档案显示名称。 |
| [`0084_source_logistics_checks`](../../backend/migrations/versions/0084_source_logistics_checks.py) | `source_logistics_checks` | — | 分开保存物流状态变化与正式版本，不改写既有历史。 |
| [`0085_identity_access_lines`](../../backend/migrations/versions/0085_identity_access_lines.py) | — | `identity_users` | 仅新增业务访问范围，存量账号等待管理员确认。 |
| [`0086_task_signed_upload_scope`](../../backend/migrations/versions/0086_task_signed_upload_scope.py) | — | `task_signed_upload_jobs` | 回签队列绑定业务端，不猜测历史批次。 |
| [`0087_identity_local_accounts`](../../backend/migrations/versions/0087_identity_local_accounts.py) | — | `identity_users` | 本地密码账号与飞书成员共用授权。存量飞书成员不生成密码。 |
| [`0088_review_ecommerce_finance`](../../backend/migrations/versions/0088_review_ecommerce_finance.py) | `review_ecommerce_finance_approvals` | — | 电商独立财务审核。历史海关单审任务保留原始证据，不补录财务通过。 |
| [`0089_task_ecommerce_owners`](../../backend/migrations/versions/0089_task_ecommerce_owners.py) | — | `task_supplier_owners` | 电商供应商按采购抬头保存分工版本。 |
| [`0090_task_owner_title_changes`](../../backend/migrations/versions/0090_task_owner_title_changes.py) | — | `task_supplier_owners` | 供应商采购抬头分工可追加取消版本，保留既有记录。 |
| [`0091_ecommerce_archives`](../../backend/migrations/versions/0091_ecommerce_archives.py) | — | `matching_invoice_files`、`task_signed_contracts` | 回签与进项发票区分外贸报关单和电商物流来源，保留已有归档路径。 |
| [`0092_matching_invoice_index`](../../backend/migrations/versions/0092_matching_invoice_index.py) | — | `matching_allocations` | 为按发票读取匹配分配和金额统计补齐索引。 |
| [`0093_source_empty_columns`](../../backend/migrations/versions/0093_source_empty_columns.py) | — | `source_parent_orders`、`source_purchase_order_lines` | 移除两列从未被正式流程使用的空字段，检测到数据时拒绝迁移。 |
| [`0094_review_margin_flags`](../../backend/migrations/versions/0094_review_margin_flags.py) | — | `review_declaration_snapshots` | 用独立字段保存财务列表的申报幅度和单位异常标记。 |
| [`0095_source_logistics_basis`](../../backend/migrations/versions/0095_source_logistics_basis.py) | — | `source_logistics_declarations` | 物流来源增加开票口径版本和摘要，非开票字段变化不再使审核与任务失效。 |
| [`0096_task_signed_revoke`](../../backend/migrations/versions/0096_task_signed_revoke.py) | — | `task_signed_contracts` | 回签合同按子采购单只保留一个有效版本，已撤销的版本仍可追溯。 |
| [`0097_task_upload_scope`](../../backend/migrations/versions/0097_task_upload_scope.py) | — | `task_signed_upload_jobs` | 回签队列保存详情上传范围，历史批次继续使用原有业务端范围。 |
| [`0098_matching_archive_jobs`](../../backend/migrations/versions/0098_matching_archive_jobs.py) | `matching_invoice_archive_jobs` | — | matching：比对通过后的进项发票自动归档队列。不回填历史比对，有任务记录时拒绝降级。 |
