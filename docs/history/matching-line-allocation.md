# 逐行与部分开票的历史实现

适用范围：2026-10-28 至 2026-10-29 的匹配实现记录，已由[当前整单规则](../matching-whole-order-rules.md)及[matching 模块](../../backend/modules/matching/README.md)替代。旧请求体 lines[]、部分开票和旧页面描述不得恢复到新业务；当前仍保留的旧逐行接口须按兼容退出条件处理。

## 手动整单关联（2026-10-29）

人工关联的最小单位改为整张子采购单；可部分开票。

- `POST /api/matching/manual-orders/candidates/query`（`invoiceId`、`invoiceItemId`、`keyword`，沿用 `CandidateQuery`）：有效任务行按子采购单号、母单号、供应商、品名、报关单号筛选后按子采购单归并，读取整单全部有效来源行及其任务行（含已开完的行）。返回每张单的合计剩余应开（单位或币种不同时为空）、发票行对全部可分配明细剩余应开的整单比对与置信度、`block`、`lines`（未开完的明细）。按置信度、备注命中、单号排序。`keyword` 为空时 `rows` 只含置信度最高、可选且置信度大于 0 的一张（没有则为空），`total` 为全部候选张数，供页面默认展示；`keyword` 非空时至少 3 个字符（否则 400），最多返回 20 张。整单资格与自动建议共用 `order_group_policy.order_shares`：任一明细不在有效应开范围、依据变化、已按差异结束或进度不一致时整单不可选；已开完的明细不列出。
- `POST /api/matching/manual-orders`（`requestId`、`invoiceId`、`invoiceItemId`、`purchaseOrderId`、`invoiceVersionId`、`lines[{purchaseLineId, quantity, amount}]`、`note`、可选 `replaceAllocationId` + `replaceReason`）：`lines` 必须恰好覆盖该单当前全部可分配明细，数量与金额可为 0（本票不开）但须成对，至少一行大于 0。服务在账本锁内重新读取，取消被替换的原关联（须为本票已确认记录），写入整组分配（`checks.group.manual`，置信度为空，页面显示“人工关联”），随即按整单审核规则逐条通过（`group_view_service.approve_rows`）。存在不一致项或超出剩余应开时须填写说明；超出发票行容量、同行已有待审核建议、明细不一致等返回 409；任一失败整体回滚。重复提交按派生请求编号与请求指纹返回原结果，不同内容复用编号返回 409。
- 旧逐行接口 `POST /candidates/query`、`POST /allocations`、`POST /allocations/{id}/replace` 详情页已不再调用，保留给既有测试与可能的外部调用方；确认无调用方后删除。无数据库迁移，不触发 NS 写入。
- 验证：`backend/tests/test_matching_manual_order.py`（整单候选与明细、部分开票整组保存并通过及幂等、须覆盖全部明细、发票行容量与超开说明回滚、待审核建议阻止）。


## 整单匹配规则（2026-10-29，替代逐行建议）

一个发票行对应一张或多张**完整**子采购单，不拆分子采购明细行；审核整组通过或驳回。

1. **召回**：备注命中子单或母单时，只在命中的子采购单（母单取其全部子单）中组合；都未命中才按供应商模糊匹配召回。
2. **整单资格**：子采购单全部有效明细都有当前开票任务与审核依据、币种明确、未按差异结束，且每行品名唯一对应一条发票行、单位相同（按单位字典名称）。
3. **组合**（`policy/order_group_policy.py`）：所选子采购单的剩余应开数量与含税合计须与发票行**完全相等**；先求覆盖整张发票的唯一组合，不成立时逐行求只涉及该行的唯一组合。没有组合、组合不唯一（如两张单金额相同可互换）、部分开票、超开或单位不同时**不自动建议**，由人工在详情页手动关联中处理（详情页的“整张子采购单匹配”表单已于 2026-10-29 移除，后端接口保留）。
4. **比对项**（`policy/group_comparison_policy.py`，权重 `GROUP_WEIGHTS` 在 `comparison_policy.py`）：子采购单号 15、销售方与供应商 15、购买方 5、品名 15、单位 10、数量合计 15、合计金额（含税）15、税额 10。
   - **供应商模糊匹配**（`supplier_result`）：去掉括号内容、“股份有限公司/有限责任公司/有限公司/公司”后缀和开头地名（省级简称、常见城市及“省/市/区/县”结尾的行政区名）后，相同或互相包含为一致；否则相似度 ≥ 0.6 为部分一致（须填写说明），更低为不一致。逐行比对与召回使用同一规则。
   - **税额**：子采购税额 = 各税率的含税合计 × 税率 ÷（1 + 税率），按税率四舍五入到分，与票面税额相差不超过 0.05 元为一致。税率来自 NS 子采购明细税码（source `tax_rate`），未同步时显示“未校验”、不要求说明。
   - **合计金额**：发票行价税合计对该行对应子采购明细的含税合计，容差 0.01 元；多行发票按各行对应范围汇总，不在每行重复整张采购单总额。原申报价项已移除，不再重复展示金额核对。
