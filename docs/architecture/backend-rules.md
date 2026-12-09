# 后端规则

状态：**已确认（2026-10-09）**。适用于 `backend/` 下的全部代码。总体设计见[架构设计](README.md)。

技术栈固定：Python 3.11 + FastAPI + SQLAlchemy Core + Alembic + MySQL 8。不更换框架，不引入 ORM 模型类。

## 1. 三条基本原则

1. **规则写在所属模块里**。新增或修改业务规则，只改该规则所属模块的代码；不写进 `app.py`、`core/`、`integrations/` 或前端。
2. **不写大文件**。一个文件只负责一个业务对象（一张表、一个资源、一组用例），按模块和业务对象划分、便于审查；行数参考第 6 节，不作硬性限制。
3. **模块之间低耦合**。参照 Java 微服务：模块只通过门面（`public.py`）读取彼此的数据，通过事件通知彼此；修改一个模块的内部实现，不需要改其他模块。

## 2. 目录

```text
backend/
├── app.py              只做装配：创建引擎和适配器、构造 Service、注册路由、登记事件订阅、启动调度器
├── __main__.py         启动入口
├── manage.py           运维命令：数据库初始化、升级、导入
├── core/               与业务无关的公共能力（见第 3 节）
├── integrations/       外部系统适配：netsuite/、lemon/、wecom.py、contract_archive.py
├── modules/<module>/   业务模块（见第 4 节）
├── migrations/         唯一迁移链（从 0001_baseline 开始，版本表 schema_version）
└── tests/<module>/     与模块同名的测试目录；core 的测试放 tests/core/
```

依赖方向：`modules` → `core`、`integrations`；`integrations` → `core`；`core` 不依赖任何人。

## 3. 公共能力：优先复用

新增公共代码前，先确认下表中没有可用的实现。公共目录只放**与业务无关、至少两个模块使用**的能力。

| 已有代码 | 用途 | 规则 |
| --- | --- | --- |
| `core/config.py` | 读取配置 `load_settings()` | 新配置项加在这里，不在模块里直接读环境变量 |
| `core/database.py` | 创建引擎 | 当前唯一的业务数据库入口 |
| `core/schema.py` | `identifier()`、`document`、`table_options` | 新表的字符串主键、长文本、MySQL 表选项都用它 |
| `core/errors.py` | `ApiError(status, message)` | 所有业务错误都抛它，不自定义异常响应格式 |
| `core/dto.py` | `StrictModel`（禁止多余字段、严格类型） | 所有请求 DTO 继承它 |
| `core/dependencies.py` | `Owner` 当前身份依赖 | 路由取当前身份只用它 |
| `core/middleware.py` | 请求保护、统一错误响应 | 不在路由里自己捕获异常拼响应 |
| `core/events.py` | 进程内同步事件总线 `EventBus` | 模块间写入只经事件（第 5.2 节） |
| `core/named_lock.py` | MySQL 命名锁（SQLite 测试为空操作） | 覆盖"读取外部数据 → 保存"的互斥，如来源同步、发票导入 |
| `core/names.py` | `normalize_name()` 名称规范化（数据库设计第 5.2 节） | 写入 `*_normalized` 列与比对前统一使用，不在模块里另写一套 |
| `core/unit_labels.py` | 单位码展示 `unit_label(value, names)` | 字典由调用方提供；纯函数不查库、不换算数量；数据读取仍归 source |
| `integrations/netsuite/` | NS 认证与请求 | 不在模块里直接发 NS 请求 |
| `integrations/lemon/` | 柠檬云 open2 | 同上 |
| `integrations/wecom.py` | 企微群查询 | 同上 |
| `integrations/contract_archive.py` | 合同共享盘 | 同上 |

后台运行器已经在 `sync/service/scheduled_worker.py` 等文件中实现，见第 9 节；不按旧方案另建 `core/scheduler.py`。

## 4. 模块内部结构

参照 Java 分层（controller / service / dao / entity / dto / vo），每层一个目录，**层目录内一个文件对应一个业务对象**：

