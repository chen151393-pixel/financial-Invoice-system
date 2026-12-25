# 电商开票任务与合同设计（海关审核 → 财务审核 → 开票任务 → 进项收票）

## 2026-12-14 按报关单和供应商建单

海关审核通过后，每张物流报关单内每个电商供应商生成一张子采购单。财务整单审核通过后才冻结开票依据并按子采购单生成任务。历史单审任务保留，系统不自动补写财务记录；2026-12-25 起可由财务人员[补做财务审核](../backend/modules/review/README.md#历史单审补做财务审核2026-12-25)，原任务和依据不变。一个报关项有多个来源时，分别取各自的供应商与分配数量。原 PO 号用于追溯和提取签订日期，交货期从签订日期顺延一个自然月。子采购单、审核依据和任务保留各箱单行，合同及详情预览按报关品名和采购单位汇总。数量和含税金额分别相加，展示单价为合计含税金额除以合计数量，四舍五入至两位小数，不反算金额。规格不一致时合同型号留空。不同单位不换算。

跨报关单仅在业务线、物流环境、供应商、采购抬头和币种均一致时合并办理，已完成任务单独展示。缺采购公司 ID 的旧电商任务按同一物流报关来源、供应商和币种合并办理。一份通知带齐待通知成员的所有子采购合同，各合同和收票依据仍独立。按 PO 生成的历史单据恢复时沿用旧单号与原明细，身份、来源或金额不一致则拒绝恢复。专项验证见[供应商建单和合并测试](../backend/tests/review/test_ecommerce_supplier_orders.py)。

### 合同核对与下载

「资料准备」按子采购单显示合同行，展开后可追溯原采购单、SKU、箱单行和分配数量金额。预览从实际生成的 Excel 提取工作表正文及合并区域，打印版式以下载文件为准。支持单份 Excel 和当前办理范围的 ZIP。接口和范围校验见[任务模块](../backend/modules/task/README.md#电商合同预览与下载)。

1836 柜先用物流第 2 版和回执第 1 版隔离验证，随后本机业务库转换两家供应商的待通知旧单。旧任务 498、499 和开票依据保留为已替代，旧采购单停用；诸暨市华毅机械科技有限公司的任务 501 承接原海关审核，生成 `EC-1-604`，合同保留 5 条箱单来源，含税金额为 125,356.00 元。绍兴市上虞海川户外用品有限公司的任务 503 承接同一审核，替代任务 497，生成 `EC-1-603`；6 条帐篷来源在合同中汇总为 1 行，共 1,886 件，含税金额 163,955.00 元，详情支持逐源查看。全柜现行 4 个待通知任务、13 条来源、含税金额合计 319,706.25 元。重复放行核对现行数据，已退役的旧 PO 不再参与建单。此次转换未发送企微通知。

## 2026-12-14 开票依据接入

部署时先将业务库迁移至 `0081_ecommerce_purchase_basis`，再重启后端。迁移只调整表结构，不根据当前数据猜测旧单的审核内容。旧任务在「海关回执 → 已审核通过」查看「待补齐开票依据」，点击「恢复开票任务」核实原审核版本、物流来源及每行数量金额。已收票或有待复核占用的空依据行禁止自动补齐。原通知历史保留，补齐后重新预览尚未发送的通知。

电商按采购行冻结 CNY 数量、单位、含税单价及金额，以海关审核 ID 引用原审核人、时间与回执版本，来源引用保存物流环境、主键、版本及摘要。购买方名称取物流抬头，不创建 NS 公司或外贸财务审核。任务按子采购单创建，同一回执完成后初始化收票台账并重评已有发票。无论先到票或先建任务，均沿用整单匹配建议和人工确认；取消分配重算进度。

回执换版或物流开票字段更正（2026-12-23 起其他字段变化不影响）使依据失效时，撤销待审建议，已确认分配保留占用并转待复核。2026-12-18 起，重新通过海关和财务审核后按新版本换版，规则见 [review 模块](../backend/modules/review/README.md#电商更正后重新审核2026-12-18)。回写须重新核实当前双审依据。隔离测试见 [电商开票依据验证](../backend/tests/review/test_ecommerce_basis.py)。

历史阶段记录（已由 0088 双审替代）。承接 [电商接入设计](ecommerce-integration-design.md)（阶段一：电商海关比对）。当时已接入电商海关单审、派生子采购单、开票任务及通知时实时生成合同。本轮修复来源投影为空时静默不生成任务的问题，并通过新增迁移 `0080` 明确电商任务来源身份。本地业务库已升级，柜 1836 的已审核回执已通过原服务恢复 13 条来源明细、5 张子采购单和 5 个待通知任务（495—499），5 份合同可生成有效 XLSX；真实企微发送及目标环境部署另行验收。

阶段一曾明确「电商无母子采购、不补造采购、不自动生成开票任务」。本阶段按用户决定升级该边界：电商复用外贸的采购跟进流程，因此需要为电商派生「开票单元（电商子采购单）」。这不改变阶段一已落地的海关比对与审核准入口径。

## 1. 已确认决策

| 决策点 | 结论 |
| --- | --- |
| 审核模式 | 电商先通过海关审核，再通过财务审核，两者缺一不可 |
| 采购跟进流程 | 与外贸一致：开票任务 → 通知供应商 → 收票 → 发票匹配 → 结汇，全复用 |
| 子采购合同 | **需要**，但**不落共享盘**：发送通知时按当前子采购单实时生成，作为企微附件带出 |
| 合同命名 | `<柜号>_<供应商简称>.xlsx`，同次通知重名时追加子采购单号 |
| CD 号 | 电商无 CD 号，任务 `record_no` 置空，展示用子采购单号 / 报关号 |
| 子采购单身份 | 复用 `source_purchase_orders` / `_lines`，`business_line='ecommerce'`；`ns_internal_id` 用本地身份 `ecom-supplier:<物流来源主键>-<供应商ID>`，显示单号为 `EC-<物流来源主键>-<供应商ID>` |
| 供应商 | 按物流 `sources[].supplier` 名称解析到电商主档，不存在则建档（物流未提供稳定 `supplierId`，同名不同主体暂无法区分） |
| NS 关系 | 回写按马帮自定义单号唯一匹配 NS 母采购单，再核实供应商及账单 |

## 2. 实现后的链路

```
物流来源行 sources（poLineId/packingLineId/PO 号/供应商/含税单价/分配数量）
        ↓ 海关审核通过（review）
EcommerceApproved
        ↓ source：在每张报关单内按供应商 ID 派生
电商子采购单 + 子采购行（business_line=ecommerce，记录 logistics_declaration_id）
        ↓ 财务整单审核通过，复核 EcommerceInvoicingReady 来源摘要
按采购行冻结开票依据
        ↓ EcommerceBasesReady
开票任务（status=notify_pending，record_no 为空）
        ↓ 通知供应商（企微发送）
合同按当前子采购行实时生成 → 上传企微 → 群发带附件
```

关键取舍：电商任务**不再经过「待保存子采购合同」节点**，因为不存在归档动作；任务生成即为「待通知供应商」。

## 3. 电商子采购单（开票单元）

### 3.1 明细口径

数据来源为物流 `sources`。空 `sources` 的报关项保留在原始快照和海关比对中，不进入电商子采购明细。整单缺少采购来源或已关联来源行缺少必需字段时，不能通过电商开票放行：

| 电商子采购行字段 | `sources` 口径 |
| --- | --- |
| 分组键 | `logistics_declaration_id + supplier_id`（同一报关单内同供应商的不同 PO 合成一张子采购单） |
| 数量 | `allocatedQuantity` |
| 单价 | `taxIncludedUnitPrice` |
| 金额 | `taxIncludedAmount × allocatedQuantity / quantity`（整除时取全额） |
| 品名 / 型号 | 同序号的报关项 `declarationName` / `model`（缺失时用 `skuCode`） |
| 单位 | 来源行 `unit` |

幂等：同一当前来源重复审核时逐单核实已有采购及任务；一致则复用，任务缺失则补齐，不追加重复审核。已有采购与当前来源不同则拒绝并保留历史，不覆盖金额或绕过版本校验。来源快照通过校验后，在同一事务恢复缺失或不一致的结构化来源投影，空明细不允许放行。

### 3.2 存储

已采用「复用 `source_purchase_orders` / `_lines`」方案，新增两列：

- `business_line`（迁移 `0075`）：`trade` / `ecommerce`；
- `logistics_declaration_id`（迁移 `0077`）：指向物流来源主键，合同生成与归档标识用。

新单复用本地供应商 ID。采购公司按物流环境及去首尾空白的完整采购抬头在本地建档，使用独立的 `ecom-buyer:` 身份，不匹配 NS 公司。缺少有效抬头时不放行，历史缺失公司 ID 的任务继续隔离。

## 4. 电商子采购合同（不落盘）

### 4.1 生成方式

- 生成位置：`source/service/ecommerce_contract_service.py`（读子采购单 + 行 + 物流来源），字段口径在 `source/policy/ecommerce_contract_policy.py`；
- 复用外贸同一份 XLSX 底板 `source/templates/subpo_contract.xlsx` 与 `contract_excel_mapper.render`；
- 每次发送通知时按当前数据重新生成，**不写共享盘、不写归档表**，`document_dao` 不产生记录；
- 文件名：`<柜号>_<供应商简称>.xlsx`，简称沿用 `backend/core/names.supplier_filename_name`（已从 task 策略移到公共名称工具，外贸与电商共用一套）。

### 4.2 合同内容口径

| 模板位置 | 字段 | 电商取值 |
| --- | --- | --- |
| A1 / B21 需方 | `company` | 物流来源采购抬头 `customs_title`（如「上海毅烁供应链管理有限公司」） |
| B3 请购单号 | `soNum` | 任务关联的当前已审核海关回执的出口合同号，多个以顿号连接；缺失时提示核实回执 |
| D3 / E3 订单编号 | `purchaseNumber` | 该合同各箱单来源的原始 PO 编号去重，以顿号连接。优先使用 PO 格式的 `customOrderNo`，缺少时使用 `purchaseOrderNo` |
| G3 / H3 及 B27 / G27 签订日期 | `trandate` | 所有 PO 的有效 `YYYYMMDD` 日期一致时填写，否则留空 |
| G21 供方 | `vendorNum` | 供应商名称 |
| G22–G25 供方地址/联系人/电话/传真 | — | 空（外贸取自 NS 母采购单，电商无来源） |
| B7 / D7 交货期 | `duedate` / `week` | 签订日期顺延一个自然月。下个月没有同一天时取月末，同时显示星期。签订日期留空时交货期也留空 |
| B22–B25 需方信息 | — | 使用电商统一的合同地址、经办人和电话，传真留空。地址单行显示 |
| F26 / G26 供方代表 | — | 保留「代表」栏，删除「签字、盖章」提示 |
| A–H 明细 | `itemArr` | 按报关品名和单位汇总，列为品名 / 型号 / 包装方式（空）/ 数量 / 单位 / 加权含税单价 / 含税金额 |
| 印章 | `stamp` | 按采购需方全称读取管理员上传的 PNG，未配置时无章 |

金额大写沿用 `contract_excel_policy.amount_upper`，合计为各行金额之和；金额或单价缺失时**拒绝生成**（`ApiError 409`），不用估算值。

## 5. 通知与完结

- 附件：`task/service/delivery_snapshot.read_files` 按业务线分流——外贸读共享盘已归档合同；电商调 `source.public.ecommerce_contracts` 拿内存字节，附件数上限 9 个、单件 5 字节–20 MB 规则与外贸一致；
- 依据校验：`task/service/basis_guard` 与发票匹配共用 `review.public.current_bases`，核对行依据、海关审核和物流版本；
- 完结条件：`policy/document_policy.missing_documents` 电商只要求**回签合同**（合同随通知生成、无 NS 报关资料可下载）；
- 节点展示：`task_mapper.steps` 电商「审核」节点文案为「海关审核」，「资料准备」显示「合同随通知实时生成」；详情页隐藏子采购合同归档卡片与报关资料区块，回签合同上传保留。

## 6. 分模块改动（已落地）

| 模块 | 文件 | 改动 |
| --- | --- | --- |
| 迁移 | `0075` / `0077` | 子采购单加 `business_line`、`logistics_declaration_id` |
| review | `policy/customs_origin_policy.py`、`service/customs_approval_service.py` | 放开物流来源审核；电商海关及财务审核分支发布 `EcommerceApproved` |
| review | `service/ecommerce_basis_service.py`、`service/basis_reader.py` | 电商依据冻结、有效性校验及失效传播 |
| source | `service/ecommerce_order_service.py` | 从完整 `sources` 派生电商子采购单；缺失时拒绝生成任务 |
| source | `service/ecommerce_contract_service.py` + `policy/ecommerce_contract_policy.py` | 合同实时生成、附件名 |
| source | `dao/purchase_order_dao.py` | `ecommerce_heads` / `ecommerce_orders` / `insert_ecommerce_order` |
| task | `service/task_generation_service.py` | 电商任务直接 `notify_pending` |
| task | `service/delivery_snapshot.py` | 电商附件内存生成 |
| task | `service/basis_guard.py` | 电商依据校验分支 |
| task | `policy/document_policy.py`、`mapper/document_mapper.py`、`service/progress_service.py`、`service/task_service.py`、`mapper/task_detail_mapper.py` | 完结、节点、详情适配 |
| 前端 | `components/TaskDocuments.tsx` | 电商隐藏归档与报关资料区块，提示「随通知生成」 |

## 7. 无 CD 号的处理

`task_tasks.record_no` 电商置空；展示与标识统一用子采购单号 / 柜号 / 真实报关号；电商不生成报关单、销售合同、报关发票三类 NS 资料。

## 8. 待确认项（截至 2026-12-11）

1. **带 `sources` 的真实物流样例**：`(declaration_id, packing_line_id)` 唯一约束能否覆盖同一箱单行拆到多个报关项仍需核实。
2. **柜 1836 的历史任务**：升级后需复核原审核并补齐开票依据，历史恢复记录不代表已完成本次升级。
3. **供方联系方式**：供方地址、联系人、电话和传真在电商来源中仍无对应字段，当前留空。
4. **签订日期**：同一份合同内原 PO 日期不一致或无法解析时，签订日期和交货期留空，需核实来源。
5. **印章**：在「系统 → 人员与权限 → 采购合同印章」维护，电商按采购需方全称取章。缺章时输出无章合同，合同预览给出提示。
6. **供应商稳定身份**：物流 `sources` 只有名称，无 `supplierId`；同名不同主体无法区分。
7. 历史任务未补采购公司身份时不能跨单合并。新单按完整抬头区分，物流上游未提供统一主体证件号，同名主体仍需核实。
8. **电商供应商开票群**：新建的电商供应商没有企微群绑定，任务可到「待通知」但真实群发需先配置群。
9. **回写挂母采购单**：同一子合同中的多张原 PO 分别定位母单，逐行保留金额。详见[电商回写规则](../backend/modules/writeback/README.md)。

## 9. 验证方式

- 已实现并本地验证：`backend/tests/task/test_ecommerce_contract_delivery.py`（合同实时生成、附件内存字节、完结口径、依据缺失拦截）、`backend/tests/review/test_ecommerce_invoicing.py`（审核 → 子采购单 → 任务，`status=notify_pending`）；
- 外贸不退化：`task` / `review` / `sync` 回归全绿，外贸仍走「合同归档 → 待通知」；
- 真实联调仍需：导入柜 1836 回执 + 带 `sources` 的物流响应，跑通「审核 → 任务 → 群发带合同」；
- 金额、并发、状态机变更需在隔离 MySQL 验证，不以 SQLite 结果代替。
