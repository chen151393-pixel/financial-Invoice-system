import { useState } from "react";
import {
  Alert,
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  ErrorState,
  Skeleton,
  Tabs,
} from "../../../shared/components/ui";
import { logisticsConfiguration } from "../api/logistics-api";
import { LogisticsManualPull } from "../components/LogisticsManualPull";
import { LogisticsCutoverForm } from "../components/LogisticsCutoverForm";
import { LogisticsPlanForm } from "../components/LogisticsPlanForm";
import { LogisticsSyncRecords } from "../components/LogisticsSyncRecords";
import { LogisticsSources } from "../components/LogisticsSources";
import { useLogisticsQuery } from "../hooks/useLogisticsQuery";
import { syncTime } from "../types/background";
import "../components/sync-background.css";
import "../components/sync-layout.css";
import "../components/sync-logistics.css";

export function LogisticsSyncPanel() {
  const [tab, setTab] = useState<"manual" | "plan">("manual");
  const [attempt, setAttempt] = useState(0);
  const { data, error, refresh } = useLogisticsQuery(
    "logistics-configuration",
    logisticsConfiguration,
    tab === "plan",
  );
  return (
    <div className="sync-background__stack sync-logistics">
      {error &&
        (data ? (
          <Alert tone="danger" title="状态刷新失败">
            {error}
          </Alert>
        ) : (
          <ErrorState
            title="物流配置读取失败"
            message={error}
            action={<Button onClick={refresh}>重新读取</Button>}
          />
        ))}
      {!data && !error && <Skeleton label="正在读取物流配置" />}
      {data && (
        <>
          <Card>
            <dl className="sync-logistics__status" aria-label="物流系统同步状态">
              <div>
                <dt>同步配置</dt>
                <dd>
                  <Badge tone={data.pull.allowed ? "success" : "warning"}>{data.connectionLabel}</Badge>
                </dd>
                <small>仅 BR 已确认并补齐单号的两表最终版</small>
              </div>
              <div>
                <dt>定时计划</dt>
                <dd>{data.plan.enabled ? "已启用" : "未启用"}</dd>
                <small>
                  {data.plan.lookbackDays
                    ? `每轮回扫最近 ${data.plan.lookbackDays} 天实际装柜资料`
                    : "全量扫描，不限装柜日期"}
                </small>
              </div>
              <div>
                <dt>下次执行</dt>
                <dd>{syncTime(data.plan.nextRunAt)}</dd>
                <small>北京时间</small>
              </div>
            </dl>
          </Card>
          <Card
            className="sync-background sync-background--flush"
            role="region"
            aria-label="物流系统报关数据同步"
          >
            <CardHeader
              title="电商报关最终版本与明细"
              description="服务端主动拉取 · 每页最多 20 份当前资料 · 完整轮次后对账"
            />
            <Tabs
              label="物流同步配置方式"
              items={[
                { key: "manual", label: "手动补拉" },
                { key: "plan", label: "定时计划" },
              ]}
              value={tab}
              onChange={setTab}
            />
            <div hidden={tab !== "manual"}>
              <LogisticsManualPull configuration={data} onStarted={() => setAttempt((value) => value + 1)} />
            </div>
            <div hidden={tab !== "plan"}>
              <LogisticsPlanForm
                key={data.plan.revision}
                configuration={data}
                onSaved={() => {
                  refresh();
                  setTab("manual");
                }}
              />
            </div>
            <CardContent>
              <details>
                <summary>保存与使用规则</summary>
                <p>
                  全部页面读取成功后才核对撤销。首次同步和正式换版保存历史快照，更正、消失或恢复需人工复核，不自动改票、删票或重复开票。报关币种金额不能直接作为人民币含税开票金额。分页期间上游可能变化，开票前请按柜号重新核对。
                </p>
              </details>
            </CardContent>
          </Card>
        </>
      )}
      <LogisticsSyncRecords key={`records:${attempt}`} />
      {data?.cutover && <LogisticsCutoverForm state={data.cutover} onConfirmed={refresh} />}
      <LogisticsSources key={`sources:${attempt}`} />
    </div>
  );
}
