# 当前系统架构

适用当前本地 `test` 基线，2026-12-08 按实际入口与模块说明核对。这里规定模块边界和连接方式；业务细则由所属模块维护，代码接入、目标环境迁移、部署和真实联调分别核实。后续未提交改动以 Git 状态为准。

## 0. 文档职责与有效范围

| 内容 | 当前入口 |
| --- | --- |
| 协作流程、工作区保护和验收要求 | [AGENTS.md](../../AGENTS.md) |
| 当前能力、安装和启动 | [根 README](../../README.md) |
| 模块、前后端边界与事务原则 | 本文、[后端规则](backend-rules.md)、[前端规则](frontend-rules.md) |
| 业务规则、接口和限制 | [模块文档索引](../README.md) |
| 表结构和迁移 | [数据库设计](database.md)、[表与迁移对照](../mysql/schema-map.md)、实体与迁移文件 |
| 页面、接口和事件链 | [系统链路](../system-chain.md) |

旧分步迁移、删除清单及 2026-10-15 验收已移到[迁移历史](../history/architecture-v2-transition.md)。历史方案不覆盖当前实现，不恢复旧模块或重跑历史建表 SQL。文档与代码不一致时核对适用规则及测试，不自动以代码缺陷或文档日期决定业务规则。

## 1. 当前业务主线

```text
NS 只读来源 → sync → source 保存来源与关联
                       ↓
        review：财务审核 + 当前海关回执审核
                       ↓ InvoiceReady
        task：开票任务 → 合同与资料 → 供应商通知
                       ↑ AllocationChanged
柠檬云 / Excel → invoice → matching 整单建议与人工审核
                                   ↓ InvoiceMatchingChanged
                        writeback 专用回写任务与结果核实

review 海关回执 / source 来源 → settlement 收汇、结汇与资料包
```

NS 定时计划和柠檬云后台同步已在本地接入；计划启用、上游权限与真实数据验收另行核实。matching 当前允许一票关联多张完整子采购单，一张子采购单只能由一张发票开具；发票少开按已确认的差异结束规则处理，见[整单匹配规则](../matching-whole-order-rules.md)。底层逐行分配账本不等于开放新的一单多票业务。

## 2. 仓库目录

| 目录 | 职责 |
| --- | --- |
| frontend/ | React + TypeScript + Vite + react-router；app 装配、modules 业务、shared 公共能力 |
| backend/ | Python + FastAPI + SQLAlchemy Core + Alembic；core、integrations、modules、migrations、tests |
| netsuite/ | NS 侧脚本及 Node 测试，不是另一套本地后端 |
| scripts/ | 联动启动、Python 运行器与检查工具 |
| docs/ | 当前说明与明确隔离的历史记录 |
| package.json | 命令入口，前端依赖在 frontend/，Python 依赖在 backend/ |

构建产物为 frontend/dist，由 FastAPI 托管。旧 app/、worker/ 原型已退出主目录；现有任务隔离原型的范围见前端规则，不能以模拟结果替代正式业务接口。

## 3. 模块划分

前后端模块同名；总体工作台由现有模块提供，不预建 dashboard、exception。

| 模块 | 职责与业务规则入口 |
| --- | --- |
| identity | [飞书登录、人员部门、角色与页面权限、应急管理员](../../backend/modules/identity/README.md) |
| source | [NS 报关与采购来源、关联、供应商及采购合同取数](../../backend/modules/source/README.md) |
| sync | [NS、柠檬云与物流手动/后台同步、计划、批次和失败处理](../../backend/modules/sync/README.md) |
| review | [财务核对、当前海关回执、双审核、依据版本](../../backend/modules/review/README.md) |
| task | [开票任务、后继版本、资料归档、供应商通知与收票进度](../../backend/modules/task/README.md) |
| invoice | [发票导入、来源、版本和附件](../../backend/modules/invoice/README.md) |
| matching | [整单建议、人工关联、确认、取消、复核与占用](../../backend/modules/matching/README.md) |
| settlement | [收汇总览、银行收款、香港中转、直接收汇与资料](../../backend/modules/settlement/README.md) |
| writeback | [专用 NS 回写准备、执行、锁、审计和结果核实](../../backend/modules/writeback/README.md) |

### 3.1 模块之间如何连接

物流最终 BR 回传由 sync 主动拉取，完整轮次通过事件写入 source 独立物流资料与观察版本；更正、消失或恢复标记人工复核，不进入现有 NS 双审放行或生成采购开票任务。代码、接口、迁移与真实联调边界见[物流同步说明](../logistics-customs-sync.md)。

