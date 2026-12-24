# 物流报关两表最终版本同步

依据 2026-12-09《发票系统读取报关最终版本》。本地验证范围见文末，其他环境需分别核实物流应用、侧车、数据库和发票服务。

## 接口契约

发票服务端主动读取 `GET /api/open/v1/customs/declarations`，独立 Bearer 鉴权、基础路径与参数不变。只查询已确认并补齐对应采购抬头真实单号的当前 BR 最终档案，不从旧草稿或整柜单号拼接。

- `containerNo` 精确筛选货柜；`startDate` / `endDate` 可同时填写，按 `containers.loading_confirmed_at` 的实际装柜日期筛选，含起止当天；两项都不传则不按日期筛选。预计装柜日期不参与筛选。`limit` 默认 20、范围 1～100，**本页资料份数不超过 limit**。每轮首页不传 cursor，后续保持全部查询条件并原样传 nextCursor；仍按 hasMore 继续，空页不擅自结束。
- 每份响应新增 nullable `actualLoadingDate`（`YYYY-MM-DD`）。有日期条件时，发票侧复核每份返回日期都在范围内；未返回日期或越界则整轮失败，不把筛选外的资料保存为当前结果。
- `declarationId`、`versionId`、`returnVersionId` 必须为 64 位小写十六进制，后两者相等；versionNo 是正整数。非法、缺失或混合旧版响应使整轮失败，不以 HTTP 200 代表契约通过。
- confirmedAt、publishedAt 校验为带时区 ISO 8601 字符串，原文随快照保存。importedAt、priceEditedAt 本版均为 JSON null；不拿发布时间补历史导入时间。页面分别展示最终版次、确认时间和发布时间。
- rows 为 1～500 行。金额、数量、重量、箱数及体积保留十进制字符串和尾随零，缺失保留 null；辅助字段及未知原始字段保留。不转浮点、不以数量乘单价覆盖总金额。项号和编码保留前导零，资料抬头取外层 customsTitle。
- 真实单号由每个货柜、采购抬头当前版本提供；单号或内容更正应带新 versionId。未发布新版本或清空单号造成的消失，仅在同协议完整轮次成功后进入人工复核，不自动删票、改票、放行或重复开票。

## 报关项来源行（2026-12-11）

最终契约在 `rows[].sources` 增加 PO/箱单来源行：`poLineId` / `packingLineId` 稳定 ID、`purchaseOrderNo`、`customOrderNo`、`supplier`、`skuCode`、`taxIncludedUnitPrice`、`taxIncludedAmount`、`quantity`、`unit`、`allocatedQuantity`。`sources` 可空；历史已发布但尚未重建来源关系的档案返回空数组或 null。发票侧解析后按稳定 ID 保存来源行，报关项与 PO/箱单行为多对一 / 多对多关系，不按品名猜配；无来源明细不等于业务撤销。

发票侧新增 `source_logistics_declaration_sources` 表（迁移 `0076`）保存当前版本来源行，`public.logistics_declaration_sources_by_ids` 提供只读读取；拆分金额按 `allocatedQuantity / quantity` 计算，历史版本来源保留在 `source_logistics_versions.snapshot`。端到端用例、字段口径与验收标准以物流侧《发票系统报关明细链条测试方案》为准。

完整轮次逐份检查 `sources` 的箱单行 ID、PO 号、供应商、数量、单位、分配数量、含税单价和含税金额，PO 行 ID 可空。同单有采购来源时，空 `sources` 的报关项只保留在原始快照和海关比对中，开票诊断、子采购明细及开票任务均跳过该项。整单无来源，或已有来源行的必需字段缺失或无效，仍记入 `invoicingFailed` 并在海关审核时拦截。未变资料也检查，作业保留最多 100 份逐单诊断。

`GET /api/sync/logistics/jobs/{request_id}` 在 `invoicingIssues[].rows` 返回问题行号、报关项号、品名与中文原因。行号从 1 开始，项号保留前导零。明细使用该轮保存的分页快照，历史快照无法唯一定位资料或未返回品名时，页面显示「品名未记录」。列表轮询沿用作业结果，展开明细时才读取快照。

同步保留逐页暂存；整轮成功后在同一短写事务内通过事件保存来源、只在本轮货柜号与实际装柜日期范围内核对消失，并完成作业。任何页失败不覆盖当前来源。旧快照缺少实际装柜日期时不在日期范围内误判为消失。分页不锁定整轮快照，开票前按柜号重新核对；不是可靠增量水位或撤销事件流。

