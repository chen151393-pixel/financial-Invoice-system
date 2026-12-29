# 数据同步与连接模块

## 物流报关两表最终版（2026-12-09）

按两表最终版本契约主动查询，校验新版身份与版本，按资料份数分页。旧轮次与计划按协议隔离，旧来源、游标及暂存保留。新旧来源关联人工审核后才放行全量同步，确认不自动映射、开票或启用计划。完整配置、切换、接口和验收见[物流同步说明](../../../docs/logistics-customs-sync.md)。

每日计划（2026-12-14）默认停用，预设北京时间 02:00 一次。`PUT /api/sync/logistics/plan` 省略 `times` 使用该时点，`lookbackDays` 省略或传 `null` 时全量扫描，各页都不带柜号和日期。显式指定 1～366 天仍按实际装柜日期冻结范围，包含当天。已保存的配置继续生效。手动补拉可按柜号或起止日期筛选。每轮从首页开始，按游标暂存，完整成功后才对本轮范围核对消失。失败作业保留诊断，不改当前来源。

## 本地账套抬头目录（2026-12-08）

`sync_lemon_accounts` 保存人工确认的账套编号、公司全称、版本和导入来源，按现有系统共享绑定作用域隔离。迁移 `0060_sync_lemon_accounts` 只建表，不自动写入企业名单；有记录时拒绝自动降级删除。`service/lemon_account_catalog_service.py` 通过已校验的 `LemonAccountImport` 整批幂等导入，重复编号整批拒绝，未出现在本次清单中的记录保留，不修改绑定、当前选中账套或历史回执。

`LemonAccountService.receipt_titles` 优先读取本地目录，因此人工确认的抬头不依赖上游在线或已拉到发票；目录为空时沿用原授权账套查询。目录只作为回执归属选项，不代表上游实时授权；发票同步、账套选择与后台计划仍按原流程查询并校验上游授权。未新增网页管理接口，人工导入仅通过受控本地维护调用。验证：`backend/tests/sync/test_lemon_account_catalog.py`。

回执抬头只读能力（2026-12-08）：应用将 `LemonAccountService.receipt_titles` 作为只读查询注入 review；优先返回当前系统作用域的本地账套目录 `{id,name}`，目录为空时返回共享绑定的授权账套，覆盖专业版和免费版，包括尚未拉取发票的账套。只读选项不要求同步管理员身份，业务接口自身仍校验页面访问权限；不返回 token、手机号或绑定详情，不更改选中账套。管理入口 `_scope(owner)` 仍先校验管理员，复用 `system_scope()` 生成原有绑定键，不改变历史绑定作用域。

## 同步中心合并执行记录（2026-11-17）

`GET /api/sync/batches?page=&pageSize=&phase=&source=ns|lemon|logistics`（`controller/sync_history_controller.py` → `service/sync_history_service.py`）把 NS 记录（计划批次 + 当前身份手动分页，规则同下节）、柠檬云发票批次与物流作业合并为一张列表，统一按执行时间（批次开始时间、手动分页提交时间、物流作业创建时间）倒序，在数据库中筛选、分页并统计状态数量（`dao/ns_history_dao.py` 的 `lemon_scope` / `logistics_scope` / `source` 参数；不传 `source` 返回三来源，指定时只取该来源）。每条记录带 `source`、`sourceLabel`、`kindLabel`、`rangeLabel`，柠檬云记录 `recordType` 为 `lemon`，物流记录 `recordType` 为 `logistics` 且额外带 `containerNo` / `protocolLabel` / `missing`（来源对账消失数，不计入失败数），详情仍走各自原接口（物流进入 `/sync/logistics`）；响应附 NS 与柠檬云计划状态 `plans.ns` / `plans.lemon`。仅系统管理员可用，各来源沿用自身作用域。测试：`backend/tests/sync/test_sync_history.py`。

## NS 同步执行记录（2026-10-30）

`GET /api/sync/ns/batches` 合并当前 NS 账套的计划批次与当前登录身份的历史手动分页保存记录，按触发时间倒序，在数据库中按状态筛选、分页并统计状态数量。手动记录沿用原账户与身份 scope，不扩大到其他操作者；计划批次的子分页不重复列入。记录新增 `recordType: plan | manual`，详情 `GET /api/sync/ns/batches/{request_id}?recordType=manual` 读取手动结果，省略参数仍读取计划批次。两类记录即使使用相同 UUID 也按类型定位，接口仍要求系统管理员。

列表和详情只读已有 `sync_runs` / `sync_ns_runs`，无迁移、不重新同步；数量沿用已保存结果汇总，失败详情保留单号与原因。进程遗留的手动 running 记录和已中断记录在历史列表归为“结果待核实”，状态筛选与计数使用相同口径，不推断为成功。手动补拉每次分页保存一条，尚未入库的临时进度不补造历史。验证：`backend/tests/sync/test_ns_history.py`、`test_ns_plan.py`、`test_ns_runs.py`。

手动 NS 历史列表在库内提取消息和计数。打开详情读取已保存的业务字段和失败行。拉取并保存的分页结果只记录入口单据所需字段、分页游标和保存结果，外部单据另外保存的原始文档字段不会整份复制到同步历史。只读预览沿用原有接口。合并历史用同一组分状态计数计算分页总数。

## NS 定时同步计划（2026-10-29）

管理员在 `/sync/ns` 配置每日定时计划，后台按计划从 NS 正式环境只读拉取报关单、子采购单（报关单自动补齐关联子采购单、母采购单及关联依据），保存复用 source 的部分保存流程：本地已有单据按 NS 身份更新、补齐字段，没有的新增，空页不清空原数据。不写入 NS，不增加 NS 环境筛选。

