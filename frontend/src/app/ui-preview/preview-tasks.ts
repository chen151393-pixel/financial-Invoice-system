import type { Tone } from "../../shared/components/ui";

const taskStatus = {
  documents: { label: "待补资料", tone: "warning" },
  notify: { label: "待通知供应商", tone: "info" },
  done: { label: "已完结", tone: "success" },
} satisfies Record<string, { label: string; tone: Tone }>;

export type PreviewStatus = keyof typeof taskStatus;
export type PreviewLine = "电商" | "外贸";

export interface PreviewTask {
  id: string;
  supplier: string;
  line: PreviewLine;
  status: PreviewStatus;
  amount: string;
  owner: string;
}

export const previewTasks: readonly PreviewTask[] = [
  {
    id: "EC-DEMO-028",
    supplier: "远杉家居",
    line: "电商",
    status: "notify",
    amount: "¥ 48,620.00",
    owner: "陈宁",
  },
  {
    id: "EC-DEMO-027",
    supplier: "拾格包装",
    line: "电商",
    status: "documents",
    amount: "¥ 26,380.00",
    owner: "周然",
  },
  {
    id: "FT-DEMO-016",
    supplier: "澄江五金",
    line: "外贸",
    status: "notify",
    amount: "¥ 17,940.00",
    owner: "陈宁",
  },
  {
    id: "EC-DEMO-024",
    supplier: "青禾日用品",
    line: "电商",
    status: "done",
    amount: "¥ 12,760.00",
    owner: "许澄",
  },
  {
    id: "FT-DEMO-013",
    supplier: "安屿家纺",
    line: "外贸",
    status: "documents",
    amount: "¥ 32,100.00",
    owner: "许澄",
  },
  {
    id: "EC-DEMO-018",
    supplier: "禾也照明",
    line: "电商",
    status: "done",
    amount: "¥ 9,600.00",
    owner: "周然",
  },
];

export const ownerOptions = ["陈宁", "周然", "许澄"];
export const statusLabels = taskStatus;
