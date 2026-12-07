import { useState } from "react";
import { uploadInvoiceFiles } from "../modules/matching/api/invoice-file-api";
import { InvoiceFileUploadDialog } from "../modules/matching/components/InvoiceFileUploadDialog";
import { Button } from "../shared/components/ui";

/** 在应用组合层接入发票归档，任务模块不依赖 matching 的内部组件或接口。 */
export default function InvoiceFileUploadAction({
  disabled,
  onUploaded,
}: {
  disabled: boolean;
  onUploaded: () => void;
}) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button size="sm" disabled={disabled} onClick={() => setOpen(true)}>
        批量上传发票文件
      </Button>
      {open && (
        <InvoiceFileUploadDialog
          upload={uploadInvoiceFiles}
          onClose={(changed) => {
            setOpen(false);
            if (changed) onUploaded();
          }}
        />
      )}
    </>
  );
}
