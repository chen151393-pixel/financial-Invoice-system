const clock = new Intl.DateTimeFormat("zh-CN", {
  timeZone: "Asia/Shanghai",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

/** 后端 UTC 时间按北京时间显示为“2026-12-25 11:12”；只有日期或无法识别时原样显示。 */
export const dateTime = (value: string | null | undefined) => {
  if (!value) return "—";
  const moment = /T.*(Z|[+-]\d{2}:\d{2})$/.test(value) ? new Date(value) : null;
  if (!moment || Number.isNaN(moment.getTime())) return value;
  const part = Object.fromEntries(clock.formatToParts(moment).map(({ type, value: text }) => [type, text]));
  return `${part.year}-${part.month}-${part.day} ${part.hour}:${part.minute}`;
};
