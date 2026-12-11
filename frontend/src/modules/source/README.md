# 来源主档表单

负责外贸与电商供应商人工建档，及电商主档改名；由 app 将保存 API 注入 task 的新增弹窗，原主档编辑弹窗保留改名入口。不提供第二套供应商列表或 NS 同步实现。

- `components/SupplierMasterEditor.tsx`：复用统一组件库，收集名称并展示保存结果。
- `hooks/useSupplierMaster.ts`：管理真实请求、防重复提交及错误。
- `api/supplier-api.ts`：按业务线调用 `POST /api/source/suppliers/trade/save` 或 `/ecommerce/save`，字段与后端 DTO 一致。

不同业务线供应商可同名，同业务线重名（含 NS 来源）由后端拒绝；业务归属由当前页面传递。手工主档不填写 NS 身份、不写入 NS，也不按名称合并已有 NS 主档。负责人、开票群与通知配置仍归 task，边界及验证见其 README 与供应商前后端专项测试。
