import { useEffect } from "react";
import { useRouteError } from "react-router";
import { Button, Card, ErrorState } from "../shared/components/ui";
import { isAssetLoadError, recoverAssetLoad } from "./asset-recovery";
import "./route-error.css";

/** 与入口一起加载，页面分包不可用时仍能提供中文提示和恢复操作。 */
export function PageLoadFailure({ error }: { error: unknown }) {
  const assetError = isAssetLoadError(error);
  useEffect(() => {
    recoverAssetLoad(error);
  }, [error]);

  return (
    <main className="app-route-error" aria-label="页面加载失败">
      <Card className="app-route-error__panel">
        <ErrorState
          title={assetError ? "页面资源加载失败" : "页面暂时无法打开"}
          message={
            assetError
              ? "系统可能已更新，或网络暂时不可用。请检查网络后刷新页面；若仍失败，请联系管理员。"
              : "请刷新页面后重试；若仍无法打开，请联系管理员。"
          }
          action={
            <Button variant="primary" onClick={() => window.location.reload()}>
              刷新页面
            </Button>
          }
        />
      </Card>
    </main>
  );
}

export function RouteErrorPage() {
  return <PageLoadFailure error={useRouteError()} />;
}
