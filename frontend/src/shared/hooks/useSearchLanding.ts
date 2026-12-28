import { useRef, useState } from "react";

/**
 * 查询后的自动切换：当前卡片没有结果、别处有结果时，切换到有结果的卡片并说明原因。
 *
 * 只在用户提交查询后的首次结果判断一次；手动选卡、翻页和自动刷新都不切换。
 * 是否切换、切到哪里由页面按后端张数决定，这里只管理时机与提示。
 */
export function useSearchLanding<T extends string>(current: T) {
  const waiting = useRef(false);
  const [landed, setLanded] = useState<{ from: T; to: T } | null>(null);
  // 之后又换到其他卡片（包括浏览器后退）时，上次的切换说明不再适用
  const shown = landed?.to === current ? landed : null;
  return {
    landed: shown,
    /** 提交查询时调用，返回本次应查询的卡片：上次自动切换过的，先回到原卡片重新判断。 */
    submit(searched: boolean): T {
      waiting.current = searched;
      setLanded(null);
      return shown ? shown.from : current;
    },
    /** 手动选卡、切换业务归属时调用。 */
    reset() {
      waiting.current = false;
      setLanded(null);
    },
    /** 收到结果时调用；返回需要切换到的卡片，不切换时为 null。 */
    settle(target: T | null): T | null {
      const first = waiting.current;
      waiting.current = false;
      if (!first || target === null || target === current) return null;
      setLanded({ from: current, to: target });
      return target;
    },
  };
}

/** 有“全部”卡片的列表：当前状态为空而全部有结果时切到“全部”。张数均来自后端。 */
export function landsOnAll<T extends string>(status: T, all: T, total: number, allTotal: number): T | null {
  return status !== all && total === 0 && allTotal > 0 ? all : null;
}

/** 查询条件中是否至少填写了一项。 */
export function hasCriteria(values: object) {
  return Object.values(values).some((value) => typeof value === "string" && value.trim() !== "");
}
