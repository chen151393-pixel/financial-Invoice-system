import { useLiveQuery } from "../../../shared/hooks/useLiveQuery";
import { hasCriteria, landsOnAll, useSearchLanding } from "../../../shared/hooks/useSearchLanding";
import { useMemo, useState } from "react";
import { useSearchParams } from "react-router";
import { listTasks } from "../api";
import type { TaskList, TaskQuery, WritebackGroup } from "../types";
import type { BusinessLine } from "../../../shared/components/ui";

const groups: WritebackGroup[] = ["pending", "executing", "applied", "attention", "stale"];
export function readTaskQuery(params: URLSearchParams): TaskQuery {
  const group = params.get("group") as WritebackGroup;
  const page = Number(params.get("page") || 1);
  const pageSize = Number(params.get("pageSize") || 20);
  return {
    businessLine: (params.get("businessLine") || "all") as BusinessLine,
    keyword: params.get("keyword") || "",
    taskNo: params.get("taskNo") || "",
    invoiceNo: params.get("invoiceNo") || "",
    supplierName: params.get("supplierName") || "",
    parentOrderNo: params.get("parentOrderNo") || "",
    state: params.get("state") || "",
    group: groups.includes(group) ? group : "",
    page: Number.isInteger(page) && page >= 1 && page <= 100000 ? page : 1,
    pageSize: [20, 50, 100].includes(pageSize) ? pageSize : 20,
  };
}

export function useWritebackList() {
  const [params, setParams] = useSearchParams();
  const query = useMemo(() => readTaskQuery(params), [params]);
  const [result, setResult] = useState<{ key: string; data: TaskList | null; error: string }>({
    key: "",
    data: null,
    error: "",
  });
  const [refresh, setRefresh] = useState(0);
  const requestKey = JSON.stringify([query, refresh]);
  const loading = result.key !== requestKey;
  // 切换业务归属后不展示其他范围的旧卡片；失败仍保留同一范围的历史结果。
  const data =
    result.data?.businessLine && result.data.businessLine !== query.businessLine ? null : result.data;
  const error = result.error;
  const landing = useSearchLanding<WritebackGroup | "">(query.group);
  const live = useLiveQuery({
    queryKey: requestKey,
    read: (signal) => listTasks(query, signal),
    receive: (data) => {
      setResult({ key: requestKey, data, error: "" });
      // 查询栏选定的细分状态属于查询条件，不自动放宽
      const target = landing.settle(
        query.state ? null : landsOnAll(query.group, "", data.total, data.counts.all),
      );
      if (target !== null) apply({ group: target, page: 1 }, true);
    },
    fail: (reason) =>
      setResult((previous) => ({
        ...previous,
        key: requestKey,
        error: reason instanceof Error ? reason.message : "任务加载失败",
      })),
  });
  function change(patch: Partial<TaskQuery>) {
    if ("group" in patch || "businessLine" in patch) landing.reset();
    apply(patch);
  }
  function search(patch: Partial<TaskQuery>) {
    const { state, keyword, taskNo, invoiceNo, supplierName, parentOrderNo } = { ...query, ...patch };
    const group = landing.submit(hasCriteria({ keyword, taskNo, invoiceNo, supplierName, parentOrderNo }));
    apply({ ...patch, group: state ? "" : group });
  }
  function apply(patch: Partial<TaskQuery>, replace = false) {
    const next = { ...query, ...patch };
    const values = new URLSearchParams();
    values.set("businessLine", next.businessLine || "all");
    if (next.keyword) values.set("keyword", next.keyword);
    for (const key of ["taskNo", "invoiceNo", "supplierName", "parentOrderNo"] as const) {
      if (next[key]) values.set(key, next[key]);
    }
    if (next.group) values.set("group", next.group);
    if (next.state) values.set("state", next.state);
    if (next.page > 1) values.set("page", String(next.page));
    if (next.pageSize !== 20) values.set("pageSize", String(next.pageSize));
    setParams(values, { replace });
    // 同一条件再次查询也应重新读取状态与计数。
    setRefresh((value) => value + 1);
  }
  function reload() {
    setRefresh((value) => value + 1);
  }
  const selected: WritebackGroup | "all" =
    query.group || data?.states?.find((state) => state.state === query.state)?.group || "all";
  return {
    query,
    data,
    error,
    loading,
    change,
    search,
    reload,
    selected,
    landed: landing.landed,
    liveError: live.error,
  };
}