**接口**（均要求系统管理员，校验全部在后端）

- `GET /api/sync/ns/plan`：返回 `plan{revision, enabled, nextRunAt, kinds, times, lookbackDays, pausedReason}`、`submit/pause` 的 `allowed/reason`、`kindOptions`、`coverage`。
- `PUT /api/sync/ns/plan`：请求 `{revision, enabled, kinds, times, lookbackDays}`。`kinds` 为 `customs-declarations`/`sub-purchase-orders` 至少一项且不重复（固定先报关后子采购）；`times` 为 1–8 个不重复 `HH:mm`（北京时间）；`lookbackDays` 1–366。版本不符返回 409；启用时 NS 账户或存储配置不完整返回 409 与原因，停用状态仍可保存。重新保存会清除自动暂停原因。
- `GET /api/sync/ns/batches?page=&pageSize=&phase=`：计划批次分页（一批对应一种单据类型），附计划启用状态与下次执行时间。
- `GET /api/sync/ns/batches/{requestId}`：批次及每页执行记录：状态、本页单据数、已保存/失败/跳过计数、失败单据原因、执行中阶段进度。

**执行规则**

- 到期：`NsPlanService.tick` 在计划行锁内为每种单据类型建一个 `sync_runs` 批次（`source=ns_customs/ns_purchase`、`trigger_type=schedule`、`ns_plan_id`），冻结北京时间“今天往前 N 天”的创建日期窗口与计划版本，然后推进下次时间。已有活动批次时不叠加，结束后到期计划合并为一次最新窗口回扫；停机错过多个时点也只补一次。
- 推进：`NsJobService.step` 每次推进最早的活动批次一页，按 `nextCursor` 串行读完整个范围；每页通过 `NsRunService.execute_now` 写一条 `sync_ns_runs`（`run_id` 指向批次），执行与结果映射和手动按批保存相同。新增/更新计数含随报关补齐的子采购单。
- 互斥：`NsPlanWorker`（复用柠檬云的 `ScheduledWorker` 常驻循环）以数据库命名锁保证同一数据库只有一个消费者，批次串行执行；来源保存继续使用 source 现有账户锁，计划与手动同步不会同时保存同一账户。没有新增全库锁。
- 页级 `failed`（本页没有任何关联组提交，多为手动同步占用账户锁或 NS 列表读取暂时失败）间隔 60 秒按原游标重新排队，同一页连续 5 次后结束批次。逐单失败不在批次内重试，下次计划回扫时正常重读。
- 单个关联组提交待核实时，连接和账户锁恢复后标记本页 `partial` 并继续后续分页，该组在本批次不重试。整页结果不可确认（例如服务重启时页仍为 running）或连接/账户锁无法恢复导致 interrupted 时，仍立即停止该批次并自动暂停计划，`pausedReason` 说明原因；管理员核对本地记录后重新保存即恢复。计划保存人失去管理员角色时同样自动暂停。
- 执行标记与阶段进度在当前进程内存中，沿用单 API worker 约束；多进程部署需改为共享标记。

**文件**：`entity/ns_plan.py`、`dao/ns_plan_dao.py`、`dto/ns_plan_dto.py`、`policy/ns_plan_policy.py`（下一页判定与汇总，纯函数）、`vo/ns_plan_vo.py`、`service/ns_plan_service.py`（计划与入队）、`service/ns_batch_service.py`（查询）、`service/ns_job_service.py`（执行）、`service/ns_plan_worker.py`、`controller/ns_plan_controller.py`。与柠檬云共用：`dto/schedule_dto.py`（时间与回扫天数校验）、`policy/schedule_policy.py`（北京时间触发计算）、`backend/core/scheduled_worker.py`（常驻循环与命名锁）。迁移 `0040_sync_ns_plans` 新增 `sync_ns_plans`，并为 `sync_runs` 加 `ns_plan_id`、为 `sync_ns_runs` 加 `run_id`；只有尚无计划、计划批次和计划分页记录时才允许降级，否则拒绝，以免丢失待核实证据。

**验证**：`backend/tests/sync/test_ns_plan.py` 覆盖计划编辑（版本冲突、权限、配置未就绪、输入校验）、按类型入队与窗口冻结、同一时点不重复、活动批次不叠加、游标翻页与计数汇总、逐单失败、锁冲突排队与次数上限、待核实停止并自动暂停、重启后待核实不重跑、保存人失权暂停、近 14 天统计不重复计数、HTTP 接口，以及经真实 source 保存流程的再次回扫只更新并补齐字段、不新增重复单据。使用 SQLite 与替身 NS，未连接真实 NS 或 MySQL；MySQL 上的命名锁竞争沿用柠檬云 worker 的既有验证，本计划未单独在 MySQL 上验证。

## 系统管理员访问柠檬云同步（2026-10-28）

柠檬云绑定、发票账套选项、手动拉票、后台批次与计划入口统一校验当前系统管理员角色，应急账号与已启用的飞书管理员均可使用。角色及在职、范围、启用状态由 identity 实时校验；普通角色、服务密钥和权限被撤销的账号不能访问。

同一系统环境内，管理员共同管理现有绑定、账套选择、同步记录与计划。作用域继续使用原有 `lemon_host + lemon_app_id + user:<ADMIN_USERNAME>` 的哈希，兼容历史数据和后台消费者，无需迁移；不同环境／应用仍隔离。请求认证仍使用实际身份，手动批次 `started_by`、计划 `owner` 保存实际操作者，绑定授权的回调和密码确认仍仅限原发起者。后台消费保留执行前权限复核、绑定快照和结果未知时禁止重试的约束。

