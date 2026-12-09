import { useRef, useState } from "react";
import {
  Alert,
  Button,
  Dialog,
  FileDropzone,
  SearchSelect,
  type SearchSelectOption,
} from "../../../shared/components/ui";
import { useCustomsTitles } from "../useCustomsTitles";
import { importCustomsReceipt } from "../customs-api";
import type { CustomsImportJob } from "../customs-types";
import { CustomsImportJobs } from "./CustomsImportJobs";
import { useCustomsLastImport } from "../useCustomsLastImport";
import { CustomsLastImport } from "./CustomsLastImport";

type FileOutcome = { name: string; kind: "queued" } | { name: string; kind: "failed"; message: string };

const ACCEPT = ".xlsx,.xls,.csv";
/**
 * 导入海关回执：逐个文件上传原文件，展示后端返回的列识别与逐张报关单结果。
 * 上传仅登记后台作业；完成后的持久结果由页面轮询展示，关闭弹窗不取消后台导入。
 */
export function CustomsImportDialog({
  onClose,
  declarationNo,
  jobs,
  progressError,
  onQueued,
}: {
  onClose: () => void;
  declarationNo?: string;
  jobs: CustomsImportJob[];
  progressError: string;
  onQueued: (job: CustomsImportJob) => void;
}) {
  const [files, setFiles] = useState<File[]>([]);
  const [outcomes, setOutcomes] = useState<FileOutcome[]>([]);
  const [busy, setBusy] = useState(false);
  const [title, setTitle] = useState<SearchSelectOption | null>(null);
  const titles = useCustomsTitles();
  const sending = useRef(false);
  const completedImports = jobs
    .filter((job) => job.status === "completed")
    .map((job) => job.id)
    .sort()
    .join(",");
  const lastImport = useCustomsLastImport(completedImports);

  async function upload() {
    if (sending.current || !files.length || !title) return;
    sending.current = true;
    setBusy(true);
    setOutcomes([]);
    try {
      for (const file of files) {
        try {
          const job = await importCustomsReceipt(file, title.value);
          onQueued(job);
          setOutcomes((current) => [...current, { name: file.name, kind: "queued" }]);
        } catch (error) {
          const message = error instanceof Error ? error.message : "导入失败，请核对文件后重试";
          setOutcomes((current) => [...current, { name: file.name, kind: "failed", message }]);
        }
      }
      setFiles([]);
    } finally {
      sending.current = false;
      setBusy(false);
    }
  }

  return (
    <Dialog title="导入海关回执" busy={busy} className="cm-import" onClose={onClose}>
      <div className="cm-import__body">
        {declarationNo && <Alert>请上传包含报关单号 {declarationNo} 的海关回执。</Alert>}
        <p className="cm-muted">
          上传单一窗口导出的报关单明细，后台按出口报关单号识别来源。出口合同号读取文件中的同名列，兼容旧版列名。
          NS
          明细沿用现有比对，物流来源先记录归属。尾部空白行、空白列及格式自动忽略；同号重新导入时，内容变化会新增回执版本并保留历史。
        </p>
        <SearchSelect
          label="本批次抬头（必选）"
          value={title}
          onChange={setTitle}
          disabled={busy}
          placeholder="搜索柠檬云账套名称，如上海毅鑫"
          {...titles}
        />
        <p className="cm-muted">
          本次所选文件中的全部回执均归属此抬头；同号回执已属其他抬头时整份文件不导入。
        </p>
        <FileDropzone
          label="点击选择或拖入海关回执"
          hint="支持 .xlsx / .xls / .csv，可多选；上传后后台处理，完成后显示导入结果"
          accept={ACCEPT}
          multiple
          disabled={busy}
          onFiles={(picked) => setFiles(picked)}
        />
        <CustomsLastImport state={lastImport.state} disabled={busy} onRetry={lastImport.reload} />
        {files.length > 0 && (
          <p className="cm-import__picked">
            已选择 {files.length} 个文件：{files.map((file) => file.name).join("、")}
          </p>
        )}
        <div role="status" aria-live="polite">
          {busy && (
            <p className="cm-muted">
              正在上传，已提交 {outcomes.length} / {files.length} 个文件…
            </p>
          )}
        </div>
        {outcomes.map((outcome, index) =>
          outcome.kind === "failed" ? (
            <Alert key={`${index}-${outcome.name}`} tone="danger" title={`${outcome.name} · 上传未确认成功`}>
              {outcome.message}。未确认导入成功，请核对下方后台记录；列表仍可能是原有数据。
            </Alert>
          ) : null,
        )}
        <CustomsImportJobs jobs={jobs} error={progressError} showCompleted />
      </div>
      <footer className="cm-import__footer">
        <Button disabled={busy} onClick={onClose}>
          {outcomes.length ? "关闭" : "取消"}
        </Button>
        <Button variant="primary" disabled={busy || !files.length || !title} onClick={() => void upload()}>
          {busy ? "上传中…" : "上传并后台导入"}
        </Button>
      </footer>
    </Dialog>
  );
}
