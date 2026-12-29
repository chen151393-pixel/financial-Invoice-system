# source 模块：来源数据

电商财务核对先读取当前来源是否存在有效采购行。完成审核状态筛选与分页后，通过 `ecommerce_review_purchase_counts` 批量读取当前页完整单据的采购单数和行数。

来源表中未启用的 `source_parent_orders.source_status`、`source_purchase_order_lines.parent_line_id` 由 `0093_source_empty_columns` 清理。迁移发现历史值时会中止。母采购单身份、原始版本和行级追溯继续按来源规则读取。

## 采购合同印章

系统管理员在「系统 → 人员与权限 → 采购合同印章」按合同需方全称上传或更换 PNG。配置由迁移 `0082_source_contract_stamps` 存入业务库，保存时核对版本。仅管理员可以读取配置和原图。图片须为静态 PNG，最大 2 MB，边长不超过 1600 像素。

生成采购合同按需方全称精确取章。电商的预览、下载及通知附件共用生成规则，缺章时输出无章合同，预览显示提示。外贸优先使用已配置的章，仍支持原有三个抬头的同名 NS 或底板印章。更换配置只影响之后生成的文件，历次已归档文件和已提交附件保持原样。销售合同仍在结汇模块维护其印章。

电商合同由 `ecommerce_contracts` 按采购行实时生成。传入 `expected_lines` 时逐单核对有效采购行 ID 集合。`ecommerce_contract_rows` 按同一规则返回合同行及原采购单、SKU 和分配明细。`ecommerce_contract_preview` 仅从内部生成的 XLSX 读取文本、数值、合并区域及内嵌印章，不接收用户上传文件。印章的单元格、偏移和尺寸取自文件锚点，与下载文件一致。能预览合同的人员可以看到该合同的印章图片，印章配置及原图仍仅管理员可读。

电商双审沿用同一建单和复核流程。同一回执的子采购单全部核实后发布一次 `EcommerceInvoicingReady`。比对上下文以物流采购抬头作为购买方名称，电商来源摘要增加物流单据 ID 和含税单价。外贸来源摘要口径不变。只读门面 `logistics_basis_versions` 返回有效物流单据的环境、版本、摘要与报关号。

业务归属只读门面（2026-12-09）：`customs_origins_by_number(connection, numbers, logistics_scope=...)` 返回报关号对应的唯一来源系统、业务线和本地主键，NS 固定外贸、当前环境有效物流固定电商；无来源和多候选不猜测。抬头/供应商仅用于业务查询，不承担来源身份；物流不同分组不自动合并。`logistics_job_numbers` 返回本轮资料关联的当前及历史报关号，供 review 在整轮事务内刷新归属。均只读本模块表，不改变物流同步分页或版本规则。

## 物流最终回传来源（2026-12-09）

两表协议适配：新旧来源与观察历史分别标记 `customs-final-v2` / `returns-v1`，完整新版轮次不会将尚未转换的旧资料标成撤销。保存 `versionId/versionNo/confirmedAt/publishedAt` 及 nullable 兼容时间的完整原文；旧来源只供人工核对，归属读取不冒充当前最终版。`public.logistics_legacy_state` 为 sync 提供旧来源审核范围摘要，不自动迁移身份或修改票据关联。新增列由 0068 迁移维护；本机 test 已执行，其他环境须分别核验。

## 报关项来源行（2026-12-11）

审核恢复：电商放行前，source 在同一审核事务核对当前快照并重建不一致的结构化来源投影，解决快照有 `sources` 而来源表为空的历史断点；不请求上游、不更改快照或观察版本。逐单核实已有电商采购与当前来源，匹配时复用采购行并再次发布就绪事件，由 task 幂等补齐任务；不再因“已有任一采购单”直接跳过整个来源。缺必需字段、空明细或既有采购内容变化时拒绝并回滚。新单以物流报关单和电商供应商 ID 唯一定位，单号为 `EC-物流来源主键-供应商ID`。采购抬头按物流环境与完整名称独立建档。历史 PO 身份只在主体及明细一致时沿用。

物流最终版 `rows[].sources` 保存汇入报关项的 PO/箱单行，包括稳定标识、供应商、PO 号、单价、含税金额与分配数量。版本 ID 与快照摘要都一致时按页更新出现标记，不替换 `source_logistics_declaration_sources`。首次同步、正式换版或同版内容变化才重建当前明细。`logistics_declaration_sources_by_ids` 按来源主键读取。空 `sources` 不等于撤销。

