import { useState } from "react";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorState,
  Segmented,
  Skeleton,
  type Tone,
} from "../../shared/components/ui";

const states = [
  { label: "待补资料", tone: "warning", description: "需要采购补齐附件" },
  { label: "待供应商开票", tone: "info", description: "等待外部供应商处理" },
  { label: "部分收票", tone: "progress", description: "有部分发票已入库" },
  { label: "已完结", tone: "success", description: "收票与归档均已完成" },
  { label: "处理失败", tone: "danger", description: "提示失败原因与恢复操作" },
] satisfies readonly { label: string; tone: Tone; description: string }[];

type FeedbackMode = "ready" | "empty" | "loading" | "error";

export function FeedbackPreview() {
  const [mode, setMode] = useState<FeedbackMode>("ready");

  return (
    <section id="feedback" className="kit-section" aria-labelledby="kit-feedback-title">
      <div className="kit-section-heading">
        <h2 id="kit-feedback-title">状态与反馈</h2>
        <p>状态说明发生了什么，反馈告诉操作者下一步怎么做。</p>
      </div>
      <div className="kit-feedback-grid">
        <Card className="kit-feedback-card">
          <h3>业务状态</h3>
          <ul className="kit-state-legend">
            {states.map(({ label, tone, description }) => (
              <li key={label}>
                <Badge tone={tone}>{label}</Badge>
                <span>{description}</span>
              </li>
            ))}
          </ul>
        </Card>
        <Card className="kit-feedback-card">
          <h3>页面反馈</h3>
          <Segmented
            label="切换反馈示例"
            value={mode}
            options={[
              { value: "ready", label: "有数据" },
              { value: "empty", label: "无数据" },
              { value: "loading", label: "加载中" },
              { value: "error", label: "加载失败" },
            ]}
            onChange={setMode}
          />
          <div className="kit-feedback-canvas">
            {mode === "ready" && (
              <div className="kit-feedback-ready">
                <Badge tone="success">数据已加载</Badge>
                <p>查询结果可浏览，点击任务可查看详细信息。</p>
              </div>
            )}
            {mode === "loading" && <Skeleton rows={3} label="正在读取任务列表" />}
            {mode === "empty" && (
              <EmptyState
                title="当前条件下没有记录"
                description="可以调整筛选条件，或回到全部任务。"
                action={<Button onClick={() => setMode("ready")}>查看全部</Button>}
              />
            )}
            {mode === "error" && (
              <ErrorState
                title="任务列表暂时无法加载"
                message="示例请求超时，请重新读取列表。"
                action={<Button onClick={() => setMode("ready")}>重新加载</Button>}
              />
            )}
          </div>
        </Card>
      </div>
    </section>
  );
}