```text
modules/task/
├── README.md                    职责、拥有的表、门面接口、事件、HTTP 接口、状态说明
├── public.py                    门面：其他模块唯一可导入的文件（含事件契约）
├── controller/
│   ├── task_controller.py
│   ├── document_controller.py
│   └── supplier_group_controller.py
├── service/
│   ├── task_service.py
│   ├── task_line_service.py
│   ├── document_service.py
│   ├── notification_service.py
│   └── supplier_group_service.py
├── dao/                          一张表（或头表 + 行表）一个文件
│   ├── task_dao.py
│   ├── task_line_dao.py
│   ├── document_dao.py
│   ├── notification_dao.py
│   └── supplier_group_dao.py
├── entity/                       一张表一个文件，与 dao 对应
├── dto/                          与 controller 对应
├── vo/                           与 controller 对应
├── mapper/                       按需：行 ↔ VO 的纯转换
└── policy/                       按需：状态机、数量金额规则（纯函数）
```

- 只建用得到的层目录；简单模块可以没有 `mapper/`、`policy/`。
- 同一业务对象在各层的文件名一致：`task_dao.py`、`task_service.py`、`task_controller.py`。看文件名就能找到同一对象的所有代码。
- 旧模块迁移已经完成，不再从已删除的 reconciliation 等目录恢复代码。现有模块内文件按本次业务对象渐进整理，不为目录形式重写无关功能。

### 4.1 各层职责

| 层 | 可以做 | 不可以做 |
| --- | --- | --- |
| `controller/` | 声明路由、接收 DTO、取当前身份、调用 Service、返回 VO | 写 SQL、算金额、判断状态、调用外部系统、调用 DAO |
| `dto/` | 必填、类型、长度、格式、范围校验 | 查询数据库 |
| `service/` | 业务用例、事务边界、调用本模块 DAO、调用其他模块门面、发布事件 | 拼 SQL、处理 HTTP 请求对象 |
| `policy/` | 状态机、数量金额规则、可操作判断（`allowed/reason`） | 访问数据库或外部系统 |
| `dao/` | 本模块表的查询、加锁、增删改；参数接收调用方的 `connection` | 提交事务、决定业务状态、调用外部系统、访问其他模块的表 |
| `entity/` | 用 `Table(...)` 显式定义本模块的表 | 定义其他模块的表 |
| `vo/` | 响应结构、金额字符串、`allowed/reason` | 业务计算 |
| `mapper/` | 数据行、业务对象、VO 之间的纯转换 | 查询、校验流程 |
| `public.py` | 暴露只读查询函数、事件契约 | 暴露 DAO、Entity、内部 Service |

## 5. 模块之间

### 5.1 门面调用（只读）

- 只能导入其他模块的 `public.py`，读取依赖方向以[架构设计](README.md)第 3.1 节为准，禁止循环。
- 门面返回普通数据类或字典（相当于微服务的响应 DTO），不返回数据库行对象。
- 门面的签名就是模块之间的契约，修改时同步修改调用方并在 README 中说明。
- 依赖在 `app.py` 中构造并注入 Service，Service 不自行创建其他模块的对象。

### 5.2 事件（写入其他模块的唯一方式）

```python
# app.py:create_events 中的实际订阅顺序；事件契约在 review/public.py。
# InvoiceReady 表示当前财务与海关两项审核均通过。
events.subscribe(InvoiceReady, on_review_approved)
events.subscribe(InvoiceReady, partial(ledger_service.on_review_approved, events=events))
```

- 订阅方在发布方的事务中同步执行，使用传入的 `connection`；任何一方失败，整个事务回滚。
- 订阅方不能调用外部系统、不能开启新事务。
- 发布方不知道谁在订阅；新增订阅不需要修改发布方。
- 事件名用过去式：`ReviewApproved`、`AllocationChanged`、`SourceChanged`。

