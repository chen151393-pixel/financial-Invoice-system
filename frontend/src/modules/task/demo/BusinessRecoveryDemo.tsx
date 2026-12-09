import { useState } from "react";
import {
  Alert,
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  DataTable,
  EmptyState,
  Field,
  FilterBar,
  StatCard,
  StatGrid,
  Tabs,
  TrendChart,
  type Column,
} from "../../../shared/components/ui";
import {
  filterProcurementDemo,
  procurementDemoItems,
  type ProcurementDemoItem,
} from "./business-procurement-demo-data";
import type { SupplierDemoLine } from "./business-suppliers-demo-data";
import "./business-procurement-demo.css";

export function BusinessRecoveryDemo({
  businessLine,
  onFollowup,
}: {
  businessLine: SupplierDemoLine;
  onFollowup: () => void;
}) {
  const ecommerce = businessLine === "ecommerce";
  const [owner, setOwner] = useState("");
  const [keyword, setKeyword] = useState("");
  const [search, setSearch] = useState({ keyword: "", owner: "" });
  const [view, setView] = useState<"all" | "outstanding" | "collected">("all");
  const rows = filterProcurementDemo(businessLine, search.keyword, search.owner).filter(
    (row) => ecommerce || view === "all" || (view === "collected" ? row.collected : !row.collected),
  );
  const columns: readonly Column<ProcurementDemoItem>[] = [
    {
      key: "supplier",
      header: "供应商 / 抬头",
      render: (row) => (
        <div className="procurement-task-demo__cell">
          <strong>{row.supplier}</strong>
          <span>{row.company}</span>
        </div>
      ),
    },
    { key: "owner", header: "采购负责人", render: (row) => row.owner },
    { key: "reference", header: "来源单号", render: (row) => row.reference },
    { key: "expected", header: "应开金额", align: "right", render: (row) => row.expected ?? "待明确" },
    {
      key: "outstanding",
      header: "未收回金额",
      align: "right",
      render: (row) => row.outstanding ?? "待明确",
    },
    {
      key: "status",
      header: "回收状态",
      render: (row) => (
        <Badge tone={ecommerce ? "neutral" : row.collected ? "success" : "warning"}>
          {ecommerce ? "业务依据待明确" : row.collected ? "已收齐（样例）" : "未收齐（样例）"}
        </Badge>
      ),
    },
    {
      key: "action",
      header: "处理入口",
      render: () => (
        <Button size="sm" variant="ghost" onClick={onFollowup}>
          查看跟进示例
        </Button>
      ),
    },
  ];
  return (
    <div className="procurement-task-demo">
      <Alert tone="info" title={ecommerce ? "电商应收发票看板 · 布局示例" : "外贸应收发票看板 · 固定样例"}>
        {ecommerce
          ? "电商开票金额、月份与回收期限尚未确定，下方保留统计和清单的位置，未知金额不按零元展示。"
          : "沿用现有采购应收发票口径。概况与趋势为固定虚构样例；清单可独立筛选，不改变正式统计。"}
      </Alert>
      <StatGrid label="应收发票概况样例" min={160}>
        <StatCard
          glyph="应"
          label="应开金额"
          value={ecommerce ? "待明确" : "20,400.00 元"}
          note={ecommerce ? "需要实际开票依据" : "全部预置样例"}
          compact
          tone="primary"
        />
        <StatCard
          glyph="收"
          label="已收金额"
          value={ecommerce ? "待接入" : "15,200.00 元"}
          note={ecommerce ? "未连接收票台账" : "全部预置样例"}
          compact
          tone="success"
        />
        <StatCard
          glyph="未"
          label="未收回金额"
          value={ecommerce ? "待明确" : "5,200.00 元"}
          note={ecommerce ? "未知不等于零" : "全部预置样例"}
          compact
          tone="warning"
        />
        <StatCard
          glyph="率"
          label="任务回收率"
          value={ecommerce ? "—" : "50%"}
          note={ecommerce ? "任务口径待明确" : "1 / 2 个样例收齐"}
          compact
          tone="info"
        />
      </StatGrid>
      <div className="procurement-task-demo__charts">
        <Card>
          <CardHeader
            title="发票回收趋势"
            description={ecommerce ? "月份口径确定后展示趋势" : "固定虚构数量，仅展示图表布局"}
          />
          <CardContent>
            {ecommerce ? (
              <EmptyState
                title="暂不生成电商回收趋势"
                description="先明确开票月份、应开金额和有效收票的来源。"
                icon="chart"
              />
            ) : (
              <TrendChart
                label="虚构样例任务回收趋势"
                categories={["9月", "10月", "11月", "12月"]}
                grouped
                bars={[
                  { key: "due", label: "应收任务（样例）", values: [8, 10, 12, 2] },
                  { key: "collected", label: "收齐任务（样例）", values: [8, 9, 10, 1] },
                ]}
                height={210}
              />
            )}
          </CardContent>
        </Card>
        <Card>
          <CardHeader title="统计口径" />
          <CardContent>
            <dl className="procurement-task-demo__facts">
              <div>
                <dt>统计对象</dt>
                <dd>采购应收发票，不是客户货款</dd>
              </div>
              <div>
                <dt>开票月份</dt>
                <dd>{ecommerce ? "待确定，不套用财务审核日期" : "按财务审核通过日期归月"}</dd>
              </div>
              <div>
                <dt>回收期限</dt>
                <dd>{ecommerce ? "待确定" : "开票月份的次月底前"}</dd>
              </div>
              <div>
                <dt>采购员</dt>
                <dd>当前业务线下的供应商负责人</dd>
              </div>
            </dl>
          </CardContent>
        </Card>
      </div>
      <Card>
        <CardHeader
          title={ecommerce ? "待衔接的电商线索" : "应收发票清单样例"}
          actions={
            <Button disabled title="本示例不导出真实数据">
              导出（未接入）
            </Button>
          }
        />
        <FilterBar
          embedded
          onSubmit={() => setSearch({ keyword: keyword.trim(), owner })}
          actions={
            <>
              <Button type="submit" variant="primary">
                查询样例
              </Button>
              <Button
                onClick={() => {
                  setKeyword("");
                  setOwner("");
                  setSearch({ keyword: "", owner: "" });
                  setView("all");
                }}
              >
                重置
              </Button>
            </>
          }
        >
          <Field label="开票月份">
            <select disabled value={ecommerce ? "" : "2026-12"}>
              <option value="">月份口径待明确</option>
              {!ecommerce && <option value="2026-12">2026年12月（样例）</option>}
            </select>
          </Field>
          <Field label="采购负责人">
            <select value={owner} onChange={(event) => setOwner(event.target.value)}>
              <option value="">全部人员</option>
              {procurementDemoItems[businessLine].map((row) => (
                <option key={row.id} value={row.owner}>
                  {row.owner}
                </option>
              ))}
            </select>
          </Field>
          <Field label="供应商 / 抬头 / 单号" grow>
            <input
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
              placeholder="输入样例关键词"
            />
          </Field>
        </FilterBar>
        {!ecommerce && (
          <CardContent>
            <Tabs
              label="回收清单状态"
              value={view}
              onChange={setView}
              items={[
                { key: "all", label: "全部" },
                { key: "outstanding", label: "未收齐" },
                { key: "collected", label: "已收齐" },
              ]}
            />
          </CardContent>
        )}
        {rows.length ? (
          <DataTable
            label="应收发票清单示例"
            rows={rows}
            columns={columns}
            rowKey={(row) => row.id}
            minWidth={1150}
          />
        ) : (
          <EmptyState title="没有符合条件的应收样例" description="调整采购负责人或关键词后重新查询。" />
        )}
      </Card>
    </div>
  );
}
