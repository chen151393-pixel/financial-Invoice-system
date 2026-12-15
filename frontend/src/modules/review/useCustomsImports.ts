import { useRef, useState } from "react";
import { useLiveQuery } from "../../shared/hooks/useLiveQuery";
import { queryCustomsImports } from "./customs-api";
import type { CustomsImportJob } from "./customs-types";

/** 持续读取服务器作业；上传被接受与真正完成是两个不同状态。 */
export function useCustomsImports(onCompleted: () => void, enabled = true) {
  const [jobs, setJobs] = useState<CustomsImportJob[]>([]);
  const [error, setError] = useState("");
  const [refresh, setRefresh] = useState(0);
  const known = useRef(new Map<string, CustomsImportJob["status"]>());
  const live = useLiveQuery({
    paused: !enabled,
    queryKey: String(refresh),
    interval: jobs.some((job) => job.status === "pending" || job.status === "running") ? 2000 : 15000,
    read: (signal) => queryCustomsImports(signal),
    receive: ({ items }) => {
      // 首次发现历史完成作业无需再触发第二轮列表请求。
      const finished = items.some(
        (job) =>
          job.status === "completed" &&
          known.current.has(job.id) &&
          known.current.get(job.id) !== "completed",
      );
      items.forEach((job) => known.current.set(job.id, job.status));
      setJobs(items);
      setError("");
      if (finished) onCompleted();
    },
    fail: (reason) => setError(reason instanceof Error ? reason.message : "导入进度读取失败，请刷新核实"),
  });

  function queued(job: CustomsImportJob) {
    known.current.set(job.id, job.status);
    setJobs((current) => [job, ...current.filter((item) => item.id !== job.id)]);
    setRefresh((value) => value + 1);
  }
  return { jobs, error: live.error || error, queued };
}
