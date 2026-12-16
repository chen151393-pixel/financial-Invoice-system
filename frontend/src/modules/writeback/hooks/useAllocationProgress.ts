import { useEffect, useState } from "react";
import { allocationProgress } from "../api";
import type { AllocationProgress, BillSplit, TaskDetail } from "../types";

interface Calculation {
  input: BillSplit[];
  result?: AllocationProgress;
  error?: string;
}

export function useAllocationProgress(task: TaskDetail, splits: BillSplit[]) {
  const [calculation, setCalculation] = useState<Calculation>();
  const [attempt, setAttempt] = useState(0);
  const { id, revision, businessLine } = task;
  const calculate = businessLine === "ecommerce" && splits.length > 0;
  useEffect(() => {
    if (!calculate) return;
    const controller = new AbortController();
    const timer = setTimeout(() => {
      allocationProgress(id, revision, splits, controller.signal).then(
        (result) => {
          if (!controller.signal.aborted) setCalculation({ input: splits, result });
        },
        (error: unknown) => {
          if (!controller.signal.aborted)
            setCalculation({
              input: splits,
              error: error instanceof Error ? error.message : "分配金额试算失败",
            });
        },
      );
    }, 200);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [calculate, id, revision, splits, attempt]);

  // 新输入在后端返回前不可用上次的核算结果提交。
  const current = calculation?.input === splits ? calculation : undefined;
  return {
    result: calculate ? current?.result : task.allocationProgress,
    error: calculate ? current?.error : undefined,
    retry: () => {
      setCalculation(undefined);
      setAttempt((n) => n + 1);
    },
  };
}