报关行的 `extraType`（含赠品标记）和 `invoiceRequired`（是否需要开票）按项号参与开票字段比较。仅整单所有行均省略这两个字段，和整单所有行均显式返回 `extraType: null`、`invoiceRequired: true` 两种表示等价。同版仅在两种表示之间切换时保留原快照、摘要和明细。部分行补字段、仅补一个字段、空串及数字 1 均不能代替整单默认值。标记变化时沿用[重新审核和任务保护规则](../review/README.md#物流重新同步对审核与任务的影响2026-12-23)。

`policy/logistics_invoicing_policy.py` 统一诊断开票必需的来源子字段；同步结果记录逐单问题，原始快照仍保存。海关审核提交及电商子采购生成均复核当前快照，缺字段时拒绝生成任务，不再按柜号和申报单价兜底。缺稳定 ID 的来源行只留在原始快照中供核对，不写入来源行表。

来源身份为环境摘要＋`declarationId`，不同抬头不按报关号合并。首次同步与正式版本 ID 改变才在 `source_logistics_versions` 追加快照和推进 `revision`。完整轮次的消失、同版恢复和同版内容变化在 `source_logistics_checks`（0084）单独留痕，保留人工复核，不复制商品明细。消失仅标记失效，原有历史不改写。`version_id`、`content_sha256` 始终对应完整快照；`basis_version_id`、`basis_sha256`（0095）只在 `invoicing_fields` 比较出开票字段变化时更新，审核、依据和通知门面读取后者。只有开票字段变化才新增“待人工复核”标记，因消失产生的标记随资料原样返回清除。`public.logistics_run_counts` 合并两类记录统计。接口与联调见[物流同步说明](../../../docs/logistics-customs-sync.md)。

电商子采购合同由 `service/ecommerce_contract_service.py` 实时生成 XLSX，供任务预览、下载及通知使用。task 从 review 的只读门面取得当前审核对应的出口合同号，随任务行范围传入 `ecommerce_contracts(connection, order_ids, contexts=..., expected_lines=...)`。source 核对采购单的物流来源、环境、真实报关号及采购行，并用出口合同号填请购单号。订单编号取物流原始 PO，优先 PO 格式的自定义订单号，多个去重后以顿号连接。所有 PO 可解析出同一日期时，表头和双方签署栏填写同一签订日期，交货期按签订日期顺延一个自然月，当月无对应日期时取月末。需方名称取物流采购抬头，地址、经办人和电话使用电商统一资料，地址单行显示。供方代表栏保留，移除括号中的签字、盖章提示。合同明细合计与按需方精确选章规则继续共用。

## 子采购合同本地 Excel（2026-12-02）

`service/contract_service.py::SubpoContractSource.download(number, supplier, declaration)` 通过现有 NS Record REST 和 SuiteQL 只读取数，在本地填充用户提供的原生 XLSX 合同底板；不调用合同 PDF，不新增或修改 NS 脚本。

- `templates/subpo_contract.xlsx` 来自用户采购合同样例，保留字号、列宽、样品及发货要求、付款与其他条款、需方联系方式、内嵌绎色印章、A4 纵向、80% 缩放及页边距。已清除样例供应商、编号、商品、数量、金额及日期；来源和底板 SHA-256 记录在 `subpo_contract_origin.json`。旧 HTML 两份模板已移除，避免维护两套导出。
- `integrations/netsuite/subpo_contract.py` 校验子采购、供应商、报关、母采购及明细归属，完整分页只读取数；不再读取 NS 型号用于填合同。包装方式暂无核实来源，保持空白。
- `policy/contract_line_policy.py` 按已审核的实际海关行组织商品名称、规格型号、成交数量和成交单位，型号缺失留空；同名商品不跨海关行合并。采购金额仍取 NS 子采购明细含税金额，并与已同步来源核对，按明确行关联归入海关行；可核实的拆分按数量比例分摊到分、末行承接尾差，合计必须等于采购金额。多对多有歧义、混入其他子采购、缺行或来源变化时拒绝生成，不取海关销售金额或按名称猜测价格。单价为对应采购金额除以海关成交数量，展示两位小数，不能反乘展示单价改写实际金额。
- `policy/contract_excel_policy.py` 仅支持已核实人民币母采购。“请购单号”取当前海关回执出口合同号，多个以顿号连接。task 的 `contract_context_reader.py` 通过 source/review 门面核对账套、NS 报关内部 ID、真实海关号、来源摘要和当前海关审核版本，由 app 注入 source；缺失、重号、错账套、无回执或当前回执尚未审核时明确失败。
- “采购单号”包括主母采购和本合同明确商品身份对应报关行的其他母采购号，按内部 ID 核实、编号去重后以顿号连接。`integrations/netsuite/contract_references.py` 逐张通过 Record REST 核对供应商、公司和币种；不带入其他商品或供应商的采购号，关联数据不完整时拒绝。只扩展编号展示，不扩展本合同金额或合并其他子采购。双方签订日期取北京时间生成当天；交货日期仍取主母采购 `dueDate`，星期随交期计算。
- `mapper/contract_excel_mapper.py` 直接填充原生 XLSX，不经其他表格库二次保存。沿用 P291 底板的字体、字号、列宽、对齐、合并、条款和打印设置，底板及来源摘要见 `subpo_contract_origin.json`。发件人保持 B/C/D 分列和 D:H 合并说明，底部字体行高不变。明细及顶部编号按需增加行高，签章锚点随明细顺延。同一生成日和来源的重复输出字节一致；跨日生成不能绕过已登记文件的首次身份与摘要保护。
- 绎色使用附件内嵌印章和需方联系方式；毅鑫、绎视按各自文件名读取 NS 合同专用章，校验当前账套、文件身份、大小与 PNG 格式，不转发 M2M 令牌或跟随跳转。去除图片白底后按原像素比例放入原签章区域，不拉伸；读取失败明确报错，不能套用绎色章。图片内嵌文件，可离线查看。
- 返回 `ns_id/environment/filename/extension/format/content`，`extension=.xlsx`、`format=xlsx`。task 复用归档与企微附件流程；原 `.pdf`、`.xls` 历史文件不替换，未归档旧记录的首次来源与摘要保护不变。本次没有表结构迁移，报关资料接口保持原样。

原 NS 明细口径曾在正式账套 `5939865` 只读取样 `YE-CY20260813-P265-1`，核对数量 241、型号 220V、单价 70.56、金额 17004.00；该结果作为历史记录，不代替当前海关行口径验收。当前规则使用隔离数据验证实际海关行关联、截图 F199 六行合两行及三家公司印章，并用含毅鑫章样例检查版式；未批量重生成真实合同，未写 NS 或真实共享盘，尚未在 Excel/WPS 原生程序中验收打印。隔离验证见 `tests/source/test_contract_excel.py`、`test_contract_customs_lines.py`、`test_contract_context_sqlite.py`、`test_contract_template.py`、`tests/test_local_contract_excel.py`。

## 批量只读来源（2026-11-26）

公开门面 `snapshots(connection, declaration_ids)` 返回 `{ID: 完整来源}`，缺失 ID 不出现在结果中；单张 `snapshot` 与 `DeclarationService.details` 复用同一组装逻辑，后者仍按传入顺序保留缺失项 `None`。有效关联、采购行顺序、母采购单位、最新依据与内容摘要口径不变。最新依据批量按来源身份选最大主键，再取 JSON 正文，避免正文参与排序。

`workbench_line_labels(connection, line_ids)` 只返回子采购行的供应商名称与单号（含停用记录），用于任务工作台展示；不生成也不替代比对摘要。`declarations_by_number` 批量读取报关行，保留重号与单位、币种规则。全部复用调用方连接，不跨请求缓存。验证见 `tests/test_navigation_query_performance.py` 与 `tests/source/test_raw_records*.py`。

海关列表用 `snapshots_for_digest` 读取计算审核摘要所需的来源字段，跳过子采购原文、销售辅助数据和母采购单位依据。提交审核继续读取锁定的完整快照。

## 任务组合搜索门面（2026-10-28）

`SourceDirectory.search_task_filters` 按 `declaration_no` 返回外贸 `trade_ids` 和有效物流来源 `logistics_ids`，按 `container_no` 返回有效物流来源 `container_ids`。按 `company_name` 分别查找采购公司 `company_ids` 和有效物流抬头 `logistics_title_ids`。按 `supplier_name` 返回 `supplier_ids`，按 `purchase_order_no` 返回 `order_ids`。未填写返回 `None`，无匹配返回空列表。由本模块 DAO 查询，SQL 通配符按普通字符转义。开票跟进使用对应业务线的来源主键筛选。

架构 v2 第 4a 步新建。负责从 NS 读取报关单、子采购单及关联依据，保存到新表 `source_*`，并向其他模块提供只读门面。表结构见[数据库设计](../../../docs/architecture/database.md)第 4.1 节。

**2026-10-15 已实现补强**：现有 `0004` 母单币种继承保留；已补继承所依据的原始版本引用、真实无母单与查询失败的区分，以及母单变化对全部相关审核的失效传播，详见数据库第 10.1、10.2 节。异常人工核实归 review，不向 source 或 NS 回写人工选定币种。

## 职责

- 供应商账单只读查询：`POST /api/source/vendor-bills/query` 接收 `vendorId`（NS 供应商内部 ID）和 `purchaseOrderIds`（1–20 个不重复的母采购内部 ID），调用独立版本 3 RESTlet，按母单返回全部可见账单、金额、有效明细合计及中文问题提示。不再依赖 `VendorInvoice.getData`，不接受旧 `vendorCode`、`purchaseOrderNo` 参数。`vendor_bill_query_service.py` 不连接业务库、不生成分配或审核结论，始终返回 `writeback.allowed=false`。身份应分别取 `source_suppliers.ns_internal_id` 与 `source_parent_orders.ns_internal_id`，不能传本地主键或单号；policy 负责账套、分组完整性、账单身份及 Decimal 金额核验。接口、配置与抽样工具见[接入说明](../../../docs/ns-vendor-bill-query.md)。NS 只读查询已用帝奇母单通过端到端样本校验；远程脚本修订 `2026-10-28.3` 已合入，本次未核实线上修订号。

- NS 逐行关联追溯：来源同步内部复用共用脚本及查询校验。采购报关联查网站页面及 `POST /api/source/pl-comparison` 已移除，不影响同步、财务核对和 NS 原 Suitelet。
- 来源保存：同步页按页读取 NS，完整补齐基础明细、关联子采购和 PL 名称后，在一个短事务内保存；精确追溯缺失单独标记。2026-10-16 取消本地累计 300 条详情及单类关联记录限制，超过后继续分页读取；详情任务保持固定并发，整批全部读取成功后才入库。
- 关联维护：报关单—子采购单关联、依据状态（`relation_status`）、展示内容摘要（`content_sha256`）。
- 同步保存最后发布 `SourceChanged`（即使采购行列表为空也发布）。review 订阅方在同一事务登记账套重算请求；事务提交后由后台计算财务申报幅度和列表快照。按账套覆盖共享销售汇率、关联改挂和子采购变化；不会等待财务计算再结束 NS 保存。
- 只读门面：报关单分页、完整内容、审核确认期间的账户锁（供 review 模块使用）。
- 报关行展示：`customs_display_mapper.py` 按原生明细键读取同一来源快照的 `custrecord_swc_purachse_no`，补充 `parent_order_no`（采购订单编号）；货源地沿用已保存的 `origin_place`（`custrecord_swc_goods_place`）。原始字段已保存的历史记录无需重新拉取；不从关联子采购推断报关行母单，也不改变审核摘要。

- 报关资料门面 `SubpoContractSource.download_declaration` 返回 `{ns_id, environment, files}`；文件含 `content`（字节）、`format`（`pdf` / `excel_xml`）、`extension`（`.pdf` / `.xls`）。Excel XML 仅用于报关单与发票，适配器负责校验，task 负责归档。

## 目录

| 层 | 文件 | 说明 |
| --- | --- | --- |
| service | `storage_service.py` | 同步保存编排：账户锁、读取 NS、映射、写入 |
| | `parent_reference_service.py` | 事务外核实 REST 缺失的母单引用，保留独立查询证据 |
| | `link_service.py` | 保存后维护关联、依据状态、内容摘要；标记受影响但未同步的报关单 |
| | `declaration_service.py` | 报关单完整内容读取、分页、审核用账户锁 |
| | `ns_reader.py`、`relation_reader.py`、`relation_matcher.py` | 读取 NS 记录、关联依据、v3 整单关联（由 business 移入） |
| | `pl_comparison_service.py`、`contract_service.py` | 同步内部 NS 追溯校验、子采购合同只读取数与本地 Excel 生成 |
| dao | `document_dao.py` | 单头 + 明细保存规则（子采购单、报关单共用） |
| | `purchase_order_dao.py`、`customs_declaration_dao.py`、`customs_purchase_link_dao.py` | 各表查询与写入 |
| | `supplier_dao.py`、`company_dao.py`、`parent_order_dao.py`、`raw_record_dao.py` | 主数据、母采购单头、原始数据（同步锁在 `core/named_lock.py`） |
| entity | 10 个文件，一张表一个 | 与迁移 `0001_baseline`、`0002` 一致（`test_schema_entities.py` 比对） |
| mapper | `storage_mapper.py`、`bundle_mapper.py` | NS 记录 → 新表行；配置键 → 新列；逐单错误定位和原始证据保留 |
| | `ns_fields.py` | NS 字段取值、Decimal 安全转换 |
| policy | `ns_config.py`、`relation_policy.py`、`local_relation_policy.py` | 字段映射配置、v3 完整性规则、本地行定位规则（由 business 移入） |
| | `content_digest.py`、`currency_policy.py` | 内容摘要、子采购单币种规则（名称规范化在 `core/names.py`） |
| | `admission_policy.py` | 报关单准入（已出库）：有真实报关单号且有关联子采购单（2026-10-21 业务确认） |

## 同步明细批量读取（2026-10-19）

- 2026-10-28 修复子采购报关单位：`custrecord_swc_subpo_item_bgunit` 按引用读取 `id/refName`，保存 NS 中文显示名。此前按普通值读取可能只保存 `20`，被本地通用字典误显示成“片”；5939865 的该字段实际 `20` 显示为“卷”。不全局重定义编号 20，不变更管理员单位字典。历史受影响单据须重新同步，再按来源变化流程重新审核冻结依据；不直接改写已审核快照。本次无需修改 NS 脚本或数据库结构。

- 已支持的报关、子采购明细映射先按原父引用查询完整 ID 列表，再每批最多 300 个 ID 使用 SuiteQL 读取配置的展示/保存字段与逐行定位必需字段，不再逐条下载完整明细记录。超过 300 条继续分批，不截断；单头仍走原 REST 读取。
- 字段清单归 `policy/line_read_policy.py`；`integrations/netsuite/record_projection.py` 只负责已授权记录的字段投影和传输。保留原生行 ID、父单、PL、公司、货源地、商品、母采购行、销售行、履行引用与有效状态，继续执行现有 Packing、母采购行及 v3 追溯规则，不降为仅整单关联，也不按品名猜配。
- 引用恢复为原有 `id/refName` 形状；数值按 Decimal 解析，源空字段保留缺字段语义，由原映射规则决定拒绝或允许缺失。未知记录或字段映射使用原详情通道；商品引用用作展示字段时也保留原通道，避免 SuiteQL 与 REST 显示名差异。已进入批量通道后发生权限、超时、分页、漏行或身份异常时明确失败，不自动逐条重发。
- 部分成功模式仅在同一页的报关组之间复用已核实的 PL 名称，下一页或重同步重新读取；单据、明细、成员范围、币种和逐行依据不使用跨组缓存。原始快照中的明细只包含本次实际读取字段，业务内容摘要仍基于原有字段和关联计算。
- 验证见 `backend/tests/source/` 与 `test_sync_optimization.py`、`test_sync_large_batches.py`、`test_sync_partial_save.py`。覆盖逐行关联/审核摘要等价、精度、完整性、组失败隔离和新页重新读取。无需部署新的 NS 脚本，沿用当前 SuiteQL 只读权限；其他账套的字段可见性仍须验证。

协议参考：[Oracle SuiteQL REST 查询](https://docs.oracle.com/en/cloud/saas/netsuite/ns-online-help/section_157909186990.html)。

2026-10-19 真实只读样本：对 CD000839、CD000840 的 3 条报关明细、9 条子采购明细，新旧基础读取的业务映射结果相同；HTTP 请求从 22 次降至 12 次，单次对照耗时为 11.08 秒与 6.45 秒。此测量仅覆盖单头已取得后的基础数据补齐，不含原始行/v3追溯、币种读取及数据库保存，不代表完整同步固定提速比例；没有写入 NS 或业务库。

## 部分保存整页一次读取（2026-10-19）

- 原部分保存模式先按报关关联组拆分，再对每组重复执行整条 NS 读取链（报关明细、反查子采购、PL、母单核实、原始行、Packing、销售/母采购行、v3 比对、母单单头）。20 组一页约需 250–300 次串行 NS 请求，这是线上单批 120 秒级耗时的主要来源（按代码路径估算，未在真实 NS 计时）。
- 现在 `PartialSyncService` 先对整页调用一次 `StorageService.read_bundle`，再由纯转换 `mapper/group_bundle.py` 按 NS 反查的报关—子采购成员关系拆成关联组，每组仍单独 `commit`（映射校验 + 短事务写入）。映射或写入失败只影响本组；2026-10-30 起数据库结果不明也仅标记本组待核实并跳过，连接和账户锁可恢复时继续后续组与分页，不重发当前异常组。
- 整页读取遇到业务错误（任一组的读取、追溯或核实失败）时，记录 `ns_sync_whole_page_fallback` 日志后改为原逐组读取，保持“失败只影响本组”；此时比原来多一次整页尝试。
- 母单缺失提示改由 `policy/parent_reference_policy.py` 的 `missing_parent_warnings` 按组生成，避免整页提示串组。单头仍为 REST 整条读取，实际落库字段按下文保存规则选择。
- 验证：`tests/source/test_line_batch_save.py` 断言 20 组一页的列表查询从 60 次降至 3 次、明细批次从 40 次降至 2 次；`tests/sync/test_sync_timing.py` 覆盖整页读取失败回退逐组；`test_sync_partial_save.py` 覆盖组失败隔离、提交后响应丢失、事务回滚及连接/锁恢复；`tests/sync/test_ns_plan.py` 覆盖异常组后的下一页仍执行。

### 单组异常后继续（2026-10-30）

- 同组读取、校验或保存的 `ApiError` 记录为 `failed`，数据库异常保守记录为 `unknown`；异常组不计入确认成功数、不在本次循环中重试。整页预读与逐组回退两条路径使用同一处理。
- 继续前清理遗留事务并核实账户命名锁；连接失效后允许重连，但必须重新取得账户锁。连接不可用或锁已被其他操作占用时返回 `interrupted`，保留已确认结果和剩余未处理数，不能无锁继续。
- 可继续的批次只要包含失败或待核实项即为 `partial`，`canContinue=true`；未知结果保留待核实提示，不冒充成功。MySQL 重连后锁归属与竞争测试位于 `test_sync_ledger_lock_mysql.py`，需专用测试 MySQL 才能验证。

## 保存规则

- 按 NS 账套 + NS 内部 ID 识别单据；来源修改时间早于已保存版本、或记录类型变化时拒绝覆盖，整页回滚。
- 明细按稳定行键（`<NS 行记录类型>:<行 ID>`）更新；本次未返回的明细置为无效，不删除。
- 字段映射沿用服务器配置 `NETSUITE_PL_LOOKUP` 的 `storage_fields` 键名，对应新表列见 `mapper/storage_mapper.py` 的 `FIELDS`；默认缺字段、超长、精度不符时拒绝整页；规格型号缺失、子采购含税单价缺失、已核实无母单及单价展示精度例外见对应章节。
- **开票口径**：子采购行 `unit` / `quantity` 取配置键 `unit_name` / `quantity`。按 2026-10-10 的决定，`unit_name` 应映射到 NS `custrecord_swc_subpo_item_unit`（采购单位）；报关单位另存 `declared_unit`。
- 供应商取子采购单上的 NS 供应商引用；采购公司取 `company_record_type` 记录（身份为 `类型:ID`）；申报主体记录类型未配置，身份前缀为 `declarant:`，与采购公司分开。
- `source_raw_records` 保存本地业务映射、计算、离线重建和来源核对需要的字段。单据保留已配置的业务字段、来源行身份、关联引用和金额原值，额外的 REST 链接与无关字段在入库前裁剪。有效字段相同不另存一版。
- 关联依据保留原始报关行、Packing 归属和数量、采购行链接、有效母采购商品行及核对诊断。子采购行只在自己的来源快照保存，原始报关行直接保留 Packing 引用。v3 关联结果用于当次校验，持久化摘要、状态、原因与请求身份。

## 原始行追溯与基础保存（2026-10-16）

- 同步配置不再以原始报关行 RESTlet、PL v3 RESTlet 已配置作为保存前提；数据库、基础字段映射及记录读取权限仍须满足。
- 未配置原始行接口，或该接口返回同账套、契约版本 1 的明确错误 `RAW_SUBLIST_UNAVAILABLE` / `RAW_FIELDS_UNAVAILABLE` 时，基础单据继续保存。关联依据标为 `partial`，原因进入 `relation_issues` 和响应 `storage.warnings`，不会标为 `matched`。
- 原始来源不可用时不调用依赖它的 v3 追溯；独立可读取的 Packing、销售采购关系、母采购行仍保存为实际依据。原始来源可读但 v3 未配置时，同样标记追溯待补齐。
- 原始行多批读取中任一批明确不可用时，整次原始行结果弃用，不能把先前批次当成完整来源；已成功返回的数据仍严格校验单据范围、行身份、字段与唯一性。
- 认证或网络失败、账套／版本不符、来源内容损坏、超限、其他脚本错误，仍整页失败。基础单据及关联子采购读取、字段与金额映射、母采购单头币种读取仍执行原有校验，不做宽泛异常降级。已配置且实际调用的 v3 接口失败、旧版或范围不符也保持失败。
- `partial` 是技术追溯状态，不作为人工财务审核的额外门槛；审核继续基于有效关联子采购的完整明细，冻结数量、金额、单位与币种后生成任务。同步本身不审核、不创建开票任务。

## 子采购单币种（2026-10-15 确认）

2026-10-15 只读核对正式 NS 账户：子采购单（`customrecord_swc_subpo`）没有独立币种、汇率或独立结算字段（`custrecord_swc_subpo_item_ratewithrate` 是含税单价，不是汇率）。

| 情况 | 处理 |
| --- | --- |
| 有母采购单（`custrecord_swc_subpo_mainpo`） | 同步时以固定 SuiteQL（`parent_headers`）读取母采购单头，币种取母单 `currency` 引用的明确名称或已支持的代码，规范化为三位代码；汇率 `exchangerate` 保存在 `source_parent_orders.exchange_rate` 供追溯，本期不自动换汇；`currency_source = parent_order` |
| 子采购独立结算或汇率换算 | NS 当前没有对应字段，暂不适用 |
| 没有母采购单 | 待核实（需从合同或其他结算来源人工核实，人工核实入口在 review 财务审核表单） |
| 母采购单未读取到、币种缺失或无法识别为三位代码 | 待核实，原因写入 `currency_issue` |

待核实的子采购行在发票比对中不能通过（保留金额确认限制）。币种参与报关单内容摘要：币种变化后已审核的报关单需重新审核。2026-10-16 已修复：`parent_headers` 只查询母采购交易的 `currency`、`BUILTIN.DF(t.currency)` 和汇率，移除当前角色不可访问的 `currency` 表连接。币种名称按 `policy/currency_policy.py` 的明确中英文名称及所支持代码规范化，例如“人民币”→`CNY`；不能依据内部 ID `1`、地区、模糊简称或未知三字母名称猜测。旧快照的 `currencysymbol` 仍兼容，若明确代码与已识别名称冲突则待核实。未读取到、未识别或冲突时仍保留原来的人工核实与匹配限制，不默认填人民币。原始名称、币种内部 ID、汇率仍保存为版本依据。

补强后的确认以 review 的有效冻结依据为准：真实缺币种经财务有据核实后可使用审核币种，source 仍保留 `unresolved` 原值；不能以 source 仍为空否定合法人工依据，也不能在未核实前开放分配。网络或权限错误须重试，不能改写成无母单。`custrecord_swc_subpo_item_ratewithrate` 是含税单价，不是汇率。

### 本次真实只读验证（2026-10-16）

正式 NS 账套 5939865 的 CD000839、CD000840 已通过修正后的读取及隔离 SQLite 保存验证：合计 2 张报关单、3 条报关明细、5 张子采购、9 条采购明细；子采购币种均由母单“人民币”规范化为 CNY。原始子列表不可见保持追溯待补齐，不阻断基础保存。测试库已清理，正式业务库与 NS 记录未修改；此结果不等于已在正式业务库同步或验证 MySQL 并发。

## 关联规则

| 关联 | 来源 | 说明 |
| --- | --- | --- |
| 单头级 `ns_reference` | 子采购单的 NS 报关引用 | 同一子采购单同一时刻只指向一张报关单；改挂时旧关联置为 stale |
| 行级 `local_packing` | `policy/local_relation_policy.py`（原有规则） | 按子采购原始行、Packing、母采购行唯一定位报关汇总行；不按品名猜配 |
| 行级 `ns_v3` | NS v3 整单关联 | 尚未生成。当前同步校验 v3 结果并保存核对摘要和请求身份 |

### 同名报关行单位消歧（2026-11-11）

`local_relation_policy.py` 保留原有公司＋原报关品名＋Packing 货源地的唯一候选规则。出现多条同名汇总行时，与 PL 联查 `pl_trace.js` 的单位候选规则对齐：先核实原始报关行与 Packing 的 PL、公司、商品、母采购、履行来源，再用原始行 `declarationUnitId`（NS `custrecord_swc_details_unit`）与汇总行 `custrecord_swc_delare_unit` 的 ID 精确消歧。没有显式 Packing 引用时，完整来源必须只命中一个 Packing。报关明细批量读取始终包含汇总报关单位字段。

只有所有候选汇总行均有单位、每条原始来源都唯一命中同一汇总行，才建立该采购行关联；原唯一候选不因单位变化被排除。已有原始来源发生冲突或字段缺失时保持未关联，不用其他规则覆盖冲突。单位候选诊断随 `relation_evidence.localLineDiagnostics` 保存，提示核实汇总单位未被修改。

2026-11-11 按业务确认补充原始行不可用时的匹配：`purchase_summary_policy.py` 在同一报关单内，先沿用 Packing、母采购/销售行及账套身份校验，再按“公司＋子采购报关品名＋Packing 货源地＋子采购报关单位 ID”合并全部有效子采购行，以 Decimal 汇总 `custrecord_swc_subpo_item_bgqty`，与报关汇总行的单位 ID 及 `custrecord_swc_delare_quantity` 精确比较。仅在基础规则有多个候选、单位和汇总数量唯一命中时关联该组全部明细；不会拿单条采购数量与汇总数量逐条比较，也不做单位换算或拆分金额。缺单位、无效数量、数量不相等、重复候选或来源跨货源地时保持未关联。已有原始行时仍优先使用原始来源规则。单位、数量字段纳入批量读取必需字段，诊断代码为 `PURCHASE_SUMMARY_UNIT_QUANTITY`。

本地数量、单位及 Packing 依据已经保存时，部署后由下述本地补算自动更新旧关联，**不再要求重新拉取 NS**。正常同步仍使用同一关联规则，并写入当前规则版本，避免启动时重复补算。补充规则建立行关联不代表原始行接口已恢复，原始追溯的 partial 原因仍保留。

隔离验证：`tests/source/test_summary_line_relations.py` 覆盖两条冷裱膜（8,000 包、512 卷）的来源定位、拆分子行汇总、重复 Packing 不重复计数、数量及单位缺失/冲突、跨行保护，以及重新同步→财务展示、金额不重复、幂等和旧关联失效。2026-11-11 正式 NS 只读回放取得 CD000990 的 8 条报关明细、73 条子采购明细和 73 条 Packing；原始行接口返回 `RAW_SUBLIST_UNAVAILABLE`。新规则将 73 条子采购全部定位，其中冷裱膜汇总行 2760 对应 9 条／8000 包／51920 元，2761 对应 9 条／512 卷／36700.16 元。该结果为实际来源的本地 policy 回放，没有写线上业务库，不代表部署和线上重新同步已经完成。

### 已存来源关联补算（2026-11-11）

`relation_rebuild_service.py` 只依赖本地数据库和事件总线，不接收 NS 客户端。`relation_rebuild_worker.py` 随后端启动分页检查有效报关单，使用已保存的报关/子采购原始快照及 relation_evidence，复用 `link_service.refresh_declaration` 重建行关联和内容摘要。依据中记录 `localRelationVersion=parent-summary-quantity-v2` 及独立的本地重建时间；保留来源 `readAt` 和单据 `synced_at`，不冒充新同步。正常同步也写该版本；此前 `purchase-unit-quantity-v1` 的单据会在启动时按新规则重新检查。

每张单在原有账户锁和账本锁内读取、重建、更新摘要；只有业务摘要变化时才在同一事务发布 `SourceChanged`，由既有财务后台消费者刷新展示。失败回滚关联、版本及队列，启动任务等待后重试；重复启动跳过已完成版本。已有审核记录不重写、不自动审核，来源变化仍按现有规则要求复核。缺少本地快照、依据身份不一致或关联依赖已被其他同步改动时跳过并记录具体原因，不调用 NS 补数据，也不清空原有链接。

运维可按单号执行同一补算，并等待财务快照完成（无需迁移或修改 NS）：

```bash
docker compose exec -T app python -m backend.manage rebuild-source-links --record-no CD000990 --account 5939865
```

登录保护接口：`POST /api/source/relations/rebuild`，请求 `{"recordNo":"CD000990","account":"5939865"}`（account 可省略）；响应 results 含各单 status（rebuilt/current/skipped）、关联及未关联明细数。接口提交后由财务后台刷新，不能把队列尚未完成当作已显示更新。没有目标时 results 为空；skipped 带原因。此入口只重建指定单号，不能用空参数执行全量。

验证：`tests/source/test_relation_rebuild.py` 覆盖旧来源快照直接重建→财务更新、启动补算、数量金额和原同步时间保留、幂等、错误回滚、范围隔离、过期依据保护、接口身份认证与禁止 NS 请求。另用此前已下载的 CD000990 快照进行隔离 SQLite 入库→本地重建→财务查询，73 条采购行全部关联，两条冷裱膜各对应 9 条采购明细；没有重新请求 NS。该离线库缺少线上单位字典、母单币种和汇率，只用于确认关联和原始数量金额，不代替线上部署验收。

### Packing 缺失时的显式母采购关联（2026-11-11，CD000926）

本地业务库中 CD000926 的既有快照包含 4 条报关汇总行、2 张子采购单、11 条子采购明细及 15 条母采购来源行，但 `packingLines`、`purchaseLinks` 和 `rawLines` 均为空。旧规则必须先经 Packing 定位货源地，因此全部采购行在进入品名、单位、数量比较前就被排除；部署 v1 的重复重建无法补足该路径。

`parent_summary_policy.py` 补充仅在 Packing 和原始报关行均为空时使用的本地路径：同一报关单、账套内，要求双方快照中的 PL、公司、母采购、销售单内部 ID，以及子采购原报关品名、报关单位全部一致；每条子采购必须通过“母采购 ID＋原生行号＋商品 ID”在已保存有效母采购商品行中核实。完整组的子采购报关数量合计须精确等于唯一候选汇总行的报关数量。候选必须含货源地；同一母单跨多个货源地或多条同名同单位汇总行时，不按数量挑选其中一条。缺失品名/单位的同母单子行会阻止剩余行凑数匹配，已有 Packing 或原始行时不启用这条路径，不覆盖其冲突。

该路径使用双方显式引用交叉验证，不按母采购单号文字、供应商或金额推测货源地，也不把汇总行的母采购字段视为所有来源。诊断代码 `PARENT_SUMMARY_UNIT_QUANTITY` 保存母采购、PL、公司、销售单、单位、整组数量和对应采购行 ID。报关汇总行的母采购、销售单引用加入批量读取必需字段；现存本地字段齐全时无需重新读取 NS。

验证：`tests/source/test_parent_summary_relations.py` 覆盖完整组数量、重复候选/跨货源地保护、双方引用冲突、母采购行商品核实、缺失字段、已有 Packing 冲突保护，以及 v1 本地快照升级重建→财务刷新→幂等。另将本地库已存 CD000926 的来源记录及必要外键引用原样复制到隔离 SQLite 后执行真实重建服务，11 条全部关联：杭州热升华转印纸 2 条／2572.5 千克／33927.15 元，嘉兴相纸 9 条／12955.2 千克／139232.40 元。六安相纸、PP 合成纸在本地没有对应子采购行，保持为空；不复制这 11 条到其他汇总行。未请求 NS、未改原业务库；该验证不代替新版本的线上部署确认。

- 依据状态：关联依据 `status=matched` 时为 `complete`，否则 `partial` 并保存原因。
- 本次未完整同步、但关联的子采购单已更新的报关单：依据改为 `partial`（"关联子采购已更新，请重新完整同步本报关单。"）并重算内容摘要，审核侧据此要求重新审核。

## 公开接口（`public.py`）

- `SubpoContractSource`；`PlScriptService` 仅由本模块来源同步内部使用，不再通过门面暴露。
- 报关单读取门面（第 4b 步加入，供 review 使用）：`DeclarationService`（索引、分页内容、账户锁 `locked`）、`snapshot`（锁内读取完整内容）、`digest`（重算内容摘要）。2026-10-22 起索引返回真实报关单号并可按供应商筛选；`suppliers(account)` 返回有效报关单关联的供应商选项。
- 报关单准入（2026-10-22 加入）：`admission_issues(declaration_no, order_count)` 返回未出库原因列表，`admission_reason(issues)` 返回提示文案。2026-10-23 起拉取时即按此跳过（见下节）；review 保留同一判断，只用于拦截库中遗留的旧数据。
- 归档用报关单头（2026-10-23 加入，供 task 使用）：`SourceDirectory.declarations(ids)` 返回 `{id: {record_no, declaration_no, created_at}}`，`created_at` 为 NS 创建时间（UTC）。
- 子采购行比对上下文（第 4d 步加入，供 matching 使用）：`purchase_lines(connection, line_ids)`——子采购单号、供应商与采购公司（含规范化名称）、品名、单位、数量金额、币种及来源、是否有效、内容摘要 `digest`（建议生成后来源变化即改变）。2026-10-28 新增 `unit_name`：单位编号经单位字典解析的名称，供 matching 判断是否同单位；不参与摘要。2026-10-29 新增 `tax_rate`：子采购明细税率。

## 子采购明细税率（2026-10-29）

- NS 子采购明细的 `custrecord_swc_subpo_item_tax` 是税码引用（显示名如“13%”），不是税额。配置键 `purchase_line.storage_fields.tax_rate` 映射该字段，`policy/tax_rate_policy.py` 只从显示名解析百分数，存入 `source_purchase_order_lines.tax_rate`（迁移 `0038`，0.13 表示 13%）；未填写或无法解析为 NULL。批量明细读取把它作为显示引用读取（`line_read_policy.py`）。
- 字段可选（`optional_field_policy.py`），未配置映射或未返回时不影响同步。**部署环境的 `NETSUITE_PL_LOOKUP` 需在 `purchase_line.storage_fields` 增加 `"tax_rate": "custrecord_swc_subpo_item_tax"`，并重新同步子采购**，已有数据补齐前 matching 的税额比对显示“未校验”。
- 税率不进入报关单内容摘要和子采购行比对摘要：补同步税率不会使已审核报关单或已有比对建议过期。

- 来源目录（第 4c 步加入，供 task 使用）：`SourceDirectory`（`service/directory_service.py`）——按 ID 批量取供应商、采购公司、子采购单号与行品名（含已停用记录，保证历史任务可显示），按名称 / 单号搜索 ID，有效供应商分页。

## 4e 切换

第 4b 步起，同步页 `/api/ns/sync/{kind}/pull-save` 经 `StorageService.sync_page` 保存到本模块新表；业务库连接检查只检查本模块的表（`entity.SOURCE_TABLES`）。旧 business 实现及过渡门面已在 4e 删除。

## 验证

`backend/tests/test_source_storage.py`（SQLite，合成 NS 数据，含 `/pull-save` 接口）、`test_schema_entities.py`、`test_pl_script.py`；`test_source_currency.py` 验证币种名称、旧代码、冲突、错误和来源版本；`test_source_optional_trace.py` / `test_source_optional_sync.py` 验证精确追溯可选、异常不放行及同步→审核→任务链路。锁与并发须在 MySQL 上验证。

4d 补充母单原始版本、币种内部 ID 及子单继承引用；母单变化刷新所有已关联子单，即使当前页未包含该子单。保存事务发布 SourceChanged，经 review 和 matching 传播失效。前端 PL 查询已从 reconciliation 移至 source，URL 与只读功能不变。

## 单位名称展示（2026-10-16）

单位编号在响应展示层通过 source 门面读取既有 `unit_dictionary`（`unit_id`、`unit_name`、`enabled`）解析为名称，仅使用启用且名称非空的条目。中文／文本单位保持原值，缺表、未知编号、停用编号保留来源值；数据库连接或查询失败仍报错，不吞掉异常。适用于财务核对（含报关数量说明）、开票任务行、发票比对采购侧；发票原始单位与同步原始字段不替换。

仅改变显示，不改变原始表、审核冻结单位、数量、单价、金额、内容摘要或比对结论；字典不是箱／件等数量换算规则。比对项显示名称时同时保留采购单位原值说明。来源目录 `describe` 新增 `units` 字典；现有展示字段仍返回字符串。验证见 `backend/tests/test_unit_display.py`。

`unit_dictionary` 为管理员维护的历史兼容表，本次明确归 source 只读访问，经 `public.py` 的 `unit_names(connection)`、`unit_label(value, names)` 提供给其他模块；不纳入新迁移链，不复制、改名或覆盖其数据。保留它以支持现有单位编号；后续明确迁移到 source 命名表并切换所有展示调用方后，才能移除兼容映射。

### 母采购对应明细单位（2026-11-19）

`declaration_service.snapshot` 在子采购明细副本中补充 `parent_purchase_unit`、`parent_purchase_unit_issue`，供 review 核对申报幅度。`mapper/parent_purchase_unit_mapper.py` 从子采购原始快照读取母单 `custrecord_swc_subpo_mainpo`、行号 `custrecord_swc_subpo_item_mainpo_lineid` 和货品 `custrecord_swc_subpo_item_item`，在同一报关单的关联证据 `parentLines` 中按母单 NS ID、原生行号和货品 ID 唯一定位有效商品行。

`parent_lines` 查询新增 `BUILTIN.DF(units) AS unitname`，与原有母采购行证据一起保存。比较单位使用该母采购行的明确名称；母采购 `units` 编号不套用报关单位兼容字典。旧快照已经保存明确名称或原生 `refName` 时可直接使用；只有编号、缺少对应行、引用不明确或没有母单时返回缺失原因。旧证据缺少单位名称时需重新同步关联单据补齐，再由既有 `SourceChanged` 触发财务补算。

这两个字段是只读投影，来源表中的子采购单位、数量、金额及审核冻结依据继续使用各自保存值。无需数据库迁移。

验证见 `tests/source/test_parent_purchase_units.py`、`tests/source/test_line_projection.py` 及 review 单位与快照回归。

### 供应商档案只读查询

`SourceDirectory.suppliers(account, keyword, page, page_size, *, include_ids=None, exclude_ids=(), matching_ids=(), name_terms=())` 支持 task 供应商档案：包含/排除 ID 先过滤再分页；关键词匹配名称、NS 内部 ID 或调用方提供的匹配 ID。`name_terms` 按名称部分匹配取并集，与其余条件取交集。返回 NS 内部 ID，用于区分同名供应商；source DAO 只查询本模块表。


同步页读取优化：`ns_reader.py` 合并同类父引用查询，复用 `integrations/netsuite/read_batch.py` 的批内详情缓存与有界只读并发；子采购入口仍逐报关复核已有子采购归属。来源读取器、关联读取器及保存服务通过可选回调报告真实阶段，不依赖 sync 私有实现。保存范围、币种规则、完整性校验、锁和短事务未改变；缓存不跨保存批次使用。


## 报关规格型号缺失（2026-10-16）

`customrecord_swc_delare_detail` 的 `specification → custrecord_swc_huge` 是非关键展示字段，数据库本来允许 NULL。NS 明细响应未返回该字段时，现在保存为未知值（NULL），在 `storage.warnings` 中按报关单提示缺失条数及字段填写／可见性待核实。原始响应保留缺字段的事实，不补造型号，不保留上次型号冒充当前来源；型号变化继续参与原有摘要和审核失效判断。

规格型号仅此已知记录类型及映射获准降级，映射配置本身仍须提供。拼错字段名、其他记录类型、品名／数量／单位／金额等已配置字段缺失仍整批失败；存在但格式或长度不合法的型号也仍报错。不会根据字段缺失推断 NS 中确实为空，也不会绕过来源权限或逐行关联校验。规则位于 `policy/optional_field_policy.py`，Mapper 按规则保存 NULL，StorageService 汇总提示；无数据库迁移及前端规则变化。

## 子采购含税单价缺失（2026-11-25）

子采购明细 `customrecord_swc_subpo_item` 的 `tax_inclusive_price → custrecord_swc_subpo_item_ratewithrate` 未返回时，允许完整关联组保存，`unit_price` 为 NULL。显式 NULL 或空字符串同样保留为未知；`storage.warnings` 按子采购单提示缺失条数及字段填写／可见性待核实。不填零、不沿用旧单价，也不由行金额反算单价。原始快照保留本次字段缺失或空值的事实。

仅放行上述明确记录类型和字段映射；错误映射、非法单价、缺少已配置的数量／单位／行金额、认证与读取失败仍沿用原拒绝规则。数量、来源行含税金额、单头总额和币种不变；人工审核及任务应开金额仍使用来源行金额。已有单价变为未知时继续触发原摘要与审核失效机制，已冻结任务不被同步静默重算。整页和部分保存、报关与子采购入口共用现有 Mapper 和可缺字段规则，无需迁移，不写 NS。

验证：`test_source_missing_purchase_price.py` 使用隔离 SQLite 和合成 NS 数据覆盖批量／REST 明细读取、两种同步入口及保存模式、原始缺失与金额留存、审核任务链路、重复同步、旧单价清空与旧审核失效，以及错误映射／关键字段缺失保护；非法单价继续由 `test_source_unit_price.py` 和 `test_sync_partial_save.py` 验证。不代表线上已部署或截图中的单据已经重拉。


## 按完整关联组保存（2026-10-16）

同步页面通过 `StorageService.sync_partial_page` 使用 `partial_sync_service.py`：在同一账户锁内读取本页，将同一报关单及其全部关联子采购视为一个保存单元；无报关引用的子采购单独成组。每组复用 `_save_locked` 的完整读取、字段与币种校验、短事务和 `SourceChanged` 事件。成功组立即提交，其他组的数据或只读请求错误单独返回，不撤销已提交组。不能从失败组挑几条合规明细写入，避免覆盖旧完整单据或错误停用旧明细；金额精度仍严格校验，不截断、不四舍五入。

数据库连接或提交异常标记该组结果未知，立即停止后续组，保留此前确认成功的统计，未处理组明确标出；结果未知禁止自动重试。初始列表身份/分页错误及配置、锁错误仍在开始保存前失败。`sync_page` 保留旧整页原子行为，供旧调用方及已有 PL 保存流程兼容；本节逐组行为只用于同步页面启用的 `partialSave` 请求。

## 账本锁只覆盖写库（2026-10-27）

此前同步拿到全局账本锁后才读取 NS，读取期间财务计算发布、柠檬云入库等写入都在等锁，超过 10 秒即报“当前账本有操作正在进行”。现改为：`sync_page`、`sync_partial_page` 读取 NS（含补齐关联依据、母单、销售单）期间只持当前账户锁；`StorageService.commit` 写库前用 `core/write_lock.hold_ledger` 在同一连接上取得账本锁，写完立即释放，按组保存时每组各取一次。提交时最多等待 60 秒（`COMMIT_LEDGER_TIMEOUT`），避免读完 NS 却因短暂排队白读。同一账户的审核确认在同步读取期间仍立即返回 409，互斥不变。加锁顺序为“账户锁 → 账本锁”，与审核的“账本锁 → 账户锁”相反，但账户锁从不等待，不会互相卡住。验证：`test_source_storage.py` 检查读取期间不持账本锁；`test_sync_ledger_lock_mysql.py` 在隔离 MySQL 验证读取期间其他写入不等待、同账户互斥、提交等待短写入后保存。

`vo/storage_result.py` 汇总单个确认提交组，`vo/partial_sync_result.py` 汇总本批入口单据状态；含关联补齐的实际新增／更新数量与入口单据数量口径不同。测试 `test_sync_partial_save.py` 覆盖单价错误、同报关多子采购、后续读取失败、组内回滚、旧数据保留、提交未知停止和成功单据审核生成任务。


## 单价展示精度（2026-10-16）

报关明细和子采购明细的 `unit_price` 使用既有 `DECIMAL(24,8)`。合法 NS 单价超过 8 位小数时，在 `policy/unit_price_policy.py` 中用 Decimal 按 ROUND_HALF_UP 四舍五入至 8 位，再执行列范围校验，避免仅因多余小数导致关联组保存失败。原始单价完整保存在 `source_raw_records`；响应 `storage.warnings` 按单据提示实际调整的明细数，尾随零不触发提示。NULL 继续表示未知。

此规则只用于这两类来源明细的单价：数量、行金额、单据总额、母单汇率和币种沿用原值及原有严格校验，不用处理后的单价乘数量反算金额。格式错误、非有限数值、浮点输入、整数位溢出（包括四舍五入进位后溢出）仍失败，不填零或截断。整页保存与逐关联组保存复用同一映射，无数据库迁移，无 NS 写入。

审核摘要仍基于本地展示值；原始单价更精细的变化另存原始快照版本。重复相同来源不重复创建任务；本地单价或金额等有效依据变化仍走原有审核失效机制，已冻结任务金额不会被来源同步重算。`test_source_unit_price.py` 覆盖边界值、原值留存、金额数量校验，以及两种入口、两种保存模式下同步→审核→任务与重复同步；使用隔离 SQLite 和合成 NS 数据，不能代替 MySQL 并发或真实 NS 联调。


## 缺失母单引用核实与错误定位（2026-10-16）

对子采购类型 `customrecord_swc_subpo` 的既有映射 `parent_order_no → custrecord_swc_subpo_mainpo`，REST 响应缺少字段时，`parent_reference_service.py` 在事务外通过固定 SuiteQL `purchase_parent_links` 查询该单据的母单引用及显式空值状态。每次最多查询 300 个内部 ID，超出继续分批，没有累计数量上限；已返回母单字段的记录不增加查询。

仅查询返回当前单据且明确确认母单为空，才允许基础数据保存：`parent_relation_status = no_parent`、`currency_source = unresolved`、币种为 NULL，页面沿用“待核实”展示。原始 REST 快照仍保留字段缺失，独立查询证据存入 `parentReferenceCheck`；数量、行金额和总额保留 NS 原值，不填默认币种、不换汇、不反算金额。缺少记录、身份重复或越界、查询失败或两次读取矛盾均保持失败，不能当作无母单；其他字段映射错误不放行。

审核沿用既有规则，可保留待核实币种或由财务提供合同等依据人工核实，人工币种不回写 source；未核实币种仍不能确认发票匹配。同一报关单关联组的原子性不变，真实无母单不再阻断该组的基础保存。`mapper/bundle_mapper.py` 对字段映射错误补充实际出错单据的单号与内部编号，逐单结果明确“本关联组未保存”，避免把关联子单错误误认为入口单据自身错误。

验证由 `test_source_parent_reference.py` 覆盖两类入口与两种保存模式、独立核实失败时旧数据保留、超过 300 条分批、原始金额与证据留存、人工币种及重复同步、同组无母单和实际错误单号。使用隔离 SQLite 与合成 NS 数据；没有数据库结构变更或 NS 写入。

2026-10-16 使用修复后的服务只读复核正式 NS：2226、2246、2251、2266 均明确无母单；2235 仍关联母单 371689。此联调未修改 NS 或本地业务数据，实际入库行为由上述隔离测试验证。

## 拉取时出库准入与 NS 创建时间（2026-10-23）

- 业务确认：没有真实报关单号、或 NS 反查不到关联子采购单的报关单**不拉取入库**；只因它被带出的子采购单一起跳过。规则复用 `policy/admission_policy.py`，数据包转换在 `mapper/admission_filter.py`，于 `StorageService.read_bundle` 读取单头与反查子采购之后、补读原始行和关联依据之前执行，整页与逐组两种保存方式都经过这里。
- 响应：`storage.skipped` 列出跳过的报关单（id、number、reason），`storage.warnings` 首条写明“已跳过未出库报关单……”；部分保存模式下入口单据状态为 `skipped`，`batch.counts.skipped` 单独计数，不算失败。NS 补齐后重新拉取对应日期范围即可入库。
- 不处理历史：之前已入库的未出库报关单保留在库中，不删除、不改写；review 列表不再显示它们，审核时仍会拒绝。
- 报关单新增 `ns_created_at`（迁移 `0027_source_customs_created_at`），取 NS 系统字段 `created`（与同步页“按创建日期”筛选同一字段），按 UTC 保存，供归档月份使用。字段缺失或无法识别时保存为空，不用申报日期等其他日期代替；已入库的报关单在下次同步时补齐。**真实 NS 的 REST 单头是否返回 `created` 尚待一次只读核实。**
- 验证：`backend/tests/source/test_admission_sync.py`。

## 销售单汇率与人民币申报价（2026-10-23）

- 同步时按子采购单的销售单引用（`custrecord_swc_subpo_so`）以固定只读 SuiteQL `sales_headers` 读取销售单头（单号、币种、汇率），保存到 `source_sales_orders`（迁移 `0029_source_sales_orders`），子采购单 `sales_order_id` 指向它。读取失败时提示“销售单汇率读取失败”，不影响单据保存，原关联保持不变。**真实 NS 的销售单汇率字段尚待一次只读核实。**
- 报关行对应的销售单（2026-10-30）：仅在该行关联子采购单的销售单中匹配。两边单号去掉首尾空白及明确的显示前缀“销售订单 #”“销售单 #”“Sales Order #”（支持全角 ＃），再按完整单号精确匹配；保留斜杠、后缀、大小写和内部空格，不作部分命中。按销售单 ID 去重后唯一匹配到才使用对应币种和汇率；同一张销售单重复关联不算多张。报关行单号缺失、未匹配或同号匹配到多张均返回待核对原因；即使只有一个候选或多张汇率相同，也不兜底借用（`policy/declared_price_policy.py`）。每条报关行独立匹配，选中的销售单缺汇率或币种不一致时不改取其他销售单，不修改 NS 同步原文。
- 换算前复用币种规则识别明确名称与代码：`US Dollar`／美元与 `USD` 等价，人民币／`Chinese Yuan` 与 `CNY` 等价。原始展示值不变；未知币种、内部 ID、模糊简称仍待核实，真实币种不一致仍拒绝换算。使用已同步销售单汇率，不另取实时汇率。
- 2026-10-26 财务核对改为单价幅度：人民币报关单价 = 报关单价 × 销售单汇率；2026-10-29 修正为采购金额折算报关单价 = 关联采购行含税总金额 ÷ 总报关数量；幅度 =（人民币报关单价 − 采购金额折算报关单价）÷ 人民币报关单价。通过 `declared_unit_price_cny` 独立换算报关单价，不依赖报关总金额；规则及异常提示见 [review 说明](../review/README.md)。汇率不参与摘要；2026-10-29 发票比对改用含税合计，不再校验申报价。
- 2026-10-28 报关明细新增 `declared_unit_price`（迁移 `0034`）：配置键 `customs_line.storage_fields.declared_unit_price` 映射 NS `custrecord_swc_grossamountzj`（申报单价，与 `declared_quantity`／`declared_unit` 配套）。review 申报幅度使用报关数量、报关单位与申报单价。该键为可选键，部署时须在 `NETSUITE_PL_LOOKUP` 中加入并重新同步报关单，未配置或未同步时为 NULL。NS 自 2026-08-17 起才填写该字段（此前约八成报关行为空），批量读取会省略空字段，因此该键与规格型号一样列入 `policy/optional_field_policy.py` 的可缺字段，缺失时按 NULL 保存、不拒绝整页。核对时由 `declared_unit_price(line)`（`policy/declared_price_policy.py`，经 `public.py` 暴露）给出原币申报单价：NS 已填则原样使用（NS 只保留 2 位小数）；为空时按报关金额 ÷ 报关数量试算（保留 8 位小数）并返回“试算”标记；报关金额或报关数量也缺失时才按“申报单价缺失”处理。超过 8 位小数时与 `unit_price` 同样四舍五入并提示。不参与内容摘要。
- 门面：`declared_cny`、`pick_sales_order` 等换算函数保留；报关单 `snapshot` 包含 `sales_orders`（不参与摘要）。2026-10-29 删除仅供 matching 的 `declared_prices` 读取器及其专用 DAO 查询，`purchase_lines` 不再加载报关价格，新增 `sales_order_no`：仅取子采购单 `sales_order_id` 明确关联、且同 NS 账套的销售单号；缺失保持空。该字段用于备注订单核验，不参与旧分配摘要，详情与通过时实时重算。
- 验证：`backend/tests/test_declared_price.py`、`test_sales_order_selection.py`（前缀、完整单号、重复候选、歧义与每行独立汇率）及 `test_review_calculations.py`（旧快照自动重算）。


2026-10-28：`supplier_line_ids(connection, supplier_id=None, *, name_terms=())` 支持按多个供应商名称部分匹配子采购行 ID（框内 OR，与可选 ID 取 AND）。保留停用行以显示历史待审核建议，供 matching 两种审核队列复用。

### 回写准备的来源上下文

公开 `writeback_context(connection, line_ids)` 返回已关联子采购行的供应商、公司、母采购与 NS 账套身份，由 matching 整票就绪策略读取；仅访问 source 自有表。电商子采购按当前报关版本和箱单行补充马帮采购单号与自定义单号。查询服务的 `query_ecommerce` 先用 SuiteQL 精确查 PurchOrd.tranid，逐张确认唯一母单及同一供应商后调用 `query_ids`，由 app 注入 writeback；实际候选仍复用现有版本 3 校验，不创建第二套 NS 搜索。

2026-10-29 修复母采购供应商关联遗漏：`parent_headers` 同时查询交易头 `entity` 及其显示名，`parent_order_service.save_header` 按同 NS 账套和供应商内部 ID 解析或创建档案，将本地 ID 写入 `source_parent_orders.supplier_id` 并保存原始查询快照。已有档案沿用其名称和停用状态，不用显示名覆盖正式名称；缺少供应商引用时保留空值，不从子采购供应商或名称猜测。历史母单需重新读取单头补齐后，再使用既有回写重新检查流程；不更改审核记录或绕过整票检查。


## 原始快照读取与数据库异常日志（2026-11-10）

- 最新快照先按账户、类型和 NS 内部 ID 查询最新主键，再按主键读取 JSON，避免 MySQL 排序携带大正文触发 `1038 / Out of sort memory`。无需改表或扩大服务器全局排序缓冲区。
- 来源保存的数据库异常输出 `ns_storage_database_error`：操作阶段、账户、入口单据内部 ID（最多 20 个）、异常类型、驱动数字错误码、连接失效状态及文件/函数/行号。不输出 SQL、参数、驱动异常原文、业务正文或栈帧变量。
- 组保存异常仍标记为待核实；事务回滚及恢复账户锁后仅继续后续组，不重发异常组。日志用于排查，不将待核实状态自动改成未写入。
- 回归覆盖大 JSON 最新版本读取、来源隔离、真实 MySQL 小排序缓冲区，以及错误日志脱敏和异常组回滚。MySQL 测试使用 `BUSINESS_MIGRATION_TEST_SERVER_URL` 指定的隔离测试服务器。

## 工作台应开金额来源

`workbench_purchases(connection)` 在调用方只读事务中返回有效报关单、有效关联及有效子采购单的单头含税金额 `total_amount`、币种、NS 账套、子单 ID 和报关 NS 创建时间。不依赖审核或任务，不读取原始报文、不用明细反算缺失总额；matching 按北京时间月份和子单身份去重汇总，非人民币隔离。

## 采购供应商双业务线维护（2026-12-09）

`source_suppliers.business_line` 标识 `trade`（NS 来源或手工外贸主档）或 `ecommerce`（人工电商主档）。同名供应商在两条业务线保存不同本地主键，不按名称合并。迁移 `0066_source_supplier_lines` 为既有记录默认外贸归属，保留原主键及所有配置；两条业务线的手工主档均不填写 `ns_account/ns_internal_id`，不伪造 NS 身份。目标数据库须另行执行迁移，迁移文件存在不表示已升级。 已有电商主档或负责人分工历史时，新迁移会在回退入口提前拒绝，避免移除业务归属列后再触发旧迁移保护而留下不完整结构。

- `POST /api/source/suppliers/{businessLine}/save`：businessLine 接受 `trade`（外贸）或 `ecommerce`（电商）。请求 `{supplierId?: number, name: string, revision: number}`，只有名称必填。新增时 revision 为 0，修改时提交当前版本。返回 supplierId、name、revision、businessLine。沿用供应商页面权限，服务身份只读。人工维护持 source 模块写锁核实业务线、同名及版本，异常结果要求刷新核实。
- 迁移 `0083_supplier_display_name` 为 NS 供应商新增可空的本地显示名称及其规范值。修改名称时，现有保存接口对 NS 行仅更新显示名称、版本和维护人，保留实际账套、NS 内部 ID 和原名。档案列表及配置详情优先显示本地名称，档案查询支持搜索两个名称。填回当前 NS 原名可恢复跟随同步显示。发票比对和开票依据继续使用来源原名。手工档案直接更新名称，同业务线重名校验覆盖原名与本地名称。
- `SourceDirectory.suppliers(..., business_line="trade")`、`describe(..., business_line="trade")` 按归属查询，旧调用默认外贸；分页行新增 revision、business_line。`supplier_ids(business_line)` 返回该线全部主档 ID（含停用项），供群配置列表隔离历史。
- `supplier_owner_directory(connection, business_line="trade")` 的电商分支返回独立电商主档和现有有效主体目录，不要求母子采购；抬头需由采购明确选择，不由物流报关单自动推断。仅提供选择，不新建或更改主体身份。

验证：`backend/tests/source/test_supplier_manual_trade.py` 覆盖外贸名称建档、NS 主档保护、同线重名、跨线隔离、选填配置和 HTTP 权限；`test_supplier_manual_mysql.py` 提供同名并发专项，无专用连接时跳过。`backend/tests/test_supplier_business_lines.py` 覆盖独立主档、重复名、版本、只读身份、同抬头分工、群及通知隔离和 HTTP 路径兼容；MySQL 并发单独运行对应专项，不能用 SQLite 声称通过。不会发送通知、生成电商开票任务或写 NS。

## 归档目录复核

`public.declaration_archive_heads(connection, declaration_ids)` 供发票自动与人工归档在同一连接内读取 NS 报关编号、真实报关单号与创建时间，和 `SourceDirectory.declarations` 使用同一查询。