- 跨模块读取只导入对方 public.py；DAO 仅访问本模块表。依赖由 app.py 装配，不能绕过门面导入私有实现。
- 跨模块写入通过事件，订阅方复用发布方 Connection 与事务；订阅关系只登记在 backend/app.py:create_events。外部调用不进入这些数据库事务。
- 双审核 InvoiceReady 先生成任务，再重算匹配；AllocationChanged 更新 task 的有效收票进度。InvoiceChanging/InvoiceChanged、SourceChanged/PurchaseBasisInvalidated 处理换版及失效；具体契约见[数据库设计第 10.7 节](database.md#107-门面事件与事务契约)。
- CustomsReceiptsSaved 在同一事务中通知 settlement 登记客户名称；InvoiceMatchingChanged 通知 writeback 入队。sync 通过既有发票事件链保存，不创建第二套导入和匹配规则。
- 新增读取关系不得形成循环。已关联发票文件查询由 app.py 把 matching.public.invoice_file_scope 注入 task，task/service/task_detail_reader.py 复用当前 Connection 调用，不直接导入 matching；matching 读取 task.public.open_lines 的方向保持不变。task 收票进度仍由事件更新。架构检查同时验证文件与业务模块依赖无环。

source 的读取/保存能力及 review 的抬头选项等通过应用装配注入，不因文档中的流程箭头而允许跨模块私有调用。完整调用入口见[系统链路](../system-chain.md)，不把流程图当作所有 import 的清单。

## 4. 业务数据与前后端边界

- 所有参数、权限、金额、状态转换和可操作性在后端校验；前端只收集输入、展示后端结果并管理 UI 状态。
- 金额使用 Decimal/DECIMAL，接口传十进制字符串；显示单价的舍入结果不反向改写金额。
- 审核冻结依据与版本，来源或发票变化保留历史并重新核实；不复制旧任务缓存冒充新依据下的有效收票。
- 建议需人工审核，整单业务规则以 matching 当前规则为准；旧逐行接口的兼容范围与退出条件必须明确，不能据旧方案恢复部分开票。
- 合同生成的海关行口径与 matching 现有 NS 合同行分组尚有待衔接事项，见[匹配模块说明](../../backend/modules/matching/README.md)。不得仅改文档声称已经一致。

## 5. 数据库

一个业务 MySQL、一个连接池、一条 backend/migrations 迁移链；版本表为 schema_version。SQLite 用于显式隔离测试，不能替代 MySQL 并发验收。运行配置、升级与数据保护见[后端配置](../python-backend.md)。

当前表数、迁移版本和字段不在多个入口复制维护，以[生成的表与迁移对照](../mysql/schema-map.md)及[字段字典](../mysql/current-data-dictionary.md)为准；生成结果不等于目标数据库已升级。本地已接入 0059 海关回执抬头迁移及相关功能，部署时仍须核对目标库版本，不能据本地提交认定已上线。

### 5.1 表归属

表归属按 identity、source、sync、review、task、invoice、matching、settlement、writeback 划分，完整名单见[按模块查表](../mysql/schema-map.md#1-按模块查表)。只有所属模块 DAO 可以访问该模块表；跨模块保存 ID，不建跨模块外键。具体主键、类型与约束以实体及已执行迁移为准。

初次 v2 切换不迁移旧模块测试数据的决定不适用于现有 v2 业务台账。代码与迁移不自动清理旧库表或旧锁数据；已执行迁移不修改、不删除。

## 6. 兼容与历史边界

- business、reconciliation、audit 与旧迁移链已经退出代码，不再处于双实现过渡期。
- 旧 NS 通用执行器与当前专用 writeback 区分。专用实现须保留认证、当前连接账套核对、写入开关、白名单、不可变方案、目标锁、审计及未知结果禁止盲重试的保护；不按旧删除清单移除它。
- 前端旧地址以 paths.ts 的 legacyPaths 与路由登记为准。当前 `/sync/ns`、`/sync/lemon` 是正式入口；采购报关联查页面与网站查询接口已退役，来源同步仍复用 NS 追溯能力。
- 旧逐行匹配接口仍有既有测试与兼容契约；确认外部调用方、迁移回归验证并明确版本退出条件后才可退役。

## 7. 验证与部署边界

检查命令与交付要求统一见 AGENTS.md 和根 package.json。只改文档检查链接、锚点、内容一致性和范围；金额、权限、状态、并发与真实写入按相应模块执行专项验证。

历史测试数量、浏览器验收和数据库升级记录保留在[迁移历史](../history/architecture-v2-transition.md)，不代表当前工作区通过了同样检查。文档整理不运行真实同步、迁移、共享盘补存或 NS 写入。

## 8. 数量金额与完成规则

业务确认入口为[整单匹配规则](../matching-whole-order-rules.md)及 task/matching 模块说明。发票自身额度不可超用；差异与超开按后端资格判断、人工说明和持久依据处理，不因为单项超开就自动结束。取消、作废、红冲或依据失效后，按有效分配重算任务与差异结束适用性，保留历史。
