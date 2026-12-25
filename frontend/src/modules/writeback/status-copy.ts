import type { IconName, Tone } from "../../shared/components/ui";
import type { TaskDetail } from "./types";

interface StatusCopy {
  tone: Tone;
  icon: IconName;
  title: string;
  text: string;
}

const copy = (tone: Tone, icon: IconName, title: string, text: string): StatusCopy => ({
  tone,
  icon,
  title,
  text,
});

/** 后端状态对应的标题与下一步说明；是否允许操作只看后端 actions，不在这里判断。 */
export function statusCopy(task: TaskDetail, writing: boolean, unverified: boolean): StatusCopy {
  const { reason } = task;
  if (writing) return copy("info", "clock", "正在回写 NS", "正在提交并等待 NS 返回结果，请勿重复提交。");
  if (unverified)
    return copy(
      "warning",
      "alert",
      "回写结果待核实",
      "请先刷新任务状态，取得最新结果后再处理；不要重复提交回写。",
    );
  switch (task.state) {
    case "queued":
      return copy("info", "clock", "等待查询 NS 账单", reason);
    case "waiting_bill":
      return copy("info", "clock", "等待 NS 账单", reason);
    case "needs_confirmation":
      return copy(
        "warning",
        "alert",
        task.businessLine === "ecommerce" ? "请分配账单金额" : "请确认账单归属",
        reason,
      );
    case "needs_preview":
      return copy("warning", "alert", "请核对写入金额", reason);
    case "ready":
      return task.writeback.allowed
        ? copy("warning", "clock", "等你确认，尚未写入 NS", "核对下方金额后，点击“回写到 NS”并确认。")
        : copy("warning", "alert", "尚未写入 NS", `暂不能写入：${task.writeback.reason}`);
    case "executing":
      return copy(
        "info",
        "clock",
        "正在写入 NS",
        "请勿重复提交，结果返回后本页自动更新。超过 10 分钟仍无结果，可到 NS 核实后标记。",
      );
    case "applied":
      return copy("success", "check", "NS 已登记", reason);
    case "conflict":
      return copy("warning", "alert", "NS 已有同号登记，未重复写入", reason);
    case "partial":
      return copy(
        "danger",
        "alert",
        "只写入了一部分，请处理",
        task.request?.nsRecordId ? `${reason}。不要再手工登记这张发票。` : reason,
      );
    case "unknown":
      return copy("danger", "alert", "写入结果不明，请到 NS 核实", reason);
    case "stale":
      return copy("neutral", "alert", "审核已失效", reason);
    default:
      return copy("danger", "alert", "任务需要处理", reason);
  }
}
