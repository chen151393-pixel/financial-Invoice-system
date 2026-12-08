# 前端规则

状态：**已确认（2026-10-09）**。适用于 `frontend/` 下的全部代码。总体设计见[架构设计](README.md)；视觉基准仍以根目录 [design.md](../../design.md) 为准。

技术栈固定：React 19 + TypeScript + Vite + `react-router`。样式使用普通 CSS 和设计变量，不使用 Tailwind，不引入全局状态库。

## 1. 三条基本原则

1. **前端不写业务规则**。金额、数量、收票进度、能否操作都由后端计算；新增规则写在后端对应模块。
2. **不写大文件**。一个文件只负责一个页面、一个组件或一个资源的接口，按模块划分、便于审查；行数参考第 7 节，不作硬性限制。
3. **模块之间不互相引用**。模块只依赖 `shared/` 和 `app/paths.ts`；需要其他模块的数据时，由后端在本模块接口中返回。

## 2. 目录

```text
frontend/
├── package.json、vite.config.ts、tsconfig.json、eslint.config.mjs、index.html
├── public/
└── src/
    ├── main.tsx            挂载应用、引入全局样式，不写其他代码
    ├── app/
    │   ├── router.tsx      当前统一路由装配与守卫
    │   ├── navigation.tsx  正式菜单
    │   └── paths.ts        全部页面路径常量；跨模块跳转只用这里
    ├── modules/<module>/   业务模块（见第 4 节）
    └── shared/             公共能力（见第 3 节）
```

依赖方向：`app` → `modules` → `shared`。`shared` 不导入 `modules` 和 `app`。

## 3. 公共能力：优先复用

新增公共代码前先确认现有实现。业务公共能力在至少两个模块使用时才提取；标准界面组件统一由 `shared/components/ui` 承载，按实际需求补齐，不在业务页面复制实现，也不预建整套空组件。

| 已有代码 | 用途 |
| --- | --- |
| `shared/api/http.ts` | 唯一的请求函数 `http()` 和 `HttpError`；不另建请求客户端 |
| `shared/components/AppFrame.tsx` | 正式业务页面外壳；登录页独立 |
| `shared/components/Sidebar.tsx` | 侧栏，菜单由 `app/navigation.tsx` 提供 |
| `shared/components/ui/index.ts` | 界面组件统一入口，包含卡片、指标、表格、查询栏、徽标、对话框、状态与图表，并重导出已有 Button/Pagination |
| `shared/styles/tokens.css` | 颜色、字体、间距、圆角变量 |
| `shared/styles/base.css` | 唯一的基础样式重置 |

已有组件与实际名称以 [UI 组件文档](../ui-components.md)和 `ui/index.ts` 为准，不再按旧“计划提取”清单重建 DataTable、Dialog、Badge 或状态组件。模块特有 Hook 留在模块内，确有重复再提取。

## 4. 模块内部结构

模块名与后端一致：`identity`、`source`、`sync`、`review`、`task`、`invoice`、`matching`。结构与后端对应，一个文件对应一个业务对象：

```text
modules/task/
├── README.md                 页面、调用的接口、主要组件
├── routes.tsx                本模块路由，导出给 app/router.tsx
├── api/                      一个后端资源一个文件，与后端 controller 对应
│   ├── task-api.ts
│   ├── document-api.ts
│   └── supplier-group-api.ts
├── types/                    与后端 vo 对应
│   ├── task.ts
│   └── supplier-group.ts
├── pages/                    一个路由一个页面
│   ├── TaskBoardPage.tsx
│   ├── TaskDetailPage.tsx
│   └── SupplierGroupsPage.tsx
├── components/               只在本模块使用的组件，组件和样式同名放在一起
│   ├── TaskNotification.tsx
│   └── task-notification.css
└── hooks/                    只在本模块使用的 Hook
    └── useTaskList.ts
```

- 只建用得到的目录。
- 当前模块仍有 `api.ts`、`*-api.ts`、`*-types.ts` 和 useXxx.ts 等组织形式；先复用实际入口，按本次功能需要渐进整理，不从已删除的 reconciliation 恢复旧目录，也不建立同职责文件。

### 4.1 各类文件职责

| 文件 | 可以做 | 不可以做 |
| --- | --- | --- |
| `pages/*Page.tsx` | 读取路由和 URL 参数、调用 Hook、组合组件、处理加载/空/错误状态 | 直接调用 `http()` 或 `fetch`、计算业务数据 |
| `components/*` | 根据 props 展示、收集输入、触发回调 | 调用接口、判断业务是否允许 |
| `hooks/*` | 调用 `api/`、管理请求状态、取消过期请求 | 计算金额、判断业务是否允许 |
| `api/*` | 调用 `shared/api/http.ts`，声明请求和返回类型 | 转换或计算业务数据 |
| `types/*` | 与后端 VO 一致的类型；状态值到中文的映射表 | 业务规则 |

