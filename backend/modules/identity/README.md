# 身份模块（identity）

业务访问由 `policy/workspace_policy.py` 统一计算，独立于岗位分工。成员保存和预览共用版本；每次 HTTP 请求核验业务端。详见[接口与上线说明](../../../docs/business-line-isolation.md)。

## 本地账号

系统管理员通过 `POST /api/identity/local-accounts` 创建独立身份，通过 `POST /api/identity/local-accounts/{id}/reset-password` 重置凭证。详见[操作与接口](../../../docs/local-accounts.md)。本地身份操作者为 `user:local:<随机标识>`。人员 DAO 默认不读取密码摘要，飞书同步和负责人目录排除独立账号。建号和重置时由管理员设置可直接登录的密码。旧版临时凭证按原有效期处理，仍可通过改密或管理员重置换成登录密码。密码更新、重置和账号停用会更新凭证版本，原会话不能继续使用。

## 导航身份读取优化（2026-11-26）

`current_owner` 在当前 HTTP 请求内复用已校验的人员、角色与页面授权，`GET /api/session` 直接返回这一份身份说明。每个新请求仍重新读取在职、启用、同步范围与授权；不设置跨请求身份缓存。停用返回 401、页面撤权返回 403 的规则保持不变。专项验证见 `tests/identity/test_page_access.py` 的单次读取与下一请求撤权用例。

飞书登录、本地密码账号、飞书部门与人员同步、角色与权限管理，以及应急管理员账号密码登录。方案与分期见 [飞书登录、部门同步与权限方案](../../../docs/feishu-identity-plan.md)；本文涵盖第 1 期身份能力与 2026-11-12 新增的页面授权，具体业务操作权限的细分仍待后续。

测试生命周期（2026-10-30）：`test_feishu_login.py` 与 `test_directory_selection.py` 共用 `application_clients`，每个应用只进入一次 lifespan；管理员和飞书登录浏览器只隔离 Cookie，统一登记关闭，不各自启动后台消费者。退出时先关闭浏览器，再退出应用生命周期，并断言实际后台线程全部结束。回归 `test_login_browsers_do_not_restart_background_workers` 禁止新增浏览器重启消费者；保留 `test_write_scope.py` 的精确锁记录断言，不过滤其他数据库调用来掩盖线程残留。

## 文件职责

| 目录                     | 内容                                                                                                                                                                                                                                                                |
| ------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `controller/`            | `session_controller.py` 会话、应急登录、登录方式<br>`feishu_controller.py` 飞书登录发起、回调、结果<br>`access_controller.py` 人员与权限管理                                                                                                                        |
| `service/`               | `session_service.py` 会话签发与每次请求的身份校验<br>`feishu_login_service.py` 飞书授权登录<br>`directory_sync_service.py` 飞书部门与成员同步，`directory_sync_worker.py` 每日定时同步<br>`access_reader.py` 生效角色计算<br>`access_service.py` 同步范围与角色维护 |
| `dao/`                   | 部门、人员、登录流程、同步记录、审计                                                                                                                                                                                                                                |
| `entity/`                | 9 张 `identity_*` 表，见[数据字典](../../../docs/mysql/current-data-dictionary.md)                                                                                                                                                                                  |
| `policy/`                | `role_policy.py` 角色定义<br>`login_policy.py` 操作者标识、回跳地址、在职状态、登录资格<br>`department_policy.py` 部门树计算                                                                                                                                        |
| `dto/`、`vo/`、`mapper/` | 请求、响应与同步记录转换                                                                                                                                                                                                                                            |

飞书接口适配器在 `backend/integrations/feishu.py`。

## 接口

| 接口                                       | 说明                                                                    |
| ------------------------------------------ | ----------------------------------------------------------------------- |
| `GET /api/session`                         | 当前身份：`{authenticated, user: {kind, name, roles, canManageAccess}}` |
| `GET /api/session/options`                 | 未登录可读：`{feishu, password}`，表示是否显示飞书登录、应急登录        |
| `POST /api/session`、`DELETE /api/session` | 本地账号登录和改密、应急管理员登录、退出。`ADMIN_PASSWORD_LOGIN_ENABLED=false` 仅关闭应急密码入口 |
| `POST /api/session/feishu/start`           | 请求 `{returnTo}`；返回飞书授权地址，并设置流程 Cookie                  |
| `GET /api/session/feishu/callback`         | 飞书回调；成功签发会话并 303 回到 `returnTo`，失败 303 回到 `/login`    |
| `GET /api/session/feishu/outcome`          | 本浏览器最近一次飞书登录的状态与失败原因（10 分钟内）                   |
| `GET /api/identity/access`                 | 部门、同步范围、部门角色、人员、最近同步记录（需要人员与权限页面授权） |
| `POST /api/identity/sync`                  | 立即同步飞书（需要人员与权限页面授权） |
| `PUT /api/identity/scopes`                 | `{departmentIds}`：同步根部门，含全部下级                               |
| `PUT /api/identity/departments/{id}/roles` | `{roles}`：部门默认角色，下级部门成员继承                               |
| `PUT /api/identity/users/{id}/roles`       | `{roles, customRoles}`：个人角色；`customRoles` 为是时只按个人角色      |