验证：`backend/tests/sync/test_lemon_admin_access.py` 覆盖飞书继承／个人管理员、历史配置复用、真实 HTTP 权限拒绝、角色撤销及停用、后台消费和授权流程身份隔离；使用隔离数据库与模拟上游，不调用真实柠檬云或 NS。

## 全账套后台任务与每日计划（2026-10-19）

已实现当前发现范围内全部授权账套/指定账套后台拉票、日期分片、持久任务历史及可配置每日计划。接口、文件职责、并发与未知结果保护、迁移 `0023_sync_background`、`0025_sync_merge_lemon_jobs`（分片并入 `sync_lemon_runs`，`sync_runs` 只保留 `phase`）和部署步骤见[后台同步说明](../../../docs/lemon-background-sync.md)。后台与单账套入口复用 `LemonInvoiceService` 及原事件保存链路。NS 的手动分页拉取仍由页面逐批推进；NS 定时计划见下文“NS 定时同步计划”。

## 进项发票列表定向补拉（2026-10-19）

- `POST /api/sync/lemon/invoices/detail-actions`：请求 `{invoiceIds: ["1"]}`，返回逐票 `{invoiceId, allowed, reason}` 和最近同步记录。只读校验绑定、当前账套、来源渠道及执行中请求。
- `POST /api/sync/lemon/invoices/refresh-details`：请求 `{invoiceIds: ["1", "2"], requestId: "UUID"}`。单次 1–100 张且 ID 不重复；支持专业版与免费版 API 原票。服务端读取日期、业务类型和原来源 ID，用户无需再填写日期。所选票日期跨度最多 366 天，范围内来源列表仍遵循 2000 张上限。
- 响应沿用 `LemonRun`；`GET /api/sync/lemon/runs/{request_id}` 查询原结果。请求编号和选中 ID 持久保存在原同步记录，同编号换范围返回 409。网络结果未知时只查原请求，不自动重发。

`service/lemon_detail_refresh_service.py` 通过 invoice 门面读取来源与版本，复用 `LemonInvoiceService` 的事务外拉取、持久请求、事件保存及匹配流程。只读取所选票的商品明细，不保存同日期范围的其他发票；任一票不存在、原账套不符、上游未返回所选票、拉取期间版本改变或明细校验失败，整批不保存。返回 `detailIssues/detailIssueCount` 解释未补齐原因。

测试：`tests/sync/test_lemon_detail_refresh.py` 验证单张/批量、身份、范围、幂等和失败；`test_lemon_refresh_mysql.py` 在随机隔离 MySQL 库验证同请求和不同请求竞争。没有执行真实 NS 写入。

柠檬云页 `/sync/lemon` 现由应用层装配发票模块的Excel导入组件，支持原文件预览和确认入库。导入使用独立 `/api/invoices/import/*` 契约，见[发票模块](../invoice/README.md)；本模块已提供已有账号授权绑定、账套选择和 API 手动拉票；接口与部署见[接入说明](../../../docs/lemon-invoice-sync-plan.md)。配置、前端操作与接口见[账号绑定说明](../../../docs/lemon-account-binding.md)。

展示服务器连接配置与最近M2M认证结果，支持三类单据只读分页拉取；子采购订单和报关单另支持补齐明细后按页保存到独立 MySQL 的 source 新表（架构 v2 第 4b 步起）。NS 定时回扫见下文“NS 定时同步计划”，按创建日期回扫，不是修改时间增量同步；不写回 NS。

## 文件职责

controller/ns_controller.py接收 NS 请求；service/connection_service.py生成连接状态并调用 NS 认证；dto/source_dto.py校验分页；pull_service.py负责读取单据及校验上游响应，通过应用工厂注入的 source 模块 `StorageService.sync_page` 完成保存。这里的手动整段翻页仍由页面推进，不能在关闭页面后自动续发所有后续页；已提交页有持久记录，定时计划则由前述后台消费者推进。

## 公开入口

`GET /api/ns/status；POST /api/ns/connect`。模块通过应用工厂注入依赖，不建立全局客户端或全局数据库连接。

- `GET /api/ns/sync/sources`：三类单据的 allowed/reason；柠檬云提示进入独立同步页操作。
- `POST /api/ns/sync/purchase-orders/pull`：标准采购订单 `purchaseOrder`。
- `POST /api/ns/sync/sub-purchase-orders/pull`：子采购单，使用 `NETSUITE_PL_LOOKUP.purchase.type`。
- `POST /api/ns/sync/customs-declarations/pull`：报关单，使用 `NETSUITE_PL_LOOKUP.customs.type`。

单批请求为 `{"offset":0,"limit":20}`，limit 为 1～20，必须是整数；这是内部处理量，不是整个查询的总张数限制。当前页面额外提交 `cursor: {afterId: "0", throughId: null, offset: 0}` 开始自动范围拉取，后续原样传递响应 `nextCursor`；外层 offset 只累计已处理批次的位置，没有累计批数上限。拒绝多余字段；所有记录类型必须在 NETSUITE_RECORD_TYPES 白名单内并具有远端读取权限，不自动扩大权限。

可选 `startDate`、`endDate` 按记录创建日期筛选，格式 `YYYY-MM-DD`，必须同时填写或同时留空，年份 1900～2100，开始日不得晚于结束日。例如 `{"offset":0,"limit":20,"startDate":"2026-09-01","endDate":"2026-09-16"}`。旧请求省略日期时保持不限定日期。

