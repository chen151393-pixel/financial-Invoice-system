import { useEffect, useState } from "react";
import { Button, ErrorState, Skeleton } from "../../../shared/components/ui";
import {
  getEcommerceReviewDetail,
  type ContractButton,
  type EcommerceReviewDetail,
} from "../ecommerce-review-api";
import { EcommerceReviewRows } from "./EcommerceReviewRows";

type State =
  | { kind: "loading" }
  | { kind: "ready"; data: EcommerceReviewDetail }
  | { kind: "error"; message: string };

export function EcommerceReviewDetails({
  id,
  contractButton,
}: {
  id: string;
  contractButton?: ContractButton;
}) {
  const [state, setState] = useState<State>({ kind: "loading" });
  const [attempt, retry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    void getEcommerceReviewDetail(id, controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) setState({ kind: "ready", data });
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) {
          setState({ kind: "error", message: error instanceof Error ? error.message : "请稍后重试" });
        }
      });
    return () => controller.abort();
  }, [id, attempt]);

  if (state.kind === "loading") return <Skeleton label="正在读取报关项与子采购行" />;
  if (state.kind === "error") {
    return (
      <ErrorState
        title="报关明细加载失败"
        message={state.message}
        action={
          <Button
            onClick={() => {
              setState({ kind: "loading" });
              retry((value) => value + 1);
            }}
          >
            重新读取明细
          </Button>
        }
      />
    );
  }
  return <EcommerceReviewRows detail={state.data} contractButton={contractButton} />;
}
