import type { ReactNode } from "react";
import { Alert } from "./States";

/** 查询后自动切换卡片的说明：原卡片没有结果，当前展示的是另一张卡片。 */
export function SearchLandingNotice({
  from,
  to,
  subject,
  children,
}: {
  from: string;
  to: string;
  subject: string;
  children?: ReactNode;
}) {
  return (
    <div role="status">
      <Alert tone="info">
        「{from}」中没有符合当前条件的{subject}，已切换到「{to}」。{children}
      </Alert>
    </div>
  );
}
