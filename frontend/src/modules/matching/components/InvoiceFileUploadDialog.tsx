import { readImportFile } from "../../../shared/api/import-file";
import { BatchUpload, type BatchUploadFile } from "../../../shared/components/ui";
import { INVOICE_FILE_STATUS, type InvoiceFileItem, type InvoiceFileUpload } from "../types/invoice-file";

/** 发票文件批量上传窗口：只读取文件并提交，归属、格式与覆盖规则以后端结果为准。 */
export function InvoiceFileUploadDialog({
  upload,
  scoped = false,
  onClose,
}: {
  scoped?: boolean;
  upload: (files: InvoiceFileUpload[]) => Promise<{ items: InvoiceFileItem[] }>;
  onClose: (changed: boolean) => void;
}) {
  async function send(files: BatchUploadFile[]) {
    const body = await Promise.all(
      files.map(async ({ file, target }) => ({ ...(await readImportFile(file)), invoiceNo: target })),
    );
    return (await upload(body)).items.map((item) => ({
      filename: item.filename,
      target: item.invoiceNumber,
      status: item.status,
      reason: item.reason,
      paths: item.archivePaths,
    }));
  }

  return (
    <BatchUpload
      title="批量上传发票文件"
      fileLabel="发票文件"
      pickerHint="支持 PDF、JPG、PNG · 单个文件最高 10 MB · 可多选"
      intro={
        scoped
          ? "仅匹配当前任务内已通过比对的发票。文件名需包含发票号码。一票多柜时，各关联柜都会保存一份。"
          : "按发票号码匹配已通过的比对结果并归档，仅展示本次上传结果。"
      }
      help="支持 PDF、JPG、PNG，单个文件不超过 10 MB。文件名需包含发票号码，也可在未识别时补填。系统只归档比对已通过的发票，按关联子采购单保存到对应报关目录，跨报关单时每个目录各存一份。已有不同内容的文件时，系统不会覆盖。"
      accept=".pdf,.jpg,.jpeg,.png"
      targetLabel="发票号码"
      targetMaxLength={100}
      statusLabels={INVOICE_FILE_STATUS}
      assignable={["unmatched", "ambiguous"]}
      upload={send}
      onClose={onClose}
    />
  );
}