5. **存储与审核**：组内每条子采购明细仍单独记一条分配（任务按行计算收票进度），`checks.group` 保存组 ID 与子采购单 ID。`POST /api/matching/groups/{groupId}/confirm`（`invoiceId`、可选 `invoiceVersionId`、`note`）在同一账本事务内逐条通过，任一条失败全部回滚；需说明时说明作用于全组；同一操作重复提交返回原结果。`POST /api/matching/groups/{groupId}/reject` 整组驳回。组内记录不能单独通过或驳回（409）；批量通过按组处理，组内任一条不满足条件时整组跳过。
6. **视图**：`GET /api/matching/invoices/{id}` 新增 `groups`（`orders`、各发票行 `checks/confidence/quantity/amount/lines`、`noteReasons`、`confirm/reject` 能力、`allocationIds`），按当前来源实时重算。另返回 `linkedGroups`，仅包含组内全部已确认、依据有效且有整单应开快照的关联；复用整单展示结构，`confirm/reject` 均不可用。已关联详情沿用审核时保存的比对项、置信度及 `orderShare` 应开数量金额，不按收票后的剩余量重算。少开时同时保留实际关联数量金额，不能将分配量冒充整单应开。

   2026-10-30：`linked_comparison_service.py` 提供已关联整单只读视图，`group_comparison_view.py` 复用待审与已关联的展示投影。部分取消、待复核、来源缺失或旧记录缺少整单证据时不组装完整已关联整单，前端逐条展示原分配详情。读取不写库，不修改审核与任务进度，无迁移、不调用 NS。验证见 `test_matching_linked_details.py`。
7. **换算**：页面不再填写换算分子、分母与换算证据，默认 1 / 1；单位不同时以审核说明作为数量口径依据（单位不一致本身要求说明）。接口仍接受换算参数供既有调用方使用。
8. **迁移影响**：已有的逐行或拆分建议保留，点“重新生成建议”时由整单建议替代；已逐条通过的分配不动，如需改为整单，请先删除这些关联再重新生成。无需 matching 表结构迁移；source 新增迁移 `0038`（子采购明细税率）。

验证：`test_matching.py`、`test_matching_order_priority.py`（召回范围、供应商模糊规则、组合唯一性）、`test_matching_whole_order.py`。


## 整张子采购单匹配（2026-10-28）

- 详情页主入口以整张子采购单为候选，按备注中的子单或母单优先排列；显示供应商、采购公司、账套、完整明细数与剩余应开合计。不同单位或币种不强行相加。原逐行分配保留在“逐行分配与历史记录”，用于部分开票及差异处理。
- `POST /api/matching/order-candidates/query`：`invoiceId`、`keyword`、`page/pageSize`、`conversionNumerator/Denominator`；返回分页候选、`fingerprint`、`confirm.allowed/reason`、风险提示及逐行 `allocations` 预览。`source.public.purchase_order_lines` 校验整单全部有效来源行均有当前审核依据，不能将部分任务行当作整单。
- `POST /api/matching/orders/confirm`：`requestId`、`invoiceId`、`purchaseOrderId`、`fingerprint`、可选 `invoiceVersionId`、换算因子与证据、审核说明 `note`。服务在账本锁内重新生成预览并校验摘要，复用原分配审批逻辑，全部明细在同一事务提交；任一失败全部回滚。重复请求须操作者、参数和证据完全一致，不重复占用。已有确认分配的发票不能再整单分配。
- 保留票面原始行：单行汇总票按采购各行剩余数量和金额生成多条分配；每个发票行的数量、金额均须精确守恒。多行票只接受品名唯一对应，同名发票行存在歧义、混合未识别品名或合计不符时阻止整单确认，转逐行核实。不同单位仍需真实换算证据，不用金额相等代替单位校验。
- （已由 2026-10-29 整单匹配规则替代）单行汇总票存在唯一可完整分配整单时，自动建议拆到该单实际明细；重新生成替换旧待审建议并保留历史。无法形成完整整单方案时保留原逐行建议供核实，不自动确认。整单确认会在同一事务驳回该票原待审建议，并追加确认分配。
- 关键实现：`order_matching_policy.py`、`order_candidate_service.py`、`order_confirmation_service.py`、`order_proposal_service.py`；验证：`test_matching_whole_order.py`。无需数据库迁移，不执行 NS 写入。旧逐行接口仍由折叠区及已有调用方使用，待部分分配入口迁移后再删除，当前不移除。
