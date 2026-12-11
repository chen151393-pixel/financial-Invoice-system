# 电商开票任务与合同设计（阶段二：海关审核 → 开票任务）

状态：承接 [电商接入设计](ecommerce-integration-design.md)（阶段一：电商海关比对）。当前已接入电商海关单审、派生子采购单、开票任务及通知时实时生成合同。本轮修复来源投影为空时静默不生成任务的问题，并通过新增迁移 `0080` 明确电商任务来源身份。本地业务库已升级，柜 1836 的已审核回执已通过原服务恢复 13 条来源明细、5 张子采购单和 5 个待通知任务（495—499），5 份合同可生成有效 XLSX；真实企微发送及目标环境部署另行验收。

阶段一曾明确「电商无母子采购、不补造采购、不自动生成开票任务」。本阶段按用户决定升级该边界：电商复用外贸的采购跟进流程，因此需要为电商派生「开票单元（电商子采购单）」。这不改变阶段一已落地的海关比对与审核准入口径。

## 1. 已确认决策

| 决策点 | 结论 |
| --- | --- |
| 审核模式 | 电商**只做海关审核**（单审），不做财务审核；审核通过即生成开票任务 |
| 采购跟进流程 | 与外贸一致：开票任务 → 通知供应商 → 收票 → 发票匹配 → 结汇，全复用 |
| 子采购合同 | **需要**，但**不落共享盘**：发送通知时按当前子采购单实时生成，作为企微附件带出 |
| 合同命名 | `<柜号>_<供应商简称>.xlsx` |
| CD 号 | 电商无 CD 号，任务 `record_no` 置空，展示用子采购单号 / 报关号 |
| 子采购单身份 | 复用 `source_purchase_orders` / `_lines`，`business_line='ecommerce'`；`ns_internal_id` 用合成身份 `ecom:<物流来源主键>:<单号>`，跨柜同 PO 号不互相覆盖 |
| 供应商 | 按物流 `sources[].supplier` 名称解析到电商主档，不存在则建档（物流未提供稳定 `supplierId`，同名不同主体暂无法区分） |
| NS 关系 | 本阶段**不关联** NS 母采购单与 NS 供应商身份；后续回写挂母采购单另立阶段 |

## 2. 实现后的链路

```
物流来源行 sources（poLineId/packingLineId/PO 号/供应商/含税单价/分配数量）
        ↓ 海关审核通过（review，单审）
EcommerceApproved
        ↓ source：按 purchaseOrderNo + supplier 分组派生
电商子采购单 + 子采购行（business_line=ecommerce，记录 logistics_declaration_id）
        ↓ EcommerceInvoicingReady
开票任务（status=notify_pending，record_no 为空）
        ↓ 通知供应商（企微发送）
合同按当前子采购行实时生成 → 上传企微 → 群发带附件
```

关键取舍：电商任务**不再经过「待保存子采购合同」节点**，因为不存在归档动作；任务生成即为「待通知供应商」。

## 3. 电商子采购单（开票单元）

### 3.1 明细口径

数据来源为物流 `sources`；历史档案没有 `sources` 时仍保存原始快照和海关比对结果，但不能通过电商开票放行：

| 电商子采购行字段 | `sources` 口径 |
| --- | --- |
| 分组键 | `purchaseOrderNo + supplier`（一单号一供应商一张子采购单） |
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

`supplier_id` / `company_id` 允许为空：`group_key` 在身份缺失时按子采购单隔离，不凭名称跨单合并。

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
| H3 采购单号 | `purchaseNumber` | 子采购单号（PO 号；兜底为柜号） |
| B3 请购单号 | `soNum` | **真实报关号**（电商无出口合同号，用可追溯的报关单号代替） |
| D3 供方代码 | `gongfdm` | 空（无来源） |
| G21 供方 | `vendorNum` | 供应商名称 |
| G22–G25 供方地址/联系人/电话/传真 | — | 空（外贸取自 NS 母采购单，电商无来源） |
| B7 / D7 交货期 | `duedate` / `week` | 从采购单号提取内嵌 `YYYYMMDD`（如 `POB20260424 035` → 2026-04-24） |
| B22–B25 需方信息 | — | `ecommerce_contract_policy.BUYERS` 按抬头维护，当前为空待补录 |
| A–H 明细 | `itemArr` | 子采购行：产品名称 / 型号 / 包装方式（空）/ 数量 / 单位 / 单价 / 金额 |
| 印章 | `stamp` | 无（电商抬头不在外贸 `STAMPS` 名录内） |

金额大写沿用 `contract_excel_policy.amount_upper`，合计为各行金额之和；金额或单价缺失时**拒绝生成**（`ApiError 409`），不用估算值。