### 对外只读门面 `public.py`（2026-11-10）

`actor_names(connection, actors)`：把操作者标识转为显示名称。`user:fs:<user_id>` 取本地飞书人员副本姓名（含已停用人员，历史记录仍可显示），`system` 显示“系统”，历史标识 `user:local-demo-seed` 显示“本地演示账号”，其他或查不到的原样返回。历史原始操作者标识不变，只转换显示名称。调用方在自己的事务连接中只读调用，目前由 task 流转记录及通知登记、writeback 处理记录与方案确认人使用。

## 关键规则

- **飞书同步成员**以飞书为准，不能在本地修改其姓名、部门或设置独立密码。只有同步范围内、在职、未冻结、有角色且管理员已启用的人才能登录。新导入默认待授权；同步失败时不停用任何人员，同步成功也不覆盖手工启用开关。
- **飞书登录**：
  - state 一次性、10 分钟有效，并与发起登录的浏览器绑定（流程 Cookie 的哈希）；
  - 飞书用户令牌用完即丢，不保存；
  - 配置 `FEISHU_TENANT_KEY` 时只接受本企业账号；
  - 回跳只接受站内路径。
- **流程 Cookie 使用 SameSite=Lax**：飞书回跳是跨站顶层导航，Strict 不会随回调发送。流程 Cookie 只用于绑定浏览器，不能代替会话；会话 Cookie 仍为 Strict。
- **会话**：
  - 仍在 API 进程内存中，8 小时有效，因此保持单 API 进程部署；会话落库按方案放到后续。
  - 飞书用户的会话每次请求都按数据库校验在职状态与角色，停用、移出范围或收回全部角色后，下一次请求返回 401。
- **操作者**：飞书用户为 `user:fs:<飞书 user_id>`；应急管理员为 `user:<ADMIN_USERNAME>`，固定拥有系统管理员角色；`service:feishu` 服务密钥身份不变。
- **当前权限**：人员与权限管理按角色的 `access` 页面授权校验，授权可分配给财务主管等其他角色；柠檬云绑定、账套配置及同步任务继续使用既有管理员校验。同步入口由 `app.py` 注入 `IdentityService.require_admin`，复用实时人员状态与角色读取，不信任前端角色。其他业务操作按角色细分仍在第 2 期落实。
- **审计**：登录成功与失败、同步范围、部门角色、个人角色变更写入 `identity_audit`。

## 人员页部门分组（2026-11-25）

`GET /api/identity/access` 新增 `directoryGroups`（`key/label/departmentIds`），只筛选采购、财务、智能化相关部门。实际部门按明确名称匹配：采购/采购部/采购组、财务/财务部、智能化部/数字与智能化部；包含下级，同组嵌套根部门不重复。导航标签直接取飞书原始部门名（如采购组、财务部、数字与智能化部），同组多个独立根部门并列原名；没有匹配部门时返回空 ID 列表并标注“未匹配”，不退回全部组织。

`GET /api/identity/users` 新增可选 `directory_group=all|purchase|finance|intelligence`，`all` 为三个分组的并集；与姓名、原 `department_id` 条件取交集，在分页前过滤并去重。部门列仅保留范围内实际所属部门的飞书原名，下级成员也显示其实际部门名称，不改成分组简称。不传参数时保留原全量查询契约。筛选在计算真实角色之后执行，不修改部门、同步范围、个人角色、默认角色继承或登录资格；完整部门和成员详情照常提供。无需数据库迁移。

验证覆盖跨部门重复、下级人员、隐藏部门的角色继承、缺少目标部门、非法分组及搜索分页。

## 配置

`.env` 中配置 `FEISHU_APP_ID`、`FEISHU_APP_SECRET`（两项须同时填写），可选 `FEISHU_TENANT_KEY`、`ADMIN_PASSWORD_LOGIN_ENABLED`。飞书开放平台“重定向 URL”须登记 `APP_ORIGIN + /api/session/feishu/callback`，两者必须完全一致。

## 验证

