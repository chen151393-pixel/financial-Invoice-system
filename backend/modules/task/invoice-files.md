# 任务详情的进项发票文件

## 接口与归属

`GET /api/tasks/{task_id}` 和 `GET /api/task/supplier-tasks/{task_id}` 均新增 `invoiceFiles`：

- `items`：当前任务子采购行已通过且复核有效的进项发票，按发票与报关单各保留一项。
- 每项包含 `invoiceId`、`invoiceNumber`、`recordNumber`、`orderNumbers`、`uploaded`、`filename`、`archivePath`、`uploadedAt`、`uploadedBy`。
- `orders`：以子采购单 ID 和报关单为分组键，包含 `orderId`、`orderNumber`、`recordNumber` 和该单的 `invoices`；没有有效关联发票的子采购单也保留，明确展示待关联。一单多票、一票多单均来自已通过分配，不按名称猜测；`items` 继续保留去重后的文件事实。
- `pendingCount` 和中文 `summary` 由后端生成；`upload` 为 `allowed/reason`，已被替代、来源变化、无有效关联或共享盘未配置时禁用。
- `archiveStatus` 和 `archiveStatusLabel` 用于完结资料中的独立文件状态：无有效关联为 `unmatched`（待比对关联），存在未上传的关联发票为 `missing`（待上传），已关联发票均归档为 `ready`（已关联发票文件已齐）。此处不推断子采购单是否已收齐，也不改变现有任务自动完结规则。

task 经 matching 的 `public.invoice_file_scope` 读取有效分配及文件事实，不访问 matching 私有表。同一发票分配到多张报关单时，各报关单单独展示归档状态；同一报关单内重复引用的发票合并展示子采购单号。待审核、已取消、待复核、已失效分配以及作废、红冲票不进入清单。

## 上传与显示

任务详情“发票比对”节点中，进项发票文件默认折叠，展开后按子采购单查看对应发票、上传状态和归档路径；原资料准备节点只保留合同与报关资料。完成节点及右侧完结资料单列进项发票文件状态，提供回到发票比对节点补件的入口。NS 下载的报关发票及完结缺件提示明确标为“报关发票（NS 下载）”，不能替代供应商开具的进项发票原文件。

应用组合层复用原发票上传弹窗及 `POST /api/matching/invoice-files/upload`，保持 PDF/JPG/PNG、每份最高 10 MB、按票号识别、已通过比对后归档及不同内容不覆盖规则。该弹窗与开票跟进列表的批量上传共用逻辑；有处理结果后关闭窗口会刷新当前详情，未提交时关闭不刷新。

本次只增加文件清单与上传入口，不修改收票金额、审批、任务完结或 NS 回写规则，无数据库迁移。页面状态基于归档记录，不在每次读取时扫描共享盘校验文件是否仍然存在。

## 验证

`backend/tests/test_task_invoice_files.py` 覆盖真实隔离上传前后的详情、当前任务范围、供应商合并、失效分配、作废票、跨报关单保留及 HTTP 响应；`frontend/tests/task-documents.test.mjs` 覆盖折叠清单、归档信息、未知/空状态和原回签区域。

## 查询装配

发票与归档事实仍由 matching 的只读门面提供；app.py 将该查询函数显式注入 TaskService，详情装载器在原只读 Connection 中使用，task 不直接导入 matching。单任务和供应商合并详情共用该装配，未配置查询能力时不以空文件列表冒充真实结果。
