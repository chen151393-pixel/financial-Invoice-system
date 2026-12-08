# 项目目录与架构地图

当前使用统一业务 MySQL 和单条迁移链，旧模块切换已完成；模块边界与协作约束见[当前架构](architecture/README.md)。本页只维护文件位置，阶段迁移记录见[历史](history/architecture-v2-transition.md)。

| 目录 | 实际用途 |
| --- | --- |
| frontend/src/app | router.tsx 路由与守卫、paths.ts 路径、navigation.tsx 正式菜单 |
| frontend/src/modules | identity、source、sync、review、task、invoice、matching、settlement、writeback |
| frontend/src/shared/components/ui | 标准界面组件统一入口；布局和设计变量仍在 shared |
| backend/app.py | 依赖、路由、事件订阅及后台生命周期装配 |
| backend/core | 配置、连接、锁、事件、身份依赖、中间件及静态托管 |
| backend/modules | 与前端同名的业务模块；public.py 为跨模块读取和事件契约入口 |
| backend/integrations | NS、柠檬云、企微、合同共享盘等外部适配 |
| backend/migrations | 唯一 Alembic 链，从 0001_baseline 开始，版本表 schema_version |
| backend/tests、frontend/tests、netsuite/tests | 规则、API、组件与 NS 脚本验证 |
| netsuite | 需单独部署到 NS 的脚本及测试 |
| scripts、根 package.json | 启动与检查命令入口 |
| docs、docs/history | 当前说明；已被替代的方案、排期和阶段验收 |

正式前端为 React + TypeScript + Vite，构建到 frontend/dist，由 FastAPI 提供页面和 API。开发使用 npm.cmd run dev；构建运行使用 npm.cmd run build、npm.cmd start。安装和端口配置见[根 README](../README.md)。

运行连接为 BUSINESS_DATABASE_URL / BUSINESS_MYSQL_*，测试可显式注入 SQLite。数据库与现有 v2 数据保护以[后端配置](python-backend.md)为准；当前表和迁移版本查[生成图](mysql/schema-map.md)，不按早期六表或双库方案初始化。

页面、API 及事件见[系统链路](system-chain.md)，模块入口见[文档索引](README.md)。NS/柠檬云后台计划、飞书身份权限、企微通知和专用回写均已有本地实现；各项启用、目标环境部署及真实联调按所属模块单独核实，不能从目录存在推断已上线。

临时产物、恢复包和其他工作树不是当前实现的默认来源。忽略与清理边界见[清单](ignored-files.md)。
