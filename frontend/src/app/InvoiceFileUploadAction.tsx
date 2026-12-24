import { useState } from "react";
import type { TaskUploadScope } from "../shared/api/task-upload-scope";
import { uploadInvoiceFiles } from "../modules/matching/api/invoice-file-api";
import { InvoiceFileUploadDialog } from "../modules/matching/components/InvoiceFileUploadDialog";
import { Button } from "../shared/components/ui";

/** 在应用组合层接入发票归档，任务模块不依赖 matching 的内部组件或接口。 */
export default function InvoiceFileUploadAction({
  disabled,
  onUploaded,
  label = "批量上传发票文件",
  taskScope,
}: {
  disabled: boolean;
  onUploaded: () => void;
  label?: string;
  taskScope?: TaskUploadScope;
}) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button size="sm" disabled={disabled} onClick={() => setOpen(true)}>
        {label}
      </Button>
      {open && (
        <InvoiceFileUploadDialog
          upload={(files) => uploadInvoiceFiles(files, taskScope)}
          scoped={!!taskScope}
          onClose={(changed) => {
            setOpen(false);
            if (changed) onUploaded();
          }}
        />
      )}
    </>
  );
}