## 5. 通知与完结

- 附件：`task/service/delivery_snapshot.read_files` 按业务线分流——外贸读共享盘已归档合同；电商调 `source.public.ecommerce_contracts` 拿内存字节，附件数上限 9 个、单件 5 字节–20 MB 规则与外贸一致；
- 依据校验：`task/service/basis_guard` 电商分支改为「海关审核记录仍对应当前回执版本 + 物流来源摘要未变」，不再查 `purchase_basis`（电商没有财务审核）；
- 完结条件：`policy/document_policy.missing_documents` 电商只要求**回签合同**（合同随通知生成、无 NS 报关资料可下载）；
- 节点展示：`task_mapper.steps` 电商「审核」节点文案为「海关审核」，「资料准备」显示「合同随通知实时生成」；详情页隐藏子采购合同归档卡片与报关资料区块，回签合同上传保留。

## 6. 分模块改动（已落地）

| 模块 | 文件 | 改动 |
| --- | --- | --- |
| 迁移 | `0075` / `0077` | 子采购单加 `business_line`、`logistics_declaration_id` |
| review | `policy/customs_origin_policy.py`、`service/customs_approval_service.py` | 放开物流来源审核；电商单审分支发布 `EcommerceApproved` |
| review | `service/ecommerce_review_reader.py` | 电商依据只读门面 `ecommerce_approvals_current` |
| source | `service/ecommerce_order_service.py` | 从完整 `sources` 派生电商子采购单；缺失时拒绝生成任务 |
| source | `service/ecommerce_contract_service.py` + `policy/ecommerce_contract_policy.py` | 合同实时生成、附件名 |
| source | `dao/purchase_order_dao.py` | `ecommerce_heads` / `ecommerce_orders` / `insert_ecommerce_order` |
| task | `service/task_generation_service.py` | 电商任务直接 `notify_pending` |
| task | `service/delivery_snapshot.py` | 电商附件内存生成 |
| task | `service/basis_guard.py` | 电商依据校验分支 |
| task | `policy/document_policy.py`、`mapper/document_mapper.py`、`service/progress_service.py`、`service/task_service.py`、`mapper/task_detail_mapper.py` | 完结、节点、详情适配 |
| 前端 | `components/TaskDocuments.tsx` | 电商隐藏归档与报关资料区块，提示「随通知生成」 |

## 7. 无 CD 号的处理

`task_tasks.record_no` 电商置空；展示与标识统一用子采购单号（PO 号）/ 柜号 / 真实报关号；电商不生成报关单、销售合同、报关发票三类 NS 资料。

## 8. 待确认项（截至 2026-12-11）

1. **带 `sources` 的真实物流样例**：本地库柜 1836 快照 4 行、`sources` 为 0 行，`_from_sources` 分支只在隔离测试验证；且 `(declaration_id, packing_line_id)` 唯一约束能否覆盖真实数据待实测。
2. **柜 1836 的海关回执**：未导入，电商审核入口在真实库中尚无数据可点。
3. **合同头部缺失字段**：供方地址/联系人/电话/传真、供方代码、需方（`BUYERS`）信息均无来源，现输出空值；需业务补录或指定来源。
4. **请购单号口径**：现用真实报关号，若应以海关回执「合同号」为准需扩展读取。
5. **印章**：电商采购抬头不在外贸 `STAMPS` 名录，现不盖章；是否需要新模板与印章待定。
6. **供应商稳定身份**：物流 `sources` 只有名称，无 `supplierId`；同名不同主体无法区分。
7. **采购公司 `company_id`**：仍为空，任务列表显示「采购公司待确认」，`group_key` 按子采购单隔离。
8. **电商供应商开票群**：新建的电商供应商没有企微群绑定，任务可到「待通知」但真实群发需先配置群。
9. **回写挂母采购单**：本阶段不处理，后续需 NS 电商采购单与供应商身份。

## 9. 验证方式

- 已实现并本地验证：`backend/tests/task/test_ecommerce_contract_delivery.py`（合同实时生成、附件内存字节、完结口径、依据缺失拦截）、`backend/tests/review/test_ecommerce_invoicing.py`（审核 → 子采购单 → 任务，`status=notify_pending`）；
- 外贸不退化：`task` / `review` / `sync` 回归全绿，外贸仍走「合同归档 → 待通知」；
- 真实联调仍需：导入柜 1836 回执 + 带 `sources` 的物流响应，跑通「审核 → 任务 → 群发带合同」；
- 金额、并发、状态机变更需在隔离 MySQL 验证，不以 SQLite 结果代替。
