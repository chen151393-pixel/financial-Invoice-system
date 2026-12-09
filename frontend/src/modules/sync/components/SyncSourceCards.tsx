import { Link } from "react-router";
import { paths } from "../../../app/paths";
import { Badge, Card, Icon } from "../../../shared/components/ui";
import { syncTime } from "../types/background";
import type { LogisticsConfiguration } from "../api/logistics-api";

type PlanState = { enabled: boolean; nextRunAt: string | null } | null;

/** 数据同步中心的平台入口。只展示接口返回的计划状态，不在前端汇总统计。 */
export function SyncSourceCards({
  plan,
  nsPlan,
  logistics,
}: {
  plan: PlanState;
  nsPlan: PlanState;
  logistics?: LogisticsConfiguration | null;
}) {
  return (
    <div className="sync-sources">
      <Card className="sync-source">
        <div className="sync-source__head">
          <span className="sync-source__logo" aria-hidden="true">
            N
          </span>
          <div>
            <h2>NetSuite</h2>
            <p>采购订单 · 子采购订单 · 报关单</p>
          </div>
          {nsPlan && (
            <span className="sync-phase" data-phase={nsPlan.enabled ? "completed" : "queued"}>
              {nsPlan.enabled ? "定时计划已启用" : "定时计划已暂停"}
            </span>
          )}
        </div>
        <dl className="sync-source__facts">
          <div>
            <dt>下次执行</dt>
            <dd>{nsPlan ? syncTime(nsPlan.nextRunAt) : "—"}</dd>
          </div>
        </dl>
        <div className="sync-source__foot">
          <span>只读 NS，不修改源单据</span>
          <Link className="ui-button ui-button--primary" to={paths.syncNs}>
            进入 NS 数据同步
          </Link>
        </div>
      </Card>
      <Card className="sync-source">
        <div className="sync-source__head">
          <span className="sync-source__logo sync-source__logo--lemon" aria-hidden="true">
            柠
          </span>
          <div>
            <h2>柠檬云发票</h2>
            <p>全部账套后台同步 · 定时计划</p>
          </div>
          {plan && (
            <span className="sync-phase" data-phase={plan.enabled ? "completed" : "queued"}>
              {plan.enabled ? "定时计划已启用" : "定时计划已暂停"}
            </span>
          )}
        </div>
        <dl className="sync-source__facts">
          <div>
            <dt>下次执行</dt>
            <dd>{plan ? syncTime(plan.nextRunAt) : "—"}</dd>
          </div>
        </dl>
        <div className="sync-source__foot">
          <span>关闭页面后继续运行</span>
          <Link className="ui-button ui-button--primary" to={paths.syncLemon}>
            配置发票同步
          </Link>
        </div>
      </Card>
      <Card className="sync-source" role="region" aria-label="物流系统同步来源">
        <div className="sync-source__head">
          <span className="sync-source__logo sync-source__logo--logistics" aria-hidden="true">
            <Icon name="truck" />
          </span>
          <div>
            <h2>物流系统</h2>
            <p>电商报关单 · 报关明细</p>
          </div>
          <Badge tone="neutral" dot={false}>
            {logistics?.connectionLabel ?? "状态待查询"}
          </Badge>
        </div>
        <dl className="sync-source__facts">
          <div>
            <dt>同步状态</dt>
            <dd>
              {logistics
                ? logistics.plan.enabled
                  ? `计划已启用 · ${syncTime(logistics.plan.nextRunAt)}`
                  : "定时计划未启用"
                : "进入物流同步查看配置与计划"}
            </dd>
          </div>
        </dl>
        <div className="sync-source__foot">
          <span>手动补拉 · 定时计划 · 执行记录</span>
          <Link className="ui-button ui-button--primary" to={paths.syncLogistics}>
            进入物流系统同步
          </Link>
        </div>
      </Card>
    </div>
  );
}