- `backend/tests/identity/`：模拟飞书的完整登录、同步、权限测试，以及用模拟 HTTP 传输测试飞书适配器。
- 在项目根目录运行 `npm.cmd run test:api`、`npm.cmd run lint:api`、`npm.cmd run check:architecture`。
- 登录授权与本次通讯录只读联调分开验收，后者见下文。

## 选择导入与启用（2026-10-28）

迁移 `0035_identity_member_selection` 新增个人范围和短期组织预览表、人员 `enabled` 字段。现有账号保留启用状态，新账号默认待授权。上线先执行 `npm.cmd run db:upgrade` 并重启；本次开发未迁移生产库。

| 接口 | 请求与响应 |
| --- | --- |
| `POST /api/identity/directory/previews` | 无正文业务字段；读取真实飞书，返回 `{id, expiresAt, departments, selection}`。部门使用 `open_department_id`，个人使用飞书 `user_id` |
| `POST /api/identity/directory/previews/{id}/members` | `{departmentId, query, page, departmentIds, userIds}`；服务端搜索分页、计算成员选中状态、继承覆盖范围和去重人数 |
| `POST /api/identity/directory/previews/{id}/plan` | `{departmentIds, userIds}`；返回新增、更新、移出人员及不可启用人数供确认 |
| `POST /api/identity/directory/previews/{id}/sync` | 提交确认过的范围；原子替换同步范围并导入所选人员，返回 `{run, userIds}`（此处结果 userIds 为本地主键） |
| `GET /api/identity/users` | `query`、`department_id`、`page`；服务端筛选已导入人员，含下级部门，每页 50 人 |
| `PUT /api/identity/users/{id}/access` | `{roles, customRoles, enabled}`；原子保存角色与启用状态；拒绝无角色、离职或范围外人员启用，以及当前管理员停用自己 |

上述人员管理接口需要“人员与权限”页面授权，预览还绑定创建者，十分钟过期。确认与权限修改使用 identity 模块写锁（与本模块写入串行，不等待账本锁）；旧预览不能覆盖后来的角色／范围变化，相同预览与范围重试返回原确认结果。前端不提交姓名、部门关系、在职状态或统计作为可信数据。

`GET /api/identity/access` 的 `importedDepartments` 专用于默认组织树：仅返回本部门或下级部门有已导入账号的部门，包含未启用、已停用账号，与 `/users` 列表一致。原 `departments` 保留完整部门配置，隐藏空部门不删除本地或飞书数据，飞书预览仍可选择空部门进行导入。

整部门包含全部下级和后续新增人员；单人范围只跟踪所选 ID；两者取并集、跨部门去重。完整读取成功后才保存部门与成员。手动确认和每日定时共用 `directory_reader`、`directory_snapshot.persist`。旧 `/sync`、`/scopes`、`/users/{id}/roles` 暂留一个版本兼容旧客户端；当前页面改用预览流程，旧角色接口不隐式启用账号。

飞书未返回 parent_department_id 时，通过已授权的直属 children 接口（fetch_child=false）逐层获取父子关系；不猜测部门层级。缺姓名、user_id、激活状态或分页数据时拒绝生成预览，避免不完整数据改变权限。授权范围为空时，自动同步保留现有人员，须管理员核实。

人员页默认读取本地 `/access` 与 `/users`，只有点击“同步飞书”才创建组织预览；确认导入后只刷新本地数据。组织读取按层获取部门、按部门获取成员，最多 3 路并发；任何分支或分页失败都会拒绝整个预览，不保存部分人员。同一预览服务实例同时收到的刷新共享一次外部读取，完成后不缓存结果，每位操作者仍获得独立且绑定身份的预览。跨进程或与定时任务之间不合并请求；现阶段仍按单 API 进程部署。`test_directory_performance.py` 验证并发上限、完整结果、请求合并及失败恢复。

真实应用只读验证返回 32 个部门、133 名成员、24 条父子关系；未写生产账号。隔离 API 测试覆盖单人导入、整部门未来新增、移部门、去重、待授权、会话失效、失败保护、过期和篡改。MySQL 多连接并发及生产迁移仍需部署环境验收。

## 系统管理员删除成员

