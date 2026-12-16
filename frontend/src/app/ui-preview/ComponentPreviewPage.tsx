import { useState } from "react";
import { Link } from "react-router";
import { Badge, Icon, MetricCard, Stepper, type StepItem } from "../../shared/components/ui";
import { paths } from "../paths";
import { FeedbackPreview } from "./FeedbackPreview";
import { TaskQueuePreview } from "./TaskQueuePreview";
import "./component-preview.css";

const flow = [
  { key: "review", label: "财务核对", state: "done", detail: "采购金额和开票依据已确认。" },
  { key: "archive", label: "合同归档", state: "done", detail: "子采购合同已归档，可供供应商核对。" },
  { key: "notify", label: "通知供应商", state: "current", detail: "合同已齐，等待采购通知供应商开票。" },
  { key: "receipt", label: "收票核对", state: "waiting", detail: "收到进项发票后核对金额和采购明细。" },
] satisfies readonly (StepItem & { detail: string })[];

export default function ComponentPreviewPage() {
  const [focusStep, setFocusStep] = useState("notify");
  const activeStep = flow.find((step) => step.key === focusStep);

  return (
    <div className="kit-preview">
      <header className="kit-bar">
        <div className="kit-wrap kit-bar__inner">
          <Link to={paths.workbench} className="kit-brand">
            <span className="kit-brand__mark">
              <Icon name="invoice" />
            </span>
            <span>发票对账平台</span>
          </Link>
          <nav aria-label="预览目录" className="kit-nav">
            <a href="#queue">业务示例</a>
            <a href="#metrics">指标卡</a>
            <a href="#feedback">状态反馈</a>
          </nav>
          <Badge tone="info" dot={false}>
            演示数据
          </Badge>
        </div>
      </header>

      <main className="kit-wrap kit-main">
        <section className="kit-intro" aria-labelledby="kit-title">
          <div className="kit-intro__copy">
            <h1 id="kit-title">公共组件预览</h1>
            <p>以开票跟进为例，体验如何查询任务、识别处理状态和维护采购分工。</p>
            <a className="ui-button ui-button--primary" href="#queue">
              体验任务列表 <Icon name="chevronRight" />
            </a>
          </div>
          <div className="kit-flow">
            <div className="kit-flow__heading">
              <h2>一张开票任务的进度</h2>
              <Badge tone="info">待通知供应商</Badge>
            </div>
            <Stepper label="开票任务进度" steps={flow} selectedKey={focusStep} onSelect={setFocusStep} />
            <p className="kit-flow__detail" aria-live="polite">
              <strong>{activeStep?.label}</strong>
              <span>{activeStep?.detail}</span>
            </p>
          </div>
        </section>

        <TaskQueuePreview />

        <section className="kit-section" id="metrics" aria-labelledby="kit-metrics-title">
          <div className="kit-section-heading">
            <h2 id="kit-metrics-title">数据概览</h2>
            <p>金额标明单位和范围，异常任务用文字与颜色同时提示。</p>
          </div>
          <div className="kit-metrics">
            <MetricCard
              label="任务应开金额"
              value="147,400.00"
              unit="元"
              hint="6 项演示任务"
              icon="amount"
              featured
            />
            <MetricCard label="已完结" value="2" unit="项" hint="收票与归档均已完成" icon="check" />
            <MetricCard
              label="待补资料"
              value="2"
              unit="项"
              hint="采购需继续跟进"
              badge={
                <Badge tone="warning" dot={false}>
                  需处理
                </Badge>
              }
            />
          </div>
        </section>

        <FeedbackPreview />
      </main>
    </div>
  );
}