## 配置与部署

发票侧配置 `LOGISTICS_BASE_URL`（不含路径）和 `LOGISTICS_CUSTOMS_API_TOKEN`；后者与物流侧 `INVOICE_CUSTOMS_API_TOKEN` 相同且至少 32 字符。正确旧配置可继续使用。凭据仅在服务端，生产 HTTPS，不提交 Git、发浏览器或打印日志；仅本机开发允许 HTTP。

物流侧若返回 503 `CUSTOMS_FINAL_SCHEMA_REQUIRED`，由管理员审核并人工执行物流项目的 `20261209_customs_final_two_tables.sql`。发票服务不执行物流 SQL，不接入自动迁移。必须分别核实物流应用、MySQL 侧车代码和同一目标环境配置；仅执行 SQL 不会切换旧实现。

发票侧已有 0061/0062 持久表保留，新增 `0067_sync_logistics_protocol`、`0068_source_logistics_protocol`：

1. 0067 添加作业、计划协议代际及核对凭据；停用旧计划，将 queued/running 旧轮次终止为失败并保留游标、分页、统计、历史和说明。不将新版响应续接进旧轮次。
2. 0068 为来源和观察历史标记代际，把旧来源标记待人工核对；不改旧 ID、不清空来源、不将旧资料 is_active 改成撤销，不改票据关联。
3. 部署前检查本仓库迁移链，在发票目标库人工执行 `npm.cmd run db:upgrade`，再重启发票服务。启动不自动迁移，不运行真实 NS 写入作为验收步骤。新旧数据存在时拒绝降级删除协议隔离证据。

## 每日全量扫描（2026-12-14）

在 `/sync/logistics` 的“定时计划”中启用，默认每天北京时间 02:00 一次，可编辑时间。留空回扫天数会从首页扫描全部当前正式资料，覆盖早年装柜、近期补号的来源。已有天数不会自动改动，清空并保存即可改为全量。指定 1～366 天时，仍按 `0078_sync_logistics_loading_dates` 在触发时冻结含执行当天的实际装柜日期范围。手动按柜号、日期补拉保留。服务进程需持续运行，物流应用、MySQL 侧车与数据库须可用。