- `GET /api/identity/access` 和 `GET /api/identity/users` 的成员行向系统管理员返回 `deletion: {allowed, reason, requestId}`，涵盖所有本地成员状态。当前登录账号的删除按钮禁用并提供原因。其他角色的 `deletion` 为 `null`。
- `POST /api/identity/users/{id}/delete` 提交 `{requestId}`，成功返回 `{deleted: true}`。后端验证系统管理员角色和当前成员快照。身份写锁和人员行锁保护资格复核、权限清理及审计写入。成员已变化返回 409，已删除时同一操作者的同一请求返回原结果，其他请求返回 404。
- 本地逻辑删除沿用 `identity_users.inactive_reason` 的专用值“已从本地人员列表删除”，无需迁移。关闭登录、清空个人角色及负责业务，增加分工版本，并在同一事务追加 `user_delete` 审计。提交后注销该成员现有会话。保留人员主键、历史操作者姓名及既有业务记录。成员管理、分工候选和已导入人数均排除已删除成员。
- 飞书通讯录和同步范围保留。定时同步及兼容的立即同步跳过已删除成员。通过组织预览确认导入时，`plan.restoredNames` 列出将重新导入的成员。重新导入复用原主键、按新增成员计数，须重新授权启用。验证见 `backend/tests/identity/test_user_deletion.py` 和专用 MySQL 并发用例 `test_user_deletion_mysql.py`。

## 页面授权与成员预览（2026-11-12）

已接通角色页面权限。支持系统管理员、财务主管、财务专员、采购主管（`purchase_manager`）、采购专员和只读六种角色，系统管理员固定拥有全部页面；其他角色可独立配置全部页面，包括人员与权限，授权后即可管理成员、部门角色与角色页面权限，多角色取并集。部门角色向下继承、个人追加或覆盖均沿用原规则。未配置时按下方默认页面生效，空配置表示无页面；其他业务页面的授权不代替其操作校验，“只读”标签也不代表完整操作只读控制。采购主管复用同一套配置、个人授权与部门继承机制，不预设额外操作权限；新增角色无需数据库迁移。

### 角色默认页面（2026-12-23）

仅对从未保存过页面配置的角色生效，已保存的配置优先，升级不改写。实际可见页面再与业务端授权取交集。

| 角色 | 默认页面 | 说明 |
| --- | --- | --- |
| 财务主管、财务专员 | 除人员与权限外的全部页面 | 按业务访问范围显示财务核对：外贸端显示外贸财务核对和结汇，电商端显示电商财务核对，双端授权随当前端切换。数据同步须双端授权。任一端授权即可导入本端海关回执、使用共享发票池 |
| 采购主管 | 总体工作台、应收开票看板、开票跟进、供应商档案、NS 回写 | 不含海关比对、财务核对、进项发票、发票比对和结汇。电商回写的账单分配由采购角色办理。可在开票跟进列表批量上传或在任务详情上传发票原件 |
| 采购专员、只读 | 除人员与权限、电商财务核对外的全部页面 | 沿用原范围，需收窄时在角色页面权限中保存。采购专员可在开票跟进列表批量上传或在任务详情上传发票原件，只读不可 |

两端财务主管与采购主管的接力流程（导入回执、双审、通知、收票比对、回签、NS 回写及越权拒绝）见 `backend/tests/test_role_journeys.py`。

| 接口 | 中文说明 |
| --- | --- |
| `GET /api/identity/role-pages` | 返回页面目录（code、label、group、description、assignable）及角色配置（pages、revision、editable）；前端直接展示可分配性 |
| `PUT /api/identity/role-pages/{role}` | `{pages, revision}`，保存后返回真实配置；旧版本返回 409，非管理员及非法页面拒绝保存 |
| `GET /api/identity/users/{id}/access` | 最新成员设置和后端权限预览，避免使用旧列表行覆盖最新设置 |
| `POST /api/identity/users/{id}/access-preview` | `{roles, customRoles}`，只读计算 inheritedRoles、roles、pages、canEnable、reason、version |
| `PUT /api/identity/users/{id}/access` | 新页面额外提交 version；成员、部门继承或页面授权变化时返回 409。无 version 仅保留一个版本兼容旧客户端 |
| `GET /api/session` | user 新增 pages，供菜单过滤及路由守卫使用；空数组可登录但无业务页面 |

`policy/page_policy.py` 是目录与页面并集规则；`policy/api_page_policy.py` 对应服务端路由模板，复用查询单独登记，未知接口默认拒绝普通页面授权。`core/dependencies.py` 仅调用注入的身份服务校验，不持有页面规则；`app.py` 只装配服务。服务密钥维持原接口范围，已有管理员校验仍有效。

`service/role_page_service.py` 在 identity 模块锁下重新校验权限和版本、持久化并追加审计；`service/user_access_preview.py` 与成员保存复用相同计算。角色修改、成员修改下一次请求即生效；前端在路由变化、窗口重新聚焦和收到 403 时重新读取会话，不自动重放操作。

