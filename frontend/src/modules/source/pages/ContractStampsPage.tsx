import { useEffect, useState, type FormEvent } from "react";
import {
  Alert,
  Button,
  Card,
  CardContent,
  CardHeader,
  DataTable,
  Dialog,
  EmptyState,
  ErrorState,
  Field,
  Skeleton,
} from "../../../shared/components/ui";
import {
  contractStampImage,
  listContractStamps,
  saveContractStamp,
  type ContractStamp,
} from "../api/contract-stamps";
import "./contract-stamps.css";

type State =
  | { kind: "loading" }
  | { kind: "error"; message: string }
  | { kind: "ready"; items: ContractStamp[] };

export function ContractStampsPage() {
  const [state, setState] = useState<State>({ kind: "loading" });
  const [version, setVersion] = useState(0);
  const [editing, setEditing] = useState<ContractStamp | null | undefined>();
  const [saved, setSaved] = useState("");
  function reload() {
    setState({ kind: "loading" });
    setVersion((value) => value + 1);
  }
  useEffect(() => {
    const controller = new AbortController();
    listContractStamps(controller.signal)
      .then(({ items }) => setState({ kind: "ready", items }))
      .catch((error: unknown) => {
        if (!controller.signal.aborted)
          setState({ kind: "error", message: error instanceof Error ? error.message : "读取失败" });
      });
    return () => controller.abort();
  }, [version]);

  return (
    <Card>
      <CardHeader
        title="采购抬头与印章"
        description="上传透明底 PNG，采购合同生成时按需方全称选用。"
        actions={
          <Button
            variant="primary"
            size="sm"
            disabled={state.kind !== "ready"}
            onClick={() => setEditing(null)}
          >
            新增印章
          </Button>
        }
      />
      <CardContent>
        {saved && <Alert tone="success">{saved}</Alert>}
        {state.kind === "loading" && <Skeleton rows={3} label="正在读取采购合同印章" />}
        {state.kind === "error" && (
          <ErrorState
            title="印章配置读取失败"
            message={state.message}
            action={<Button onClick={reload}>重新读取</Button>}
          />
        )}
        {state.kind === "ready" &&
          (state.items.length ? (
            <DataTable
              label="采购合同印章"
              rows={state.items}
              rowKey={(row) => row.title}
              minWidth={480}
              columns={[
                { key: "title", header: "采购抬头", render: (row) => row.title },
                {
                  key: "stamp",
                  header: "印章预览",
                  width: "100px",
                  render: (row) => (
                    <img
                      className="purchase-stamp-preview"
                      src={contractStampImage(row)}
                      alt={`${row.title}印章`}
                    />
                  ),
                },
                {
                  key: "action",
                  header: "操作",
                  width: "120px",
                  render: (row) => (
                    <Button size="sm" onClick={() => setEditing(row)}>
                      更换印章
                    </Button>
                  ),
                },
              ]}
            />
          ) : (
            <EmptyState title="还没有采购合同印章" description="新增需方抬头，并上传对应的印章图片。" />
          ))}
      </CardContent>
      {editing !== undefined && (
        <StampDialog
          stamp={editing}
          onClose={() => setEditing(undefined)}
          onSaved={(title) => {
            setEditing(undefined);
            setSaved(`已保存 ${title} 的印章`);
            reload();
          }}
        />
      )}
    </Card>
  );
}

function StampDialog({
  stamp,
  onClose,
  onSaved,
}: {
  stamp: ContractStamp | null;
  onClose: () => void;
  onSaved: (title: string) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const data = new FormData(event.currentTarget);
    const file = data.get("stamp");
    if (!(file instanceof File)) return;
    setBusy(true);
    setError("");
    try {
      const result = await saveContractStamp(
        stamp?.title ?? String(data.get("title")),
        stamp?.revision ?? 0,
        file,
      );
      onSaved(result.title);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "印章保存失败");
    } finally {
      setBusy(false);
    }
  }
  return (
    <Dialog title={stamp ? "更换采购合同印章" : "新增采购合同印章"} busy={busy} onClose={onClose}>
      <form className="purchase-stamp-form" onSubmit={(event) => void submit(event)}>
        {error && <Alert tone="danger">{error}</Alert>}
        <Field label="采购抬头全称">
          <input
            name="title"
            defaultValue={stamp?.title}
            readOnly={!!stamp}
            disabled={busy}
            required
            maxLength={500}
            placeholder="与合同需方名称一致"
          />
        </Field>
        <Field label="印章图片">
          <input
            name="stamp"
            type="file"
            accept="image/png,.png"
            disabled={busy}
            required
            aria-describedby="purchase-stamp-file-hint"
          />
        </Field>
        <small id="purchase-stamp-file-hint">静态 PNG，最大 2 MB，边长不超过 1600 像素</small>
        <Button type="submit" variant="primary" disabled={busy}>
          {busy ? "正在保存…" : "保存印章"}
        </Button>
      </form>
    </Dialog>
  );
}