升级发票库到 `0095_source_logistics_basis` 后重启发票服务。按页锁定本地来源，仅对完整摘要有变化的资料读取旧快照。有效资料同版同内容，或仅切换[普通行默认开票标记的等价表示](../backend/modules/source/README.md#报关项来源行2026-12-11)时，只更新出现标记，保留原明细和复核状态。赠品类型、是否需要开票发生实质变化时须复核。重复 ID 或后续页失败时整轮不对账。

| 观察结果 | 当前来源 | 历史与复核 |
| --- | --- | --- |
| 首次出现、正式版本 ID 变化 | 保存快照与明细 | 新增业务历史；开票字段变化时待复核 |
| 同版内容变化 | 刷新当前快照与明细 | 保留原正式历史，另记 refreshed；开票字段变化时待复核 |
| 成功扫描后未返回 | 置为失效，保留明细 | 记 missing 待复核，持续缺失不重复记 |
| 同版恢复 | 恢复有效，内容相同不写明细 | 记 restored；开票字段未变时清除消失标记，并恢复原开票依据和任务 |

开票字段范围与恢复规则见 [review 模块](../backend/modules/review/README.md#物流重新同步对审核与任务的影响2026-12-23)（0095 起）。

`source_logistics_checks` 只记同版变化与失效的复核线索。原观察历史原样保留。作业 `updated` 包含正式换版、同版刷新和恢复，`missing` 仅计当轮新增失效。

两表最终版的已完成作业在执行记录响应 `result.unchanged` 返回本轮已读取、已存在且内容未变的资料份数。该计数读取历史作业已有统计，无需重新同步。开票资料问题仍逐份检查，可能与未变更资料重叠。

## 旧身份切换

稳定身份算法已改变，不能靠报关号、名称或相同 ID 自动覆盖旧资料；偶遇同 ID 不同协议也会拒绝覆盖。来源和执行记录保留 returns-v1 / customs-final-v2 标签。

- 旧来源仍可查询原文和历史。新版完整查询只核对 customs-final-v2 来源的消失，尚未转换的旧资料不被判作撤销。
- 若存在旧来源，全量手动查询与启用每日全量计划先被后端阻止；可按柜验证新版。先在物流侧确认一个柜、一个抬头并补真实单号，再检查新字段、单号、明细及版本变化。
- 管理员完成人工关联和开票情况核对后，在“旧来源切换核对”中提交审核依据及明确确认。服务器复核身份、旧资料摘要和活动轮次，持久记录确认人、时间、依据与审核范围；范围变化后确认失效。
- 该确认仅记录已经完成的外部人工审核，**不自动完成 ID 映射、不迁移票据关联、不清除逐份来源待复核状态、不自动启用计划**。存在旧来源时首次观察到的新 ID 仍标记待人工核对，不直接成为再次开票依据。完成审核后需另行保存启用新版计划。
- 旧来源在海关归属读取中显示待核实，与 NS 同号仍阻断任意选择；不把旧资料冒充当前两表最终版。

## 发票侧接口

全部要求登录、数据同步页面授权及当前系统管理员；服务密钥身份不能提交操作。原路径保留：

| 接口 | 请求与响应 |
| --- | --- |
| GET /api/sync/logistics/plan | 原 plan、pull/save 和配置状态，新增 protocol、plan.pauseReason、cutover（旧来源份数、摘要、是否需要/已经确认、审核凭据） |
| PUT /api/sync/logistics/plan | `{revision,enabled,times?,lookbackDays?}`。时点默认 `["02:00"]`，允许 1～8 个不重复时点。天数省略或 `null` 表示全量，指定天数限 1～366。启用须管理员、配置就绪且旧来源已核对，返回最新配置 |
| POST /api/sync/logistics/jobs | {requestId,containerNo,limit,startDate?,endDate?}；两个日期同时填写或都省略，冻结 protocol 和查询范围，从首页开始；旧请求编号拒绝跨代复用 |
| GET /api/sync/logistics/jobs | 原分页结构，记录新增 protocol/protocolLabel；旧轮次和暂存不删除 |
| GET /api/sync/logistics/jobs/{request_id} | 读取原轮次状态，不自动重发 |
| POST /api/sync/logistics/cutover/confirm | {requestId,legacyDigest,reviewed:true,reference}；仅保存人工审核依据，不自动启用计划；范围已变或有活动轮次返回 409 |
| GET /api/source/logistics/declarations | 原柜号筛选分页，新增协议、最终版次和确认/发布时间投影，不批量加载商品明细 |
| GET /api/source/logistics/declarations/{id} | `declaration` 当前来源，`history` 历史快照，`checks` 复核记录（id、kind、version_id、job_id、created_at） |

上游 400 INVALID_ARGUMENT、401 UNAUTHORIZED、503 API_NOT_CONFIGURED / CUSTOMS_FINAL_SCHEMA_REQUIRED / SERVICE_UNAVAILABLE 映射为安全中文错误。旧 CUSTOMS_DECLARATION_SCHEMA_REQUIRED 明确提示仍在运行旧实现，不引导继续执行旧 SQL。不回显上游完整正文，API 响应 no-store。

## 验证边界

专项测试覆盖新版样例 nullable 时间、时区、严格 ID 和版本、尾随零、1～500 行、份数上限、旧响应拒绝、分页与恢复、旧计划/轮次阻断、旧来源不被撤销、人工审核与范围变化、重复读取幂等及升级时保留旧证据。MySQL 并发需专用隔离库验证，不能用 SQLite 替代。

2026-12-14 本机发票库已升级至 0084。隔离 MySQL 8.4 联调使用物流项目的草稿、确认、补号、查询代码和发票同步服务。测试用合成货柜及箱单数据，未修改物流业务库。覆盖草稿反复修改、确认未补号、补号、同版重复扫描、正式更正、清空单号、老柜补号以及第二页注入失败。

发票侧回归入口为 `backend/tests/sync/test_logistics_sync.py`、`test_logistics_final_contract.py`、`test_logistics_mysql.py` 和 `frontend/tests/ns-plan.test.mjs`。MySQL 并发测试须配置专用测试连接。

本机另行通过物流应用和侧车读取当前正式资料。其他环境上线前仍须单独验证鉴权、表结构、来源映射和管理员权限。
