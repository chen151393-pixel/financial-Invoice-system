import { useEffect, useRef, useState } from "react";
import { Alert, Button, Dialog } from "../../../shared/components/ui";
import { readInvoiceFile } from "../api/invoice-files";
import type { TaskInvoiceFile } from "../types/invoice-file";

/** 查看共享盘中的发票原件；文件范围与校验值由后端核对，关闭后释放临时地址。 */
export function InvoiceFilePreview({ invoice }: { invoice: TaskInvoiceFile }) {
  const [file, setFile] = useState<{ url: string; name: string; image: boolean }>();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const request = useRef<AbortController | null>(null);
  const { taskId, fileId, invoiceNumber } = invoice;
  useEffect(() => () => request.current?.abort(), []);
  useEffect(() => {
    if (file) return () => URL.revokeObjectURL(file.url);
  }, [file]);
  if (!taskId || !fileId) return null;

  async function open(task: string, id: string) {
    const controller = new AbortController();
    request.current?.abort();
    request.current = controller;
    setPending(true);
    setError("");
    try {
      const { blob, filename } = await readInvoiceFile(task, id, controller.signal);
      if (controller.signal.aborted) return;
      setFile({
        url: URL.createObjectURL(blob),
        name: filename,
        image: blob.type.startsWith("image/"),
      });
    } catch (reason) {
      if (!controller.signal.aborted)
        setError(reason instanceof Error ? reason.message : "发票文件读取失败，请重试");
    } finally {
      if (!controller.signal.aborted) setPending(false);
    }
  }

  return (
    <>
      <Button
        size="sm"
        disabled={pending}
        aria-label={`预览发票 ${invoiceNumber}`}
        onClick={() => void open(taskId, fileId)}
      >
        {pending ? "读取中…" : "预览"}
      </Button>
      {error && <Alert tone="danger">{error}</Alert>}
      {file && (
        <Dialog
          title={`发票预览 · ${invoiceNumber}`}
          className="it-invoice-preview"
          onClose={() => setFile(undefined)}
          actions={
            <a className="ui-button ui-button--secondary ui-button--sm" href={file.url} download={file.name}>
              下载
            </a>
          }
        >
          {file.image ? (
            <img src={file.url} alt={`发票 ${invoiceNumber}`} />
          ) : (
            <iframe src={file.url} title={`发票 ${invoiceNumber}`} />
          )}
          <p className="it-help">{file.name} · 如未显示内容，请下载后查看。</p>
        </Dialog>
      )}
    </>
  );
}