部署须先执行 `npm.cmd run db:upgrade`，再一起更新前后端并重启。迁移 `0041_identity_role_pages` 只新增 identity 表，不修改原有人员或角色；已有页面配置时拒绝降级丢弃授权。测试使用隔离数据，不替代真实飞书登录、NS 写入或生产部署验收。并发专项见 `backend/tests/identity/test_role_pages_mysql.py`；未提供专用 MySQL 测试连接时跳过。

合并进项发票批量重新匹配后，`POST /api/matching/proposals/generate` 按“进项发票／发票比对”任一页面授权放行；无页面授权仍返回 403，不能借此访问整单确认等仅限比对页的接口。

来源本地关联修复 `POST /api/source/relations/rebuild` 归入数据同步页面授权；采购报关联查页面和权限项已退役；历史角色配置中的 `pl` 不再授予页面访问权限。

`public.assignment_members(connection, directory_group=None, query="")` 支持按既有部门分组和姓名读取业务分工目录；默认仍返回全部已导入成员。task 传 purchase 并筛选在职状态，用于采购负责人候选及提交校验。部门范围复用 `directory_display_policy.covered_departments`，不按平台登录角色推断采购身份。

## 岗位类型与负责业务

人员列表分两列：岗位类型、负责业务。岗位类型由飞书部门副本及其有效下级范围自动识别，采购／采购部／采购组识别为采购，财务／财务部／财务组识别为财务。岗位只读，不是登录角色，不存第二份本地岗位。如果同时匹配两种岗位，返回“待核实”，禁止保存并排除负责人候选；须先在飞书核实所属部门，再同步。

`0069_identity_business_assignments` 已提供手动升级，不修改该迁移。新增 `0070_identity_business_lines` 将负责业务统一至 `identity_users.business_lines`（trade 外贸、ecommerce 电商，可多选），继续使用独立 business_revision。仅一类旧业务有值时迁入新列；两类都有值不自动选边，新列为空待重新维护。原两列和资料保留供核实，正式读写不再使用；飞书同步不会覆盖 business_lines。

`GET /api/identity/users/{id}/business` 返回 userId/name/revision、dutyType/dutyLabel、businessLines、allowed/reason。`PUT` 请求 businessLines 数组及 revision，不接受岗位类型。沿用人员管理授权，事务内重新核对部门、在职和版本，变更带审计；不会改角色、登录启用、姓名或部门。/access 和 /users 的人员行提供 dutyType/dutyLabel/businessLines。

为尚未更新的上一版客户端保留 purchase/finance 请求与响应一个版本：请求最多一种岗位有值且必须匹配飞书部门；新旧字段不能混用。前后端部署统一后移除该兼容协议，旧数据库列继续保留。跨模块通过 public.assignment_members(directory_group=..., business_line=...) 读取唯一岗位及对应业务的在职成员。采购候选已接入供应商维护，财务资料供后续使用，本次不改财务核对或审批流程。

手动升级见 [0070 SQL](../../migrations/manual/0070_identity_business_lines.sql)，前置为 0069；自动迁移与手动 SQL 二选一。测试见 identity/test_user_business.py、identity/test_business_lines_migration.py。真实 MySQL 未配置专用测试连接时不宣称已验证。

## 业务分工与角色状态统一保存

成员编辑顺序为“平台访问 → 负责业务分工 → 角色来源 → 个人角色 → 生效权限预览”。业务分工不再单独保存或重新读取，统一使用底部“保存角色与状态”。GET /api/identity/users/{id}/access 追加 business（与原业务详情同结构）；PUT 同路径追加 business: {businessLines, revision}，与原 roles/customRoles/enabled/version 一次提交。

AccessService 在 identity 事务及人员锁内校验角色预览版本、业务分工版本、登录启用条件、自身账号保护和当前飞书岗位，复用 user_business_service.apply_business，业务、角色、状态与两类审计全部原子提交。业务未改动时不增加业务版本；未匹配岗位或不在职的成员也可保留原业务并维护访问权限，不能借此更改负责业务。旧客户端省略 business 时保留原业务。独立 /business 接口暂留一个版本供上一版客户端，前后端统一部署后可移除兼容入口。本次没有新增数据库迁移。

验证见 test_unified_user_access.py（原子保存、两个版本冲突、业务写入后的故障回滚及无岗位访问维护）和 test_unified_user_access_mysql.py（专用随机 MySQL 库并发；无连接则跳过）。


### 两端的应收与回写

外贸和电商共用应收看板、NS 回写的页面授权，网页按当前业务端核对查询范围和任务归属。电商端账单仅通过电商任务追溯原 PO 查询，不开放按任意 NS 内部 ID 直接查询账单。
