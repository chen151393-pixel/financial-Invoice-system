# 文档索引

本页只维护阅读入口和文档适用范围。当前架构、业务规则、代码实现和部署事实分别维护，不以历史方案或旧测试结论覆盖当前行为。本地以 `test` 为开发基线，未提交改动查看 Git 状态，目标环境是否部署须另行核实。

## 默认阅读顺序

先读 [AGENTS.md](../AGENTS.md) 和[根 README](../README.md)，按任务查看[当前架构](architecture/README.md)、对应模块 README 及其链接的规则。仅前端界面修改读取 design.md 与前端设计规范；仅后端改动无需加载视觉资料。

历史资料与标记为“历史”的章节只在追溯、兼容、回归或用户要求时阅读，不是新功能的默认输入。文件名带 plan 不等于全篇未实施，按文首和模块说明区分已接入与待实施。

## 当前架构与开发规范

| 文档 | 用途 |
| --- | --- |
| [当前架构](architecture/README.md) | 模块职责、跨模块读取与事件、数据库边界及待收口事项 |
| [后端规则](architecture/backend-rules.md)、[前端规则](architecture/frontend-rules.md) | 当前分层、复用、接口与路由要求 |
| [数据库设计](architecture/database.md) | 数据约束、版本/事务契约与明确标记的基线历史 |
| [表与迁移对照](mysql/schema-map.md) | 自动生成的当前表归属、迁移版本和字段字典入口；不代表目标库已升级 |
| [字段字典](mysql/current-data-dictionary.md) | 当前实体字段的中文含义、类型和实现边界；不在索引复制表数/字段数 |
| [目录地图](project-structure.md) | 正式目录、入口与统一业务 MySQL 边界 |
| [系统链路](system-chain.md) | 页面 → API → 模块、事件次序及尚待衔接事项 |
| [性能、发票比对与稳定性](performance-and-reliability.md) | 正式测量、已实现优化、准确性/实时边界及验收目标；不把本地通过当作上线或倍数收益 |
| [后端目录](../backend/README.md)、[后端配置](python-backend.md)、[Docker 部署](docker-deploy.md) | 运行、配置、升级与恢复 |
| [设计基准](../design.md)、[前端统一规范](frontend-conventions.md)、[UI 组件库](ui-components.md) | 视觉、界面工程和标准组件实际入口 |
| [文件忽略与清理](ignored-files.md) | 可再生产物与配置/数据的保留边界 |

## 当前模块与业务规则

| 模块 | 后端说明 | 前端说明 | 专题规则或运维 |
| --- | --- | --- | --- |
| identity | [身份与权限](../backend/modules/identity/README.md) | [会话](../frontend/src/modules/identity/README.md) | [飞书身份权限方案与实施边界](feishu-identity-plan.md) |
| source | [来源与合同](../backend/modules/source/README.md) | 无独立页面（来源能力由同步与核对页面使用） | [来源读取](finance-source-reader.md)、[PL 脚本接入](pl-script-integration.md) |
| sync | [同步与计划](../backend/modules/sync/README.md) | [同步工作区](../frontend/src/modules/sync/README.md) | [柠檬云后台任务](lemon-background-sync.md)、[NS 计划已实施/未实施范围](ns-customs-background-sync-plan.md) |
| review | [财务核对与海关回执](../backend/modules/review/README.md) | [审核页面](../frontend/src/modules/review/README.md) | 本地已接入 0059 抬头功能，目标环境迁移与部署另行核实 |
| task | [开票任务](../backend/modules/task/README.md) | [任务页面](../frontend/src/modules/task/README.md) | [进项发票资料](../backend/modules/task/invoice-files.md)、[指定合同补存工具](contract-recovery-20261126.md) |
| invoice | [发票导入与版本](../backend/modules/invoice/README.md) | [发票台账](../frontend/src/modules/invoice/README.md) | [柠檬云接入](lemon-invoice-sync-plan.md) |
| matching | [整单匹配与兼容边界](../backend/modules/matching/README.md) | [比对页面](../frontend/src/modules/matching/README.md) | [当前整单匹配规则](matching-whole-order-rules.md)：一票多单、一单一票；旧逐行契约另列兼容范围 |
| settlement | [收汇、结汇与资料](../backend/modules/settlement/README.md) | [收汇页面](../frontend/src/modules/settlement/README.md) | 收汇总览、银行流水、香港中转与直接收汇以模块说明为准 |
| writeback | [专用 NS 回写](../backend/modules/writeback/README.md) | [回写页面](../frontend/src/modules/writeback/README.md) | [部署与验证](ns-writeback-prepare.md)；不能按旧执行器删除清单处理 |

