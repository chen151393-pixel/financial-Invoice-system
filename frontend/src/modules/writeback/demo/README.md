# 外贸与电商 NS 回写布局示例

入口：`/writeback/business-demo?businessLine=ecommerce`，外贸使用 `businessLine=trade`，沿用登录和 `writeback` 页面权限。由 `app/CustomsDemoWorkspacePage.tsx` 装配，与采购其他示例导航一致。

`BusinessWritebackDemo.tsx` 提供只读的状态筛选、关键词查询、详情说明及不可执行的写入按钮；所有状态、单号和金额均为虚构值。电商目标记录类型、字段和关联方式尚未确定，明确显示待定，不要求补造母子采购，不调用现有外贸账单回写协议。

没有业务 API、NS 查询或写入，不持久保存方案。外贸结果不明样例只用于展示需要核实、禁止直接重发的边界；不会创建真实目标锁或审计。正式接入继续由后端提供资格判断、不可变方案、预览、真实目标锁、幂等和审计，不能以本示例替换。

完成正式双业务线接入后，可整体移除此目录及相关独立路由；不移除正式 `WritebackListPage`、`WritebackRequestPage` 或其安全保护。验证覆盖见 `frontend/tests/customs-workspace-demo.test.mjs`，实际构建与浏览器验证以交付说明为准。
