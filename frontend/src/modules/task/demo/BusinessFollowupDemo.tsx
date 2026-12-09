import { useState } from "react";
import {
  Alert,
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  Dialog,
  EmptyState,
  Field,
  FilterBar,
  StatCard,
  StatGrid,
  Stepper,
  Tabs,
} from "../../../shared/components/ui";
import { filterProcurementDemo, type ProcurementDemoItem } from "./business-procurement-demo-data";
import type { SupplierDemoLine } from "./business-suppliers-demo-data";
import "./business-procurement-demo.css";

function FollowupDetail({
  item,
  ecommerce,
  onClose,
}: {
  item: ProcurementDemoItem;
  ecommerce: boolean;
  onClose: () => void;
}) {
  const [view, setView] = useState<"basis" | "notification" | "documents">("basis");
  return (
    <Dialog
      title="开票跟进详情 · 布局示例"
      onClose={onClose}
      placement="right"
      className="procurement-task-demo__drawer"
    >
      <div className="procurement-task-demo__body">
        <strong>
          {item.supplier} · {item.company}
        </strong>
        <Tabs
          label="跟进详情分区"
          value={view}
          onChange={setView}
          items={[
            { key: "basis", label: "业务依据" },
            { key: "notification", label: "开票通知" },
            { key: "documents", label: "合同与资料" },
          ]}
        />
        {view === "basis" && (
          <>
            <dl className="procurement-task-demo__facts">
              <div>
                <dt>来源单号</dt>
                <dd>{item.reference}</dd>
              </div>
              <div>
                <dt>报关单号</dt>
                <dd>{item.declaration}</dd>
              </div>
              <div>
                <dt>采购负责人</dt>
                <dd>{item.owner}</dd>
              </div>
              <div>
                <dt>应开金额</dt>
                <dd>{item.expected ?? "待明确，不以报关金额代替"}</dd>
              </div>
            </dl>
            <Alert tone="info">{item.reason}</Alert>
          </>
        )}
        {view === "notification" && (
          <>
            <dl className="procurement-task-demo__facts">
              <div>
                <dt>是否通知开票</dt>
                <dd>{item.notifyEnabled ? "已开启偏好（样例）" : "不通知"}</dd>
              </div>
              <div>
                <dt>企微开票群</dt>
                <dd>{item.group}</dd>
              </div>
            </dl>
            <div className="ui-filter-bar">
              <Field label="通知草稿 · 仅供查看" grow>
                <textarea
                  rows={4}
                  readOnly
                  value={
                    ecommerce
                      ? "【草稿布局示例】开票业务依据尚未明确，具体开票范围、金额和附件待补充。"
                      : "【虚构草稿】请核对本次开票范围及合同附件。本示例不会发送消息。"
                  }
                />
              </Field>
            </div>
            <Button disabled variant="primary">
              发送企微通知（未接入）
            </Button>
          </>
        )}
        {view === "documents" && (
          <>
            <Alert tone="info" title="合同与资料区域">
              {ecommerce
                ? "合同业务标的、金额及单价取值尚未确定；此处预留合同与回签资料的位置，不生成实际合同。"
                : "复用现有合同、报关资料、回签合同和发票文件的归集方式。此处没有真实归档文件。"}
            </Alert>
            <EmptyState
              title="没有可下载的真实附件"
              description="本页只预览资料位置，不访问 NS、共享盘或真实文件。"
              icon="contract"
            />
          </>
        )}
      </div>
    </Dialog>
  );
}

export function BusinessFollowupDemo({
  businessLine,
  onConfigure,
}: {
  businessLine: SupplierDemoLine;
  onConfigure: () => void;
}) {
  const ecommerce = businessLine === "ecommerce";
  const [keyword, setKeyword] = useState("");
  const [submitted, setSubmitted] = useState("");
  const [detail, setDetail] = useState<ProcurementDemoItem | null>(null);
  const rows = filterProcurementDemo(businessLine, submitted);
  return (
    <div className="procurement-task-demo">
      <Alert tone="info" title={ecommerce ? "电商开票跟进 · 线索布局" : "外贸开票跟进 · 虚构任务"}>
        {ecommerce
          ? "供应商归属为人工设定的演示关系；海关审核不会在本示例中自动生成任务，应开金额和开票依据仍待明确。"
          : "沿用现有双审、合同、通知和收票的流程结构。所有状态与金额均为预置样例。"}
      </Alert>
      <StatGrid min={180} label="跟进样例概况">
        <StatCard
          glyph="跟"
          label={ecommerce ? "报关跟进线索" : "示例任务"}
          value="2"
          note="固定布局样例"
          compact
          tone="primary"
        />
        <StatCard
          glyph="据"
          label={ecommerce ? "开票依据" : "未收回金额"}
          value={ecommerce ? "待明确" : "5,200.00 元"}
          note={ecommerce ? "不推定应开票金额" : "固定示例金额"}
          compact
          tone="warning"
        />
        <StatCard
          glyph="群"
          label="负责人和开票群"
          value="独立配置"
          note="按业务线区分"
          compact
          tone="info"
        />
      </StatGrid>
      <Card>
        <CardHeader
          title={ecommerce ? "电商报关跟进线索" : "外贸开票任务样例"}
          description="查看负责人、通知偏好、当前卡点及跟进详情。"
          actions={<Button onClick={onConfigure}>维护人员与开票群</Button>}
        />
        <FilterBar
          embedded
          onSubmit={() => setSubmitted(keyword.trim())}
          actions={
            <>
              <Button type="submit" variant="primary">
                查询样例
              </Button>
              <Button
                onClick={() => {
                  setKeyword("");
                  setSubmitted("");
                }}
              >
                清空
              </Button>
            </>
          }
        >
          <Field label="供应商 / 抬头 / 报关单 / 来源单号" grow>
            <input
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
              placeholder="例如：禾木、0083"
            />
          </Field>
        </FilterBar>
      </Card>
      {!rows.length && (
        <Card>
          <EmptyState title="没有符合条件的跟进样例" description="调整关键词后重新查询。" />
        </Card>
      )}
      {rows.map((item) => (
        <Card key={item.id}>
          <CardHeader
            title={item.supplier}
            description={`${item.company} · ${item.owner}`}
            actions={
              <>
                <Badge tone={item.collected ? "success" : "warning"}>{item.status}</Badge>
                <Button onClick={() => setDetail(item)}>跟进详情示例</Button>
              </>
            }
          />
          <CardContent>
            <div className="procurement-task-demo__meta">
              <span>来源：{item.reference}</span>
              <span>报关号：{item.declaration}</span>
              <span>待收金额：{item.outstanding ?? "待明确"}</span>
            </div>
            <Stepper label={`${item.reference}跟进流程示意`} steps={item.steps} compact />
            <p className="procurement-task-demo__muted">{item.reason}</p>
          </CardContent>
        </Card>
      ))}
      {detail && <FollowupDetail item={detail} ecommerce={ecommerce} onClose={() => setDetail(null)} />}
    </div>
  );
}
