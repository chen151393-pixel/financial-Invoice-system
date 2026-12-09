# 外贸与电商报关工作区示例

工作区默认电商，通过 `businessLine=trade/ecommerce` 切换业务线。所有示例沿用正式登录，每个独立地址按所属页面权限校验；全部数据均为虚构样例，不修改正式业务导航。

| 示例               | 地址                              | 页面权限            |
| ------------------ | --------------------------------- | ------------------- |
| 报关比对           | `/review/customs/workspace-demo`  | `customs-match`     |
| 开票跟进           | `/tasks/business-demo`            | `invoice-followup`  |
| 应收看板           | `/invoice-recovery/business-demo` | `invoice-recovery`  |
| 供应商分工与开票群 | `/suppliers/business-demo`        | `supplier-profiles` |
| NS 回写            | `/writeback/business-demo`        | `writeback`         |

左侧报关与采购菜单、页签均转到上述示例地址并保留业务线，其他系统入口仍进入正式页面。旧 `/review/customs/workspace-demo?panel=suppliers` 等链接保留一个版本，通过重定向进入对应权限守卫；调用方切换到独立地址后移除 `legacyProcurementDemoPanel`。

## 文件与职责

- `CustomsWorkspaceDemoPage.tsx`：概况、条件、状态筛选、分页及页面状态预览。
- `CustomsDemoTable.tsx`、`CustomsDemoDetail.tsx`：主表、展开后的两侧明细、只读审核示例。
- `CustomsDemoImport.tsx`：选取文件名与导入状态说明，不读取内容、不上传。
- `customs-demo-data.ts`、`customs-demo-types.ts`：独立样例适配器与类型；比对结论和金额为固定值，不运行业务算法。
- `app/CustomsDemoWorkspacePage.tsx`、`procurement-demo-navigation.ts`：五个示例的工作区装配、菜单及页签跳转；`ProcurementDemoState.tsx` 提供新页面的加载、空和失败预览。
- task 模块的 `demo/BusinessSuppliersDemo.tsx`、`BusinessFollowupDemo.tsx`、`BusinessRecoveryDemo.tsx`：供应商配置、开票跟进及应收看板；writeback 模块 `demo/BusinessWritebackDemo.tsx` 提供只读回写示例。模块通过 app 装配，不互相引用。

## 范围与边界

电商仅对照拉取的报关数据与真实海关回传，不包含母子采购、采购金额核对、财务核对或采购准入。状态覆盖一致、差异、待来源、待海关回传和预置海关审核。供应商示例展示同一主体在两条业务线下不同的负责人及开票群，不把供应商配置作为海关比对前提。

没有业务 API 调用，不保存审核、不改任务、不发通知、不写 NS。文件选取只展示名字；上传、拉取及审核提交均不可执行。筛选及分页只作用于本目录的虚构样例，正式查询和业务判断仍需由后端提供。正式页面不得导入样例适配器。

供应商分工页可演练选择采购负责人、企微群和是否通知开票。负责人仅更新当前抬头；同业务线同供应商的群和通知设置共享。应用仅改变本页样例，取消不应用，切换业务线、页面或刷新后重置，不加载正式供应商数据。其他页面使用预置配置，不把本页草稿误认为已保存的设置。

电商开票跟进展示人工设定归属的报关线索，不表示已经产生有效开票任务；应收金额、开票月份和回收期限保持待明确；NS 回写目标类型、字段与触发时机保持待确定。外贸金额、图表和节点也只是固定样例，不等于真实统计。详情里的发送、导出、下载和写入均不执行真实操作。

电商示例导航隐藏财务核对、发票比对及采购报关联查；仅改变本示例外壳，不修改正式导航、页面授权或后端权限。

正式双业务线能力验收后，可整体移除本目录、本工作区对应的 task/writeback 示例、app 装配与导航辅助文件、示例路径及路由登记。保留正式业务页面和与本工作区无关的既有 `tasks/workflow-demo`。

## 验证

`frontend/tests/customs-workspace-demo.test.mjs` 覆盖范围隔离、样例分页、两侧缺失、条件交集、电商无采购字段、状态互斥和供应商分工隔离。构建、lint、typecheck、test:web 和浏览器验证结果以本次交付说明为准。
