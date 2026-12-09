import { useState } from "react";
import { Alert, Badge, Button, Dialog, Field, FileDropzone, type Tone } from "../../../shared/components/ui";
import { demoCompanies } from "./customs-demo-data";

const jobStates: readonly { label: string; tone: Tone; detail: string }[] = [
  { label: "等待处理", tone: "neutral", detail: "文件已接收，尚未导入。" },
  { label: "解析与比对中", tone: "info", detail: "后台读取回传数据并比对；可关闭窗口。" },
  { label: "已完成", tone: "success", detail: "后台确认入库后，列表才显示实际比对结果。" },
  { label: "失败", tone: "danger", detail: "展示具体原因，本文件未替换原有数据。" },
];

export function CustomsDemoImport({ onClose }: { onClose: () => void }) {
  const [fileName, setFileName] = useState("");
  return (
    <Dialog title="导入海关回传 · 界面示例" onClose={onClose}>
      <div className="customs-demo__dialog-body">
        <Alert tone="info">选取文件仅预览文件名，不读取文件内容，也不会上传。</Alert>
        <div className="ui-filter-bar">
          <Field label="申报抬头">
            <select defaultValue={demoCompanies[0]}>
              {demoCompanies.map((company) => (
                <option key={company}>{company}</option>
              ))}
            </select>
          </Field>
        </div>
        <FileDropzone
          label="选择或拖入海关回传文件"
          hint="支持 XLSX、XLS、CSV · 本示例不上传文件"
          accept=".xlsx,.xls,.csv"
          onFiles={(files) => setFileName(files[0]?.name ?? "")}
        />
        {fileName && (
          <p role="status" className="customs-demo__filename">
            已选择：{fileName}（未上传）
          </p>
        )}
        <div className="customs-demo__detail-heading">
          <strong>正式接入后的状态示意</strong>
        </div>
        <ul className="customs-demo__jobs">
          {jobStates.map((job) => (
            <li key={job.label}>
              <Badge tone={job.tone}>{job.label}</Badge>
              <span>{job.detail}</span>
            </li>
          ))}
        </ul>
        <div className="customs-demo__actions">
          <Button variant="primary" disabled>
            上传并后台导入（未接入）
          </Button>
          <Button onClick={onClose}>关闭示例</Button>
        </div>
      </div>
    </Dialog>
  );
}
