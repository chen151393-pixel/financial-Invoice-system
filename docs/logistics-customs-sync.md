# 物流报关两表最终版本同步

依据：2026-12-09《发票系统读取报关最终版本》。本地代码已适配两表契约、协议切换保护和页面；本次未升级现有业务库，也未将物流应用、侧车或发票服务部署与真实联调标记为通过。只在隔离测试库验证迁移和保存。

## 接口契约

发票服务端主动读取 `GET /api/open/v1/customs/declarations`，独立 Bearer 鉴权、基础路径与参数不变。只查询已确认并补齐对应采购抬头真实单号的当前 BR 最终档案，不从旧草稿或整柜单号拼接。

- `containerNo` 精确筛选货柜；`limit` 默认 20、范围 1～100，**本页资料份数不超过 limit**。每轮首页不传 cursor，后续保持柜号条件并原样传 nextCursor；仍按 hasMore 继续，空页不擅自结束。
- `declarationId`、`versionId`、`returnVersionId` 必须为 64 位小写十六进制，后两者相等；versionNo 是正整数。非法、缺失或混合旧版响应使整轮失败，不以 HTTP 200 代表契约通过。
- confirmedAt、publishedAt 校验为带时区 ISO 8601 字符串，原文随快照保存。importedAt、priceEditedAt 本版均为 JSON null；不拿发布时间补历史导入时间。页面分别展示最终版次、确认时间和发布时间。
- rows 为 1～500 行。金额、数量、重量、箱数及体积保留十进制字符串和尾随零，缺失保留 null；辅助字段及未知原始字段保留。不转浮点、不以数量乘单价覆盖总金额。项号和编码保留前导零，资料抬头取外层 customsTitle。
- 真实单号由每个货柜、采购抬头当前版本提供；单号或内容更正应带新 versionId。未发布新版本或清空单号造成的消失，仅在同协议完整轮次成功后进入人工复核，不自动删票、改票、放行或重复开票。

同步保留逐页暂存；整轮成功后在同一短写事务内通过事件保存来源、核对消失和完成作业。任何页失败不覆盖当前来源。分页不锁定整轮快照，开票前按柜号重新核对；不是可靠增量水位或撤销事件流。

## 配置与部署

发票侧配置 `LOGISTICS_BASE_URL`（不含路径）和 `LOGISTICS_CUSTOMS_API_TOKEN`；后者与物流侧 `INVOICE_CUSTOMS_API_TOKEN` 相同且至少 32 字符。正确旧配置可继续使用。凭据仅在服务端，生产 HTTPS，不提交 Git、发浏览器或打印日志；仅本机开发允许 HTTP。

物流侧若返回 503 `CUSTOMS_FINAL_SCHEMA_REQUIRED`，由管理员审核并人工执行物流项目的 `20261209_customs_final_two_tables.sql`。发票服务不执行物流 SQL，不接入自动迁移。必须分别核实物流应用、MySQL 侧车代码和同一目标环境配置；仅执行 SQL 不会切换旧实现。

发票侧已有 0061/0062 持久表保留，新增 `0067_sync_logistics_protocol`、`0068_source_logistics_protocol`：

1. 0067 添加作业、计划协议代际及核对凭据；停用旧计划，将 queued/running 旧轮次终止为失败并保留游标、分页、统计、历史和说明。不将新版响应续接进旧轮次。
2. 0068 为来源和观察历史标记代际，把旧来源标记待人工核对；不改旧 ID、不清空来源、不将旧资料 is_active 改成撤销，不改票据关联。
3. 部署前检查本仓库迁移链，在发票目标库人工执行 `npm.cmd run db:upgrade`，再重启发票服务。启动不自动迁移，不运行真实 NS 写入作为验收步骤。新旧数据存在时拒绝降级删除协议隔离证据。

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
| PUT /api/sync/logistics/plan | {revision,enabled,times}；停用可保存，启用须配置就绪且旧来源核对已确认；不会沿用旧计划自动启用 |
| POST /api/sync/logistics/jobs | {requestId,containerNo,limit}；冻结 protocol，从首页开始；旧请求编号拒绝跨代复用 |
| GET /api/sync/logistics/jobs | 原分页结构，记录新增 protocol/protocolLabel；旧轮次和暂存不删除 |
| GET /api/sync/logistics/jobs/{request_id} | 读取原轮次状态，不自动重发 |
| POST /api/sync/logistics/cutover/confirm | {requestId,legacyDigest,reviewed:true,reference}；仅保存人工审核依据，不自动启用计划；范围已变或有活动轮次返回 409 |
| GET /api/source/logistics/declarations | 原柜号筛选分页，新增协议、最终版次和确认/发布时间投影，不批量加载商品明细 |
| GET /api/source/logistics/declarations/{id} | 当前完整快照与本地观察历史，包括全部新版本、时间和辅助字段 |

上游 400 INVALID_ARGUMENT、401 UNAUTHORIZED、503 API_NOT_CONFIGURED / CUSTOMS_FINAL_SCHEMA_REQUIRED / SERVICE_UNAVAILABLE 映射为安全中文错误。旧 CUSTOMS_DECLARATION_SCHEMA_REQUIRED 明确提示仍在运行旧实现，不引导继续执行旧 SQL。不回显上游完整正文，API 响应 no-store。

## 验证边界

专项测试覆盖新版样例 nullable 时间、时区、严格 ID 和版本、尾随零、1～500 行、份数上限、旧响应拒绝、分页与恢复、旧计划/轮次阻断、旧来源不被撤销、人工审核与范围变化、重复读取幂等及升级时保留旧证据。MySQL 并发需专用隔离库验证，不能用 SQLite 替代。

本次已在本机 test 库手动执行 0067/0068，复核协议字段齐全，五张物流表仍为零条；新版配置与来源分页服务只读验证通过，未启动同步任务或开票。当前库版本为 0068_source_logistics_protocol；工作区另有人员分工迁移 0069，尚未在本次执行，完整应用启动还须与该模块部署协调。

前端构建、类型、lint 及 344 项前端测试通过；相关后端回归 77 项通过、11 项因未配置专用 MySQL 测试库跳过。隔离合成数据预览检查了桌面、390 像素窄屏、版本与时间展示、金额精度、人工核对确认、计划保持停用，以及弹窗 Escape 关闭和焦点返回。未用真实单据执行上述页面操作。后续全仓后端 lint 出现人员分工等并行改动的导入排序问题，物流专项 lint 另行检查。

本次使用已配置域名和密钥只读请求柜号 1852，仍返回非标准 401，缺少约定的 UNAUTHORIZED 错误码；不能据此认定密钥匹配或两表部署完成，需核对物流开放接口的登录拦截和实际应用、侧车版本。未保存任何上游资料。本次未完成两表真实接口联调，物流侧结构、应用和侧车部署仍需分别验收。