## 5. 路由与导航

- 使用 `react-router`，当前在 `app/router.tsx` 统一登记和装配路由；需要拆分时按实际模块提取，不预建空 routes.tsx。业务页面不能通过手工判断 location.pathname 替代路由。
- 路径常量集中在 `app/paths.ts`，跨模块跳转只用这些常量。
- 每个新增功能对应的独立页面必须登记语义明确的路由，支持直接访问和刷新；不能仅用组件状态在其他页面地址下切换。登录页独立使用纯 `/login`，不附加 next 等查询参数；未登录或会话失效时由守卫跳转，原地址保存在路由状态中，登录成功后返回站内原地址；直接打开登录页则进入默认首页。
- 页面路径：

  | 模块 | 路径 |
  | --- | --- |
  | identity | `/login`、`/settings/access`、`/settings/access/roles` |
  | source | `/pl-reconciliation`（采购报关联查） |
  | review | `/review`、`/review/customs` |
  | task | `/tasks`、`/tasks/:id`、`/tasks/supplier/:id`、`/invoice-recovery`、`/suppliers` |
  | invoice | `/invoices`（导入在现有界面操作） |
  | matching | `/matching`、`/matching/:invoiceId` |
  | sync | `/sync`、`/sync/ns`、`/sync/lemon` 及批次详情 |
  | settlement | `/settlement/*` |
  | writeback | `/writeback`、`/writeback/:id` |

- 首页由身份可访问页面决定，优先总体工作台 `/workbench`，无权访问时进入后端身份允许的页面；不固定回到 `/review`。
- 仍存在的旧路径见 `app/paths.ts` 的 legacyPaths 与实际路由。`/pl-reconciliation`、`/sync/ns`、`/sync/lemon` 是当前正式路径，不按旧方案重命名或删除。旧路径退役须核实调用方。
- 正式菜单不混入模拟功能。现有 `/tasks/workflow-demo` 是独立、受登录及页面权限约束且未加入正式导航的隔离原型，边界与退出条件见[原型说明](../../frontend/src/modules/task/demo/README.md)；不得把其数据适配器接入正式业务。

## 6. 数据请求与前后端边界

- 所有请求经过 `shared/api/http.ts`；接口函数只写在模块的 `api/` 中，函数名以动词开头：`listTasks`、`getTask`、`saveSupplierGroup`。
- 类型字段与后端 VO 一致（camelCase）；金额、数量是 `string`，不转成 `number`。
- 筛选、分页、排序放在 URL 查询参数中，刷新后保持。
- 快速切换条件时，取消或忽略旧请求的结果。
- 按钮是否可用、为什么不可用，只根据后端返回的 `{ allowed, reason }` 显示。
- 表单校验以后端返回的错误为准；前端即时提示不能代替后端校验。
- 状态值翻译为中文的映射表只在模块 `types/` 中写一份，不在多个组件中重复。

## 7. 文件大小

2026-10-22 调整：行数只作参考，不作硬性限制。拆分以"按模块、按组件职责划分，便于审查"为准。

| 文件 | 参考行数 |
| --- | --- |
| `pages/*.tsx` | 250 行 |
| `components/*.tsx` | 200 行 |
| `api/*.ts`、`hooks/*.ts` | 150 行 |
| 单个 `.css` 文件 | 250 行 |

组件承担多个职责、难以审查时拆分组件或 Hook。一个文件只导出一个主要组件。

## 8. 样式

- 颜色、字号、间距、圆角只用 `tokens.css` 中的变量。
- 模块样式类名以模块名开头（`.task-list`、`.matching-candidate`），不修改全局 `button`、`table`、`input`。
- 每个数据页面都处理加载中、空数据、失败、正常四种状态；状态不能只靠颜色区分。
- 界面文字全部为中文。

## 9. 检查

提交前在 `frontend/` 下运行（或在根目录用 `npm run lint` 等同名命令）：

```bash
npm run lint
npm run typecheck
npm run build
npm test
npm run check:architecture
```

`check:architecture`（由现有 `frontend/scripts/check-architecture.mjs` 改造）检查：模块之间不互相导入、`shared` 不导入 `modules`、页面和组件不直接调用 `http()`。

页面布局或交互变化时，在桌面和较窄窗口下检查受影响页面的四种状态和键盘操作。