## 当前集成与专题

| 文档 | 适用范围 |
| --- | --- |
| [物流最终报关回传](logistics-customs-sync.md) | 服务端主动拉取、完整轮次对账、版本、配置与部署边界 |
| [NS 适配器](../backend/integrations/netsuite/README.md)、[权限说明](netsuite-vendor-invoice-permissions.md) | NS 认证、请求与记录权限 |
| [供应商账单只读查询](ns-vendor-bill-query.md)、[查询契约](ns-vendor-bill-query-api.md) | 查询接口、字段与部署记录；线上修订须另行核实 |
| [NS 回写方案](ns-invoice-writeback-plan.md)、[账单回写方案](ns-vendor-bill-writeback-plan.md) | 设计依据；当前已接入和未验收边界以 writeback README/部署说明为准 |
| [字段映射](netsuite-pl-lookup.json)、[财务来源接口](finance-source-api.md)、[PL 保存](pl-storage.md) | 来源字段、关联与既有保存用例 |
| [柠檬云账号绑定](lemon-account-binding.md)、[接入与运维](lemon-invoice-sync-plan.md) | 现有绑定、两版账套、手动取票和版本保存 |
| [免费版接入方案](lemon-free-edition-plan.md) | 已接入账套合并与免费版商品明细；第 1 节保留实施前差距，第 5 节为明细接入边界 |
| [企微通知](wecom-supplier-notification-plan.md) | 群发提交与回执；群主确认、幂等和未知结果保护 |
| [企微 RPA 方案](wecom-rpa-channel-plan.md) | 独立方案与保留成果；未因工作树清理并入正式通知链路 |
| [总体工作台](invoice-workbench.md)、[发票状态筛选](invoice-match-status-filter.md) | 已有页面统计口径与操作 |
| [系统实现与查询审查](system-performance-audit-2026-12-16.md) | 接口分段计时、联表审查、索引和字段清理 |
| [MySQL 资料入口](mysql/README.md) | 当前迁移入口与历史 SQL 的区分 |

docs/mysql 中早期六表、八表及增量 SQL 是设计资料，不是统一升级入口。表结构变更只进 backend/migrations；已有 v2 数据与历史审计不按旧“测试数据不迁移”说明清空。

## 历史与替代关系

| 历史资料 | 当前替代入口 |
| --- | --- |
| [早期架构方案](history/architecture-plan.md)、[v2 迁移与验收](history/architecture-v2-transition.md) | 当前架构、后端/前端规则及各模块 README |
| [原逐行匹配方案](lemon-invoice-matching-plan.md)、[逐行/部分开票历史](history/matching-line-allocation.md) | matching README 与当前整单规则；不恢复一单多票或旧请求体 |
| [11 月试用排期](launch-plan-2026-11.md) | 根 README 的当前能力与各模块实际边界；旧日期不是当前交付承诺 |
| [数据库增量方案](history/database-incremental.md) | 当前数据库约束、生成图、实体与迁移 |
| [存储执行方案](history/document-storage-execution-plan.md)、[PL 关联审查](history/pl-join-design-review.md) | source/review/task 模块及当前来源接口 |
| [Suitelet 早期方案](history/ns-suitelet-realtime-plan.md)、[PL 旧页面](history/pl-lookup.md) | PL 脚本接入与 source 模块 |
| [参考项目审查](history/reference-project-review.md) | 当前架构；参考项目不决定本项目技术栈或目录 |
| [历史实施记录](history/implementation-notes.md)、[本地清理记录](history/local-cleanup-inventory-20261208.md) | 保留时点与操作证据，不作为当前业务规则和测试结果 |

新增业务规则优先更新所属模块及其唯一专题正文，索引只链接；阶段日志放 history。已有多处重复陈述时保留一个当前入口，其余注明替代关系。
