/**
 * 分段条：展示总量中已占用的几段与剩余部分，附文字图例。
 * width 为后端给出的 0–100 展示宽度，text 为后端金额或数量文本；组件不计算占比。
 */
export interface BarSegment {
  key: string;
  label: string;
  text: string;
  width: string;
  tone: "strong" | "soft";
}

export function SegmentBar({
  label,
  segments,
  rest,
}: {
  label: string;
  segments: readonly BarSegment[];
  rest: { label: string; text: string };
}) {
  return (
    <div className="ui-segment-bar" role="group" aria-label={label}>
      <div className="ui-segment-bar__track" aria-hidden="true">
        {segments.map((item) => (
          <span key={item.key} data-tone={item.tone} style={{ width: `${item.width}%` }} />
        ))}
      </div>
      <ul className="ui-segment-bar__legend">
        {segments.map((item) => (
          <li key={item.key}>
            <span className="ui-segment-bar__key" data-tone={item.tone} aria-hidden="true" />
            {item.label} {item.text}
          </li>
        ))}
        <li>
          <span className="ui-segment-bar__key" data-tone="rest" aria-hidden="true" />
          {rest.label} {rest.text}
        </li>
      </ul>
    </div>
  );
}