**2026-10-15 已实施补强**：版本、失效传播和事件次序以[数据库设计第 10.7 节](database.md#107-门面事件与事务契约)为准。`ReviewApproved` 表示财务审核事实；`InvoiceReady` 双审核放行后在同一事务中由 task 先生成 / 换版，再由 matching 重算；顺序在 app 显式登记与测试。已实现 `InvoiceChanging` 的发票换版前锁定、`InvoiceChanged` 的分配失效传播，以及 `SourceChanged` → `PurchaseBasisInvalidated` 的来源与审核依据失效传播。task 消费的是带当前依据 ID、账本摘要的绝对合计，不读取 matching 私有表，也不重复累加事件。

### 5.3 检查

`tests/test_architecture.py` 静态检查跨模块导入、文件与业务模块依赖循环，以及 `core/` 和 `integrations/` 对业务模块的依赖。DAO 表归属、动态调用和事务仍须审查，不能把静态检查通过等同于这些约束全部满足。模块连接方式见[架构设计](README.md)第 3.1 节。

## 6. 文件大小

2026-10-22 调整：行数只作参考，不作硬性限制。拆分以"按模块、按业务对象划分，便于审查"为准，不为凑行数拆出没有独立职责的文件。

| 文件 | 参考行数 |
| --- | --- |
| `dao/*.py` | 200 行 |
| `service/*.py`、`controller/*.py` | 300 行 |
| 其他文件 | 300 行 |
| 单个函数 | 60 行 |

文件明显承担多个业务对象、难以审查时，按业务对象或用例拆分，不新建 `utils2.py`、`common_service.py`、`helper.py` 之类的杂项文件。

## 7. 事务与外部调用

- 事务只在 Service 中开启：`with engine.begin() as connection:`。DAO 不调用 `commit()`。
- 外部调用（NS、柠檬云、企微、共享盘）不放在数据库事务内。顺序固定：**事务外读取外部数据 → 短事务内重新校验版本并写入**。
- 需要防并发的写操作，在事务内用 `SELECT ... FOR UPDATE` 锁定相关行；按固定顺序加锁：来源 → 审核 → 任务 → 任务行 → 发票 → 分配。
- 写接口带 `requestId` 保证幂等；依赖读取结果的确认操作带读取时返回的 `snapshot`/`revision`，不一致返回 409。
- 已实施：涉及来源、审核依据、发票或分配的写用例，统一先取得业务库开票账本命名锁，再取账户锁与上述行锁；订阅方复用锁和 Connection，不反向加命名锁。发票换版前必须准备受影响范围并按序锁定，不能先改票头再反向锁任务。全部关联入口已统一切换；后续变更仍须以 MySQL 并发验收，不能仅修改一个事件处理函数。不进入事件链的本模块写入改用模块写锁 `transaction(engine, "模块名")`，适用条件与已移出清单见[数据库设计](database.md)第 10.7 节“锁域细化”。行锁等待超时与死锁由 `write_lock` 统一转为 409 `lock_conflict`，Service 不另写一套转换。

## 8. 数据库

表结构以[数据库设计](database.md)为准。

- 一个数据库（业务 MySQL）、一个引擎。每张表只属于一个模块，归属见[架构设计](README.md)第 5.1 节；只有所属模块的 DAO 可以读写。
- **表名以模块名开头**：包括 `identity_`、`source_`、`review_`、`task_`、`invoice_`、`matching_`、`sync_`、`settlement_`、`writeback_`；具体表与主键以实体和迁移为准。
- 主键 `BIGINT UNSIGNED AUTO_INCREMENT`；时间 `DATETIME(6)` 存 UTC；每张表有 `created_at`、`updated_at`。
- 金额、数量用 `DECIMAL`，Python 中用 `Decimal`，禁止 `float`；接口中以十进制字符串传递。
- 模块内建外键；**跨模块只保存 ID，不建外键**。
- 表在模块 `entity/` 中用 `Table(...)` 显式定义，不用 `autoload_with` 反射；测试比对 `entity/` 定义与迁移结果一致。
- 迁移只写入 `backend/migrations`，文件名 `NNNN_<module>_<说明>.py`；一个迁移只修改一个模块的表；提供 `downgrade`，无法回退时在文件开头写明原因。已执行过的迁移文件不修改。新增或修改迁移、实体后运行 `npm.cmd run db:map` 更新[表与迁移对照](../mysql/schema-map.md)，并在[字段字典](../mysql/current-data-dictionary.md)补充 `### 表名` 小节，`test_schema_map.py` 会检查。
- 业务记录不物理删除：来源停用用 `is_active`，业务记录用状态（`superseded`、`rejected`、`cancelled`）。
- 文件（合同等）不存数据库，只保存路径和 SHA256。
- 2026-10-15 已实现 `review_purchase_bases`、`invoice_versions` 的实体定义及 `0006`、`0008` 建表迁移。在线升级保留已进入 v2 的审核、发票和分配：复制原审核快照、冻结既有发票版本，将历史依据或换算证据不足的记录标记待复核并保留原占用；不能套用“旧测试数据不迁移”而清空 v2 台账。

## 9. 定时任务

- 定时计划与持久批次归 `sync`；复用 `service/scheduled_worker.py`、`ns_plan_worker.py` 和既有 Service，不新增另一套调度或保存规则。装配与启停在 `app.py`。
- 同一任务同一时间只运行一个实例（数据库锁）。
- 计划、批次、分页与日期分片写入 sync 所属表，实际归属见模块 README。NS 当前按创建日期窗口回扫，`sync_cursors` 修改时间增量游标尚未启用，不能把建有游标表写成已实现增量同步。
- 页面上的"立即同步"调用同一个 Service。

## 10. 接口

- 路径 `/api/<module>/<资源>`：

  | 模块 | 前缀 |
  | --- | --- |
  | identity | `/api/session`、`/api/identity` |
  | source | `/api/source` |
  | sync | `/api/sync` |
  | review | `/api/review` |
  | task | `/api/tasks`；现有合并任务、应收看板和人员关联使用 `/api/task/*`，具体以 Controller 和模块 README 为准 |
  | invoice | `/api/invoices` |
  | matching | `/api/matching` |
  | settlement | `/api/settlement` |
  | writeback | `/api/writeback` |

- 查询用 `GET`，条件复杂时用 `POST /<资源>/query`；动作用 `POST /<资源>/{id}/<动作>`。
- 只返回 VO；金额、数量是十进制字符串；可执行操作返回 `{ allowed, reason }`。
- 列表返回 `{ items, total, page, pageSize }`，分页、筛选、统计都在后端。
- 错误统一为 `{ "error": "中文说明" }`（沿用 `core/middleware.py` 现有格式），需要字段级提示时增加 `fieldErrors`。
- 接口退役前核实前端、脚本、外部调用和测试，记录退出条件。matching 的旧逐行接口仍有兼容及测试调用，不因正式页面已切换就直接删除。
- 改路径时，旧路径在一个版本内保留并转发到新实现，之后删除。

## 11. 身份

当前 identity 已接入飞书登录、人员部门同步、角色与页面授权，并保留应急管理员账号密码登录。路由通过 `Owner` 取得身份，每次请求重新验证身份及页面权限；具体业务操作权限仍在所属模块校验。页面授权不代替操作条件，也不信任前端提交的角色。身份与历史数据范围见[identity 模块](../../backend/modules/identity/README.md)。

## 12. 状态机

- 状态和允许的转换集中定义在所属模块的 `policy/`：

  ```python
  TRANSITIONS = {
      "awaiting_invoice": {"partially_received", "completed", "superseded"},
      ...
  }
  ```

- 状态只能通过 Service 中的一个函数修改，修改前检查转换表；不在代码中散落写状态字符串。
- 由数据汇总得出的状态（如任务收票进度）不提供手动修改接口。

## 13. 测试与检查

- 测试放 `tests/<module>/`，文件名 `test_<业务对象>_<用例>.py`。
- 金额、状态转换、并发、迁移相关的改动必须有针对性测试。
- 锁、并发、占用测试用 `@pytest.mark.mysql` 在 MySQL 8 上运行；没有 MySQL 时显示为跳过，不能算作通过。
- 提交前运行：

  ```bash
  python -m ruff check backend
  python -m ruff format --check backend
  python -m pytest backend/tests
  ```

## 14. 文档与注释

- 模块 README：职责、拥有的表、门面接口、发布和订阅的事件、HTTP 接口、状态说明。接口或表结构变化时在同一个提交内更新。
- 注释用中文，解释业务原因和边界，不逐行翻译代码。
