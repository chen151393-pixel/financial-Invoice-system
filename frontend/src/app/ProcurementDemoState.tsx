import { useState, type ReactNode } from "react";
import { Button, Card, EmptyState, ErrorState, Skeleton, Tabs } from "../shared/components/ui";

type PreviewState = "ready" | "loading" | "empty" | "error";

/** 只控制独立示例的页面状态，不请求或生成业务数据。 */
export function ProcurementDemoState({
  label,
  children,
  initialState = "ready",
}: {
  label: string;
  children: ReactNode;
  initialState?: PreviewState;
}) {
  const [state, setState] = useState<PreviewState>(initialState);
  return (
    <div className="business-demo">
      {state === "ready" && children}
      {state === "loading" && (
        <Card>
          <Skeleton label={`演示：正在读取${label}`} rows={5} />
        </Card>
      )}
      {state === "empty" && (
        <Card>
          <EmptyState
            title={`暂无${label}记录（演示）`}
            description="当前查询范围没有记录，可恢复预置样例查看布局。"
            action={<Button onClick={() => setState("ready")}>恢复样例</Button>}
          />
        </Card>
      )}
      {state === "error" && (
        <Card>
          <ErrorState
            title={`${label}读取失败（演示）`}
            message="仅展示失败状态，没有发起真实请求。"
            action={<Button onClick={() => setState("ready")}>恢复样例</Button>}
          />
        </Card>
      )}
      <details className="business-demo__states">
        <summary>演示页面状态</summary>
        <Tabs
          label={`${label}示例状态`}
          value={state}
          items={[
            { key: "ready", label: "正常数据" },
            { key: "loading", label: "加载中" },
            { key: "empty", label: "空结果" },
            { key: "error", label: "失败" },
          ]}
          onChange={setState}
        />
      </details>
    </div>
  );
}