后端向 NS 列表传入 `q`：标准采购订单使用 `createdDate`，两类自定义单据使用 `created`；条件为起始日 `ON_OR_AFTER` 且结束日次日 `BEFORE`，覆盖起止当天。按 NS 查询时区解释日期，不转换为浏览器时区。字段不可由客户端指定。筛选失败直接报错，不降级为无条件拉取。语法依据 [Oracle Record Collection Filtering](https://docs.oracle.com/en/cloud/saas/netsuite/ns-online-help/section_1545222128.html)；各部署需验证字段可筛选权限及 NS 日期格式。

响应新增 `dateRange: {startDate, endDate, label}`，`label` 为“创建日期”；翻页必须携带相同日期条件。界面显示实际返回范围，修改日期后需重新开始时间段拉取。

2026-10-16：请求支持 `requireDateRange: boolean`（默认 false，兼容旧调用方）。当前页面固定提交 true，后端要求起止日期均填写并沿用格式、顺序和分页上限校验；校验失败前不读取 NS 或保存。前端依次调用相同接口直至 `hasMore=false`，中途停止／失败只结束后续请求，已提交批次不会整体回滚，不自动重试结果未知的保存。各批保存计数不代表整个时间段去重总量；关联补齐可能读取日期范围外的关联单据。旧调用方省略该字段仍可按页不限定日期拉取。

服务器配置 `NETSUITE_SYNC_DATE_FORMAT` 控制发送给 NS 的日期格式，默认 `YYYY-MM-DD`，也支持 `M/D/YYYY`、`D/M/YYYY`。必须与 NS 账户的查询格式一致，修改后重启后端。浏览器请求仍使用 `YYYY-MM-DD`；后端先计算结束日的次日，再按配置转换。非法配置在启动时拒绝，不自动切换格式或去掉筛选重试。

按 [Oracle 分页约束](https://docs.oracle.com/en/cloud/saas/netsuite/ns-online-help/section_156414087576.html)，单个 NS 集合查询最多 1000 页。`service/pull_cursor_service.py` 在读取范围首页时根据 `totalResults` 自动缩小内部 ID 上界，重新读取该范围；没有总数时以 ID 区间宽度控制范围。读完当前范围后继续读取更大 ID 的剩余范围，保留同一日期条件，直到全部范围结束。NS 返回顺序不必按 ID 排序，不能把一页最大 ID 当成已经读完的下界。范围内 offset 仍须与 limit 对齐，累计批数不受该上限限制；查询期间来源仍可能变化，异常响应或快速增长导致范围超页会明确失败，不报告完整成功。旧调用方省略 cursor 时保留原偏移分页协议和单查询上限，退出条件为旧调用方升级到游标协议。

响应包含 rows（id、number、record 原始字段）、count、offset、hasMore、nextOffset、nextCursor、pulledAt、message。`nextCursor` 包含 afterId（排他下界）、throughId（包含上界，null 为无上界）及范围内 offset；ID 用十进制字符串传输。hasMore 表示还有下一页或尚未读取的 ID 范围；最后一个剩余范围可能返回空批，只有所有范围结束才为 false。后台保存请求也持久保存 cursor 并纳入同请求编号的范围一致性校验。先读取列表 ID 再逐张读取详情；详情失败、重复 ID、分页异常时整页报错。金额小数返回十进制字符串，不跟随 NS 返回的链接。

`tests/sync/test_pull_cursor.py` 覆盖 20,005 张乱序单据跨越 1000 批完整读取、稀疏大 ID、日期保持、空范围及无效响应；前端范围测试覆盖只读和保存均持续传递游标。2026-10-20 已在当前配置的真实 NS 对三类单据各读取单张并验证 ID 上下界过滤，未保存业务数据或写入 NS；超大集合完整性仍由隔离合成数据验证，未执行生产部署。

分页完整性保护：有后续页时当前页必须满额；上游若返回 offset、count 或 totalResults，须与本次请求和结束标记一致，否则停止并报告未完整拉取。前端在还有后续范围但游标缺失或未推进时保留当前批次并停止，不退回旧偏移模式；旧请求省略 cursor 的兼容仅保留在后端入口。查询不是 NS 数据快照，期间的增删或排序变化仍可能影响集合，不能据此承诺并发变化下的全量一致性。

2026-10-21 提交前复核：补充短页、偏移/条数/总数矛盾、缺失及重复游标的失败保护；有总数和无总数均验证 20,005 张乱序记录完整读取。后端全量 983 项通过、49 项缺少专用 MySQL 环境而跳过；前端测试、NS 脚本 11 项、构建、前后端 lint、类型与架构检查通过，后端全量和本次前端文件格式检查通过。全仓前端格式检查仍有本次范围外的既有问题，未改动质量规则。浏览器以本地合成响应验证桌面加载、三批连续拉取、大 ID 字符串、空结果、读取失败及保存游标缺失后停止并保留结果；未进行小屏幕验收或真实 NS 大范围联调，本次未连接真实业务库或执行 NS 写入。

## 关键约束

认证成功不等于拥有记录读写权限，状态不能虚构为同步完成。

仅拉取接口返回 REST 单头详情及内嵌资源，不额外联查独立明细。列表会随 NS 数据变化，不是不可变快照。NS 每日定时回扫见下文“NS 定时同步计划”，修改时间增量游标（`sync_cursors`）尚未实施；柠檬云后台任务和每日计划见本文开头，原手动拉票使用下方独立接口。

## 按页拉取并保存

`POST /api/ns/sync/{kind}/pull-save` 使用与 `/pull` 相同的分页和日期请求，仅支持 `sub-purchase-orders`、`customs-declarations`。保留旧 `/pull` 的只读行为。前端不上传单据正文或操作者，保存使用后端读取结果及认证身份。

第 4b 步起，保存由 [source 模块](../source/README.md) 完成：在 NS 账户锁内读取本页、补齐明细、关联子采购、PL 名称与关联依据，再在一个短事务内写入 `source_*` 新表（主数据、单头与明细、报关—子采购关联、依据状态、内容摘要、原始数据）。保存规则见 source 模块文档。旧 business 六表保存已在 4e 删除。

存储位置为 `BUSINESS_MYSQL_*` 指定的独立库，需完成新迁移链（`schema_version`）。字段映射沿用 `NETSUITE_PL_LOOKUP.storage_fields`。标准采购订单尚无对应存储映射，保存返回422。

来源配置的 `storageAllowed/storageReason` 反映基础读取权限、新表是否可见和字段映射；原始报关行及 v3 追溯接口不再是基础保存的配置前提。点击保存时后端重新校验；数据库及字段转换失败不能视为成功。全部 NS 读取结束后在短事务内原子更新，重复来源按 NS 身份更新，本次未返回的旧明细置为无效。空页不清空原数据。

成功响应保留分页字段并增加 `storage`：`purchase/customs` 各含 `created/updated/linesCreated/linesUpdated`，另含 `savedAt/message/warnings`；这些计数仅在提交成功后返回。采购保存计数包含关联报关单。下一页需继续携带日期条件。数据库提交或连接结果不确定时返回503，先核实本地数据，不自动重试。同步页暂未增加本地历史浏览页面；已保存的报关单在财务核对页（`/review`）查看。

## 同步对应关系（2026-09-24）

“拉取并保存”和已有 PL 保存入口现在共享同一条关系读取链路：先读取报关单与汇总明细，再按子采购单的 NS 报关引用反查全部子采购及明细（包括当前分页之外的同单子采购），同时读取 Packing、销售→母采购行关系和母采购来源行身份。原始报关子行通过已准备的只读 RESTlet 读取，配置见 [来源接口说明](../../../docs/finance-source-reader.md)。只读 `/pull` 继续作为单头详情预览，不保存关系；使用 `/pull-save` 才完整补齐并入库。

关联依据保存在 `source_customs_purchase_links` 与 `source_raw_records`。同次调用NS v3整单查询，保存明确的报关行→子采购行引用及本次数量金额。读取完成后随报关、子采购及外键同一事务提交，重复拉取替换本次证据；完整反查后解除已移出的旧子采购外键，保留采购本身和其他身份/账套。2026-10-16 起，未配置原始行接口，或同账套、版本 1 响应明确返回原始子列表／字段不可见时，基础单据可保存，追溯标记待补齐并跳过依赖原始行的 v3 查询。原始行可读取但 v3 未配置时也保存待补齐状态。认证、连接、基础读取失败、截断、范围或账套不符，以及其他原始行错误或已调用的 v3 接口失败／旧版仍整页失败；不会将这些错误吞成空成功。

响应 `storage.relations` 包含 `declarations/collected/matched/partial/rawLines/packingLines/purchaseLinks`。`matched` 仅表示来源及逐行关联完整，不是审核通过，也不是人工审核的必需门槛；`partial` 的完整基础单据仍按 review 的子采购、币种及冻结依据规则审核。`collected` 保留原计数兼容，不能单独据此判断审批。财务核对页（review 模块）读取 source 保存结果，状态筛选和分页在后端完成。

固定 SuiteQL 仅接受服务端校验的内部 ID，最多300个ID/次、5000行/类及8MiB/类，不向浏览器开放SQL或任意URL。报关原始行接口每批最多20张。超过上限要求缩小同步范围，不截断保存。

## 验证

在项目根目录运行 `npm.cmd run test:api`、`npm.cmd run lint:api` 和 `npm.cmd run check:architecture`。接口验证使用FakeNS，不操作真实NS。

test_sync_pull.py 覆盖三类映射、身份、参数、金额精度、空结果和失败。真实 NS 读取权限与数据仍需联调。

新链路保存与 `/pull-save` 接口由 `test_source_storage.py`、`test_sync_pull.py` 覆盖；原始追溯缺失仍可保存、审核并生成任务，以及错误仍拒绝保存，由 `test_source_optional_trace.py`、`test_source_optional_sync.py` 覆盖；来源变更与确认竞争见 `test_matching_mysql.py`。旧 `test_sync_storage.py` 随 business 实现退役，历史验收记录不代表当前正式环境已部署。

## 柠檬云账号绑定

`controller/lemon_binding_controller.py` 提供状态、开始授权、固定回调、确认与核实接口；`service/lemon_binding_service.py` 处理身份和一次性授权上下文；`dao/lemon_binding_dao.py` 条件更新 `entity/lemon_binding.py` 定义的绑定表。外部调用通过 `integrations/lemon/existing_account.py`，不放在数据库事务内。配置与手机号校验在 policy/dto 中。迁移 `0016_sync_lemon_bindings` 不包含密码或令牌字段。

入口为 `/api/sync/lemon/binding`，固定回调保留用户已指定的 `/api/lemon/oauth/callback`。只有管理员可绑定，回调需同一浏览器临时 Cookie，真正提交还需原身份及账号密码。网络结果未知或进程中断后禁止直接再次绑定，先查询官方状态；单 API worker 约束与部署步骤见上方说明。测试见 `test_lemon_binding.py`、`test_lemon_binding_database.py`。


## 批内读取优化与阶段进度（2026-10-16）

2026-10-19 追加：已支持映射的报关/子采购明细改为按已发现 ID 分批读取必需字段（最多 300 ID/批），保留全部行级关联依据与原失败规则；部分保存模式在一页内复用 PL 名称，下一页重新读取。两种保存模式都使用同一读取实现。详见 [source 明细批量读取](../source/README.md#同步明细批量读取2026-10-19)。下述原详情 GET 优化与并发配置继续适用于单头和未支持的自定义映射；明细批量查询不受详情 GET 并发数控制。

- 关联明细按同一记录类型、父引用字段合并查询，每组最多 20 个父 ID；详情在单批缓存中按类型＋ID 复用。报关入口可合并报关明细、子采购发现、子采购明细三类列表。子采购入口保留逐报关的成员复核，避免缓存单头掩盖读取期间的改挂。
- `NETSUITE_SYNC_READ_WORKERS` 默认 `2`，允许 `1`～`4`；仅控制每组详情 GET 的并发数，账户配额紧张可设为 `1` 后重启后端。关联脚本仍按原规则读取。合并筛选不支持、限流、截断、重复 ID、范围不符均明确失败，不自动重试、拆散重发或省略数据。
- 缓存只在本批读取期间有效，下一批／重新同步重新读取 NS 最新值。已取消本地累计 300 条详情及单类关联记录上限；详情任务按固定并发逐步提交，保留完整关联补齐、母采购币种、可选追溯提示、账户锁和整批短事务；没有新增数据库表或改变审核、任务生成规则。
- `POST /api/sync/ns/progress`：认证后申请本批临时进度，返回 `{progressId}`。将其作为可选字段传给原 `/api/ns/sync/{kind}/pull-save`；省略时保留旧调用行为。同一编号只能发起一次保存，重复使用返回 409。
- `GET /api/sync/ns/progress/{progressId}`：仅原认证身份可查询，返回 `state`（pending/running/completed/failed）、中文 `label`、阶段 `completed/total`（未知时为 null）、`elapsedSeconds`。仅包含进度，不包含单据、密钥或保存结果；查询只读内存，不触发 NS 请求。
- 申请进度失败时尚未发起保存，前端以旧协议发起一次保存并提示进度不可用；已发起的保存失败绝不重试。前端每秒串行查询一次进度，显示真实阶段与当前阶段计数。进度失败不重发保存；只有保存响应成功才推进下一批。停止仍等待当前批次结束；进度显示完成但保存响应丢失时，必须核实本地结果，不能视作已确认成功。
- 进度在当前后端进程内存保存，未开始／结束后 10 分钟过期，总量上限 256，容量不足时优先移除已结束的旧进度；运行中的进度不清除。适用于当前单进程部署，重启或多 worker 不共享进度。它不是持久任务队列，不提供断点续跑。

验证：`test_sync_optimization.py` 用 20 张报关、20 张子采购、各 40 条明细的合成数据检查列表请求从原先 60 次降至 3 次、详情去重、母采购币种、重复保存、越界与失败不部分入库。`test_sync_progress.py` 检查身份隔离、单次使用、运行中进度及结果未知不重试。新增 `test_sync_large_batches.py` 验证超过 300 条报关／子采购明细完整入库、重复同步不新增相同记录、后续详情失败不部分保存；`test_sync_optimization.py` 同时验证 401 条关联 ID 分页和 601 条详情缓存及进度。真实 NS 耗时和账户并发额度需在部署环境确认。

## 柠檬云手动进项拉取（2026-10-16）

`lemon_account_service.py` 维护授权账套查询和选择，`lemon_invoice_service.py` 编排持久请求与事务外读取，`dao/lemon_run_dao.py` 管理本模块的 `sync_lemon_runs`。迁移 `0018_sync_lemon_runs` 新增同步记录与已选账套。`integrations/lemon/invoice_client.py` 负责正式用户 Token、Bearer/asid 及 page/rows 查询参数。

2026-10-19 真实联调修正：旧 `GetAllPermissions` 仅查到默认账套；即使携带真实服务 ID，旧 `GetAccountSets` 仍返回默认账套，不能用于专业版发现。`authorized_accounts()` 通过 `integrations/lemon/professional_accounts.py` 建立临时官方会话、取得财务服务入口的服务 ID，并调用专业版 `TopInfoV2`。已在真实账号验证返回 6 个专业版账套，编号与截图一致；无用户 Token/Cookie 落盘，不硬编码服务 ID。仅上游明确确认没有专业版服务才查询默认账套，专业版空列表或失败不回退。前端无需输入服务 ID，不改数据库和接口契约。

专业版发票已接入 `integrations/lemon/professional_invoices.py` 的 `PurchasePagingList` 分页读取。拉票使用所选账套的加密上下文，排除严格识别的合计行，并核对总数、重复编号和页数；成功完整读取后发布原有事件事务保存，默认版继续使用原接口。真实账号读取 78 张，隔离 SQLite 保存固定资产票 15 张，重复跨页读取仍为 78 张且无重复保存。协议来源、当前单服务范围和验证边界见[接入说明](../../../docs/lemon-invoice-sync-plan.md#专业版服务自动发现2026-10-19)。隔离测试：`tests/sync/test_lemon_account_services.py`、`test_lemon_professional_protocol.py`、`test_lemon_professional_save.py`。

2026-10-29 免费版并存：`LemonAccountService.authorized_accounts()` 同时查询专业版与免费版（open2 `GetAccountSets`）并合并，任一版本失败整体报错，两版同号明确拒绝；open2 拉票识别合计行、按 `Count` 核对分页并规范千分位价税合计。拉票事件 `LemonInvoicesFetched` 新增 `account_name`（复核到的账套名称），供 invoice 填写购买方。无迁移、接口字段不变。方案与真实只读核实见[免费版接入方案](../../../docs/lemon-free-edition-plan.md)；测试：`tests/sync/test_lemon_protocol.py`、`test_lemon_account_services.py`、`test_lemon_buyer.py`。

新入口为 `/api/sync/lemon/invoices/configuration`、`/accounts/query`、`/account`、`/invoices/pull-save`、`/runs/{requestId}`（后四项同属 `/api/sync/lemon` 前缀）。请求、响应、限制见[完整协议](../../../docs/lemon-invoice-sync-plan.md)。`/accounts/query` 每项另返回 `edition`（`professional`／`free`）、`editionLabel` 与 `content`（两版均为“票头 + 商品明细”），规则在 `policy/lemon_detail_policy.py`，页面只展示（2026-10-30）。API 按管理员身份隔离；日期必填且最多 366 天，所有分页完成才整批入库；同请求返回原结果，运行中拒绝切账套及新请求，重启不重置状态。

跨模块保存通过 `public.py` 的 `LemonInvoicesFetched` 事件，invoice 通过 `LemonInvoicesStored` 回执，同事务更新票据与已完成统计。事件只在 `app.py` 订阅；不通过 DAO 写其他模块。测试位于 `backend/tests/sync/test_lemon_{protocol,invoices,mysql}.py`；真实上游未联调。


## 部分成功保存协议（2026-10-16）

`/api/ns/sync/{kind}/pull-save` 新增可选 `partialSave: boolean`，当前同步页面固定发送 `true`。省略或 false 保留旧整页原子行为，兼容尚未更新的客户端；待旧客户端退出后再统一切换默认值。只读 `/pull` 不启用部分保存。

新模式将本页按完整报关关联组分别提交：同组内任一基础字段、明细或关系校验失败，该组不更新，其余组继续；单头读取失败也列出内部编号。整个过程中保留原锁顺序和账户互斥，各组外部读取在事务外。成功组写入后计入 `storage` 汇总；`storage.savedAt` 无成功组时为 null。不得把 HTTP 200 或进度 completed 当作全部单据保存成功。

响应新增 `batch`：`status` 为 completed / partial / interrupted；`canContinue` 控制是否可拉下一批；`counts` 按本批入口单据统计 saved / failed / unknown / not_processed；`items` 含 id、number、同名 status 和中文 reason。`count` 仍为本页列表单据数，`rows` 仅含成功读到的单头，失败的单头在 items 中。已补齐并提交的同组入口按实际提交结果标记，不重复计入组保存次数。

2026-10-30 起，单个关联组失败或数据库提交结果待核实均跳过该组，连接和账户保存锁可恢复时继续后续组及分页。存在 failed 或 unknown 的已处理批次返回 `partial`、`canContinue=true`，保留逐单原因与待核实数量，确认成功数不包含 unknown。手动按时间段和计划分页都沿原游标继续，不重发本页异常组。仅连接/账户锁无法恢复时返回 `interrupted`，保留已返回结果后停止后续分页。整个保存请求响应丢失、进程退出等无法取得逐单结果的情况仍按 unknown 停止，不自动重发。保存结果待核实的单据须核对本地记录，单靠进度不能推断是否写入。进度中的“处理结束”仅指请求结束，以逐单保存结果为准。

旧文档中的“整页失败／整页事务”适用于 `partialSave=false`；新模式对应完整关联组，不把失败组的部分明细保存为完整单据。本次不新增表、不调整数值精度、不写 NS，也不提供持久断点续跑。

API 拉票支持 `businessTypes` 文本多选，默认“采购固定资产、采购支出”；默认值及候选项由 invoice 门面提供。选中集合在创建请求时写入 `sync_lemon_runs.result.businessTypes`，失败仍保留，完成统计包含该快照，不新增数据库字段。响应把条件单独返回，只有 completed 返回统计。同一请求编号不得更改集合；旧记录按原固定资产范围解释。详见接入说明和 `tests/sync/test_lemon_business_types.py`。

## 专业版商品明细补全（2026-10-19）

分页完成后，sync 通过 invoice 公开规则 `lemon_detail_ids` 核对重复票据并取得所选类型的发票 ID，在事务外调用 `invoice_details.py` 读取详情。两版均复核所选账套上下文，单票最多一万行。`policy/lemon_detail_batches.py` 按每组最多 40 张需查询明细的发票分组，每组有独立的 120 秒读取预算。单票请求超时可重试一次。后台分片独立保存，仍超时的多票分片最多再拆两层。即时拉票与指定补拉仍整体提交。详见[商品明细自动分批](../../../docs/lemon-background-sync.md#商品明细自动分批)，验证见 `backend/tests/sync/test_lemon_detail_batches.py`。

入库复用原 LemonInvoicesFetched → invoice 版本/匹配事件 → LemonInvoicesStored 事务。响应新增 `result.completeDetails`；`pendingDetails` 包含待补齐与身份待核实，统计来自保存后的状态。恢复规则不变，同一请求只查询原结果；用户重新补全须创建新请求，不能复用旧请求编号。详情失败阶段日志不输出票据、Token 或加密上下文。


## 后台保存批次与耗时日志（2026-10-19）

问题：单批保存可能超过 2 分钟，页面用一个长连接等待最终结果，线上 Nginx 代理先返回 504，而后端仍继续保存并最终返回 200，页面结果与数据库不一致。代理超时值在仓库中没有配置，需线上 `nginx -T` 核实；本方案不依赖调大超时。

### 接口

- `POST /api/sync/ns/runs`（202）：请求 `{requestId: UUID, kind: "sub-purchase-orders" | "customs-declarations", offset, limit, startDate, endDate, requireDateRange}`，分页与日期规则同 `PullRequest`；不接受 `progressId`、`partialSave`（固定按关联组部分保存）。先同步检查 NS 与存储配置，配置问题直接返回原因、不建记录；通过后写入 `sync_ns_runs`（running）并交给后台线程执行，立即返回批次视图。
- `GET /api/sync/ns/runs/{requestId}`：仅原认证身份可查。返回 `status`、中文 `statusLabel`、执行中的临时 `progress`、结束后的 `result`（与原 `/pull-save` 部分保存响应相同，含 `batch` 逐单结果）及脱敏 `error`。
- 同一编号重复提交只返回原记录，不重新执行；同编号换类型或分页条件返回 409。

### 状态

| 状态 | 含义 |
| --- | --- |
| running | 本进程正在执行或排队 |
| completed / partial / interrupted | 已结束，以 `result.batch` 逐单状态为准；HTTP 200 或 completed 进度都不代表每张单据成功 |
| failed | 在任何关联组提交之前失败（NS 列表读取失败、锁冲突等），本批未写入 |
| unknown | 待核实：数据库中断（503）、未预期异常，或记录仍为 running 但当前进程没有执行（服务重启、结束状态未写入）。须先核对本地记录，不自动重试 |

### 约束

- `service/ns_run_service.py` 使用单线程执行器排队，同一账户的保存仍由原账户锁串行。执行标记与阶段进度复用进程内 `ProgressService`，适用于当前单进程部署；多进程需改为共享进度与执行者标记。
- 服务停止时不再接收新批次，排队未开始的批次记为 failed，正在执行的批次等待结束。启动时不改动遗留的 running 记录，查询时显示为待核实。
- 迁移 `0024_sync_ns_runs`（接在 `0023_sync_background` 之后） 新增 `sync_ns_runs`，降级被拒绝，以免丢弃待核实记录。`result` 保存本批完整响应（含单头原始字段，用于页面展示）。
- 旧 `/api/ns/sync/{kind}/pull-save` 与 `/api/sync/ns/progress*` 保留一个版本供未刷新的旧页面使用，新页面不再调用；确认无调用方后删除。

### 每批耗时日志（A0）

`integrations/netsuite/request_stats.py` 在每批结束时输出一行 INFO：`ns_sync_timing batch=<kind>@<offset> outcome=ok|error total_ms=… ns_record=次数/总毫秒/max最长 ns_suiteql=… ns_restlet=… ns_token=… lock_wait=… db_write=…`。只含类别、次数与毫秒数，不含 URL、查询、单据或令牌。单次请求耗时以 DEBUG 输出（`ns_request_completed`），默认不打印。并发详情 GET 通过复制上下文计入同一批次。可用于在线上区分 NS 往返、锁等待与写库耗时。

验证：`tests/sync/test_ns_runs.py`（幂等、结果持久化、失败/待核实映射、执行中进度、重启后待核实不重跑、停止、旧开关拒绝、HTTP 身份与配置失败不建记录）、`tests/sync/test_sync_timing.py`。MySQL 上的 `sync_ns_runs` 结构由 `test_schema_baseline.py` 的 MySQL 用例覆盖，需提供专用 MySQL 连接才会执行；真实 NS 耗时需上线后按日志确认。

## 进项发票账套选项

`GET /api/sync/lemon/invoices/accounts` 返回 `{items: [{value, label}]}`。具有“进项发票”页面权限和共享发票池资格的人员可读（财务专员、财务主管、管理员），服务身份拒绝；账套绑定、选择与拉票配置仍仅管理员可用。经 invoice 门面获取已入库账套，复用当前环境和身份的拉票记录、绑定记录补充名称；不调用上游、不切换当前同步账套、不要求绑定仍有效。专业版与默认版按各自命名空间区分，Excel 显示“账套未对齐”，无法还原名称的历史账套保留原标识。选项不受列表筛选或分页影响。验证见 `backend/tests/sync/test_invoice_accounts.py`。

## 未出库报关单拉取时跳过（2026-10-23）

保存时由 source 按出库准入跳过没有真实报关单号或没有关联子采购单的报关单（及只因它带出的子采购单），详见 [source 说明](../source/README.md)。部分保存模式的逐单结果新增状态 `skipped`（“未出库，已跳过”），`batch.counts.skipped` 单独计数，不计为失败，也不阻止翻页。同步页逐单结果表与汇总文字同步显示。

## 近 14 天同步情况（2026-10-27）

`GET /api/sync/health`（`controller/sync_health_controller.py` → `service/sync_health_service.py`）：按北京时间汇总最近 14 天 NS 报关单、NS 子采购、柠檬云发票三行的每日执行结果。数据来自 `sync_ns_runs`（NS 批次，按 `created_at`）、`sync_runs`（后台批次，按 `started_at`）和 `sync_lemon_runs` 中不属于批次的手动拉票；排队、已拆分的分片不算一次执行。每天的结果由 `policy/sync_health_policy.py` 判定：全部成功、全部失败、成败混合或有部分成功记为部分成功、只有执行中记为执行中、没有执行记为未执行；返回当天执行次数与失败次数。只读，不触发同步。测试：`backend/tests/test_sync_health.py`。

## 进项发票附件

`service/lemon_attachment_service.py` 由应用装配注入 matching 后台任务，使用系统绑定重新核对授权，按原始来源账套和版本读取进项票原件。不会切换同步页的选中账套、写入拉票批次或改变发票版本。见[两版协议与边界](../../../docs/lemon-invoice-sync-plan.md#进项票原件)。
