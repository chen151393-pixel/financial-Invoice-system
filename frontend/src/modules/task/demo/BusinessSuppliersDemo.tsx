import { useState } from "react";
import {
  Alert,
  Badge,
  Button,
  Card,
  CardHeader,
  DataTable,
  type Column,
} from "../../../shared/components/ui";
import { SupplierConfigurationDemo } from "./SupplierConfigurationDemo";
import {
  applySupplierDemo,
  groupName,
  purchaserName,
  supplierExamples,
  type SupplierDemoDraft,
  type SupplierDemoLine,
  type SupplierExample,
} from "./business-suppliers-demo-data";
import "./business-suppliers-demo.css";

export function BusinessSuppliersDemo({ businessLine }: { businessLine: SupplierDemoLine }) {
  const [rows, setRows] = useState<readonly SupplierExample[]>(supplierExamples[businessLine]);
  const [detail, setDetail] = useState<SupplierExample | null>(null);
  const [notice, setNotice] = useState("");
  const label = businessLine === "ecommerce" ? "电商" : "外贸";

  function apply(draft: SupplierDemoDraft) {
    if (!detail) return;
    setRows((current) => applySupplierDemo(current, detail, draft));
    setNotice(`${detail.supplier}的本页演练配置已更新，尚未保存至系统，也未发送通知。`);
    setDetail(null);
  }

  const columns: readonly Column<SupplierExample>[] = [
    { key: "supplier", header: "供应商", width: "21%", render: (row) => <strong>{row.supplier}</strong> },
    { key: "company", header: "业务抬头", render: (row) => row.company },
    { key: "owner", header: `${label}采购负责人`, render: (row) => purchaserName(row.ownerId) },
    {
      key: "group",
      header: `${label}开票群`,
      render: (row) => (
        <div className="supplier-business-demo__group">
          <span>{groupName(row)}</span>
          <Badge tone={row.groupId ? "success" : "warning"}>
            {row.groupId ? "已配置（示例）" : "未配置"}
          </Badge>
        </div>
      ),
    },
    {
      key: "notify",
      header: "是否通知开票",
      render: (row) => (
        <Badge tone={row.notifyEnabled ? "info" : "neutral"}>
          {row.notifyEnabled ? "通知开票" : "不通知"}
        </Badge>
      ),
    },
    {
      key: "action",
      header: "操作",
      render: (row) => (
        <Button size="sm" variant="ghost" onClick={() => setDetail(row)}>
          配置示例
        </Button>
      ),
    },
  ];

  return (
    <div className="supplier-business-demo">
      <Alert tone="info" title={`${label}供应商体系`}>
        负责人按业务线、供应商和抬头分别维护；企微群与是否通知开票按业务线、供应商共享。
      </Alert>
      {notice && (
        <div role="status">
          <Alert tone="info">{notice}</Alert>
        </div>
      )}
      <Card>
        <CardHeader
          title="供应商分工与开票群"
          description="点击配置示例，选择采购负责人、企微群，以及是否通知供应商开票。只改变当前页面的演示数据。"
        />
        <DataTable
          label={`${label}供应商分工样例`}
          columns={columns}
          rows={rows}
          rowKey={(row) => row.id}
          minWidth={1120}
        />
      </Card>
      <Alert tone="warning">
        缺少电商开票群时不使用外贸群；保存通知偏好不等于立即发送，也不影响海关比对。
      </Alert>
      {detail && (
        <SupplierConfigurationDemo
          record={detail}
          companyNames={rows
            .filter((row) => row.businessLine === detail.businessLine && row.supplierId === detail.supplierId)
            .map((row) => row.company)}
          onApply={apply}
          onClose={() => setDetail(null)}
        />
      )}
    </div>
  );
}
