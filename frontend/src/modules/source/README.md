# 来源主档表单

负责电商供应商人工建档与改名，通过 app 注入采购供应商页面；不提供第二套供应商列表或 NS 同步实现。

- `components/SupplierMasterEditor.tsx`：复用统一组件库，收集名称并展示保存结果。
- `hooks/useSupplierMaster.ts`：管理真实请求、防重复提交及错误。
- `api/supplier-api.ts`：调用 `POST /api/source/suppliers/ecommerce/save`，字段与后端 DTO 一致。

供应商可与外贸同名，业务归属不可从表单修改；NS 身份不适用于手工电商主档。负责人、开票群与通知配置仍归 task，边界及验证见其 README 与供应商前后端专项测试。
