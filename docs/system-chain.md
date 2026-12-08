# 系统整体链路与实现关系

本页按当前本地工作区说明页面、接口和事件如何连接；业务细则回到[模块文档](README.md)，架构约束见[当前架构](architecture/README.md)。代码接入不表示目标环境部署或真实联调完成，历史方案和阶段验收不覆盖本页。

## 页面与接口

页面真实路径以 frontend/src/app/paths.ts 与 router.tsx 为准，接口以所属 Controller 为准。表格列主要入口，不是完整 API 清单。

| 页面 | 接口入口 | 归属与真实边界 |
| --- | --- | --- |
| /login、/settings/access | /api/session、/api/identity | identity：飞书、应急管理员、人员角色和页面授权 |
| /workbench | /api/matching/workbench/* | matching 汇总现有业务数据；不创建 dashboard 模块 |
| /sync/ns | /api/sync/ns/* | sync 手动分页及每日定时计划，source 保存关联来源；非修改时间增量 |
| /pl-reconciliation | /api/source/pl-comparison | source 实时只读查询与导出，不自动入库或审核 |
| /review、/review/customs | /api/review/* | 财务审核、海关回执导入/比对、当前版本双审核 |
| /tasks、/tasks/:id、/tasks/supplier/:id | /api/tasks/*、/api/task/board/*、/api/task/supplier-tasks/* | task：单任务、供应商合并任务、合同资料、通知与进度 |
| /invoice-recovery | /api/task/recovery/* | task：按开票依据与已收事实查询应收看板 |
| /suppliers 及子页面 | /api/tasks/supplier-groups、/api/tasks/external-groups、/api/task/supplier-owners | task：供应商档案、外部群与人员关联 |
| /sync、/sync/lemon 及批次详情 | /api/sync/* | sync：柠檬云授权账套、后台批次、日期分片及每日计划 |
| /invoices | /api/invoices/* | invoice：Excel/API 来源、不可变版本、明细和附件 |
| /matching、/matching/:invoiceId | /api/matching/* | matching：整单建议、人工关联、确认、取消及复核；人工审核不是 NS 写入 |
| /settlement/* | /api/settlement/* | settlement：收汇总览、银行流水、中转/直接收汇和资料包 |
| /writeback、/writeback/:id | /api/writeback/* | 专用回写任务、查询、冻结方案、预览确认、执行及结果核实 |

旧页面跳转与兼容接口以实际登记为准。/tasks/workflow-demo 是未加入正式导航的隔离原型，不代表业务成功，见[原型边界](../frontend/src/modules/task/demo/README.md)。

## 事件与事务

```mermaid
flowchart LR
  NS[NS 来源] --> SY[sync 事务外读取]
  SY --> S[source 保存来源]
  S -->|SourceChanged| R[review 失效与重审]
  C[海关当前回执] --> R
  R -->|InvoiceReady 双审核| T[task 生成任务或后继]
  R -->|ReviewApproved / InvoiceReady| M[matching 重算建议]
  L[柠檬云两版明细 / Excel] --> I[invoice 版本]
  I -->|InvoiceChanged / InvoicesImported| M
  M -->|AllocationChanged| T
  M -->|InvoiceMatchingChanged| W[writeback 入队]
  C -->|CustomsReceiptsSaved| SE[settlement 客户名称]
```

sync 的柠檬云读取通过 LemonInvoicesFetched → invoice 保存 → LemonInvoicesStored 回填同步结果。事件在同一连接和事务内同步执行，订阅顺序固定在 backend/app.py:create_events；双审核先生成任务再重算，任一步失败回滚。外部下载、通知提交和 NS 写入不放进数据库事务。

任务有效收票由持久分配和版本状态决定，AllocationChanged 提供绝对合计，不靠前端金额运算或重复累加。发票换版、作废/红冲、来源变化和依据失效保留原审计及待复核占用，重新核实后再计入有效收票。整单关联与差异结束见[匹配规则](matching-whole-order-rules.md)。

## 外部能力的启用边界

- NS：手动已提交页在后台持久处理，后续手动翻页仍由页面推进；定时回扫由计划与后台消费者推进。按 CD 的逐单补拉等未实现范围见[设计与实施边界](ns-customs-background-sync-plan.md)。
- 柠檬云：专业版和免费版已有明细读取；明细不完整时显示原因并禁止据缺失数据确认。附件自动获取尚未接入。后台任务与计划见[运行说明](lemon-background-sync.md)。
- 合同与资料：外部只读取数、文件写入共享盘和短事务登记分别处理；失败不伪造成功，原文件身份与摘要保护继续生效。
- 企微通知：已接入群发提交、目标群回执、幂等与未知结果核实；提交不等于已发送，仍需群主确认。企微 RPA 为独立保留成果，没有因清理而并入正式通知链路。
- NS 回写：专用实现已有执行能力，只有开关、脚本配置、白名单、身份与锁条件满足才可执行；未知或部分写入保留锁并走核实流程。部署记录与未验收边界见[说明](ns-writeback-prepare.md)。

数据库只有 backend/migrations 一条升级入口。启动后台消费者可能处理已经启用且到期的计划，不把正常启动描述为绝无外部调用；目录或文档整理本身不启动服务、不执行迁移、同步或写入。

## 当前待衔接事项

| 事项 | 已有实现与后续边界 |
| --- | --- |
| 合同与匹配行口径 | source 合同改按已审核海关行，matching 仍按 NS 子采购品名/单位合并。尚未完成跨两者的整体验收，不将两者写成同一分组算法；见[模块说明](../backend/modules/matching/README.md) |
| 发票文件查询的装配 | 已改为 app.py 注入现有 matching 门面，task 不直接导入 matching；与现有 matching → task 开放行读取保持单向模块依赖，查询复用同一连接 |
| 海关回执抬头 | 本地 test 已接入 0059 迁移、sync 授权账套选项和 review 前后端功能；目标数据库是否升级未核实 |
| 兼容逐行匹配接口 | 仍有旧测试和兼容契约，按现行退出条件处理，不能直接删除测试或借旧入口恢复已替代业务 |
| 目标环境与真实数据验收 | NS 脚本修订、计划启用、真实共享盘、企微目标群、MySQL 并发和真实回写分别核实；历史通过记录不是本次验收 |
