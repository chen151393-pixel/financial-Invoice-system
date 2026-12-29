"""页面关闭后继续消费；同一物流环境串行推进，进程重启从持久页检查点继续。"""

from backend.core.scheduled_worker import ScheduledWorker


class LogisticsWorker(ScheduledWorker):
    lock_prefix, thread_name, log_name = "logistics-worker", "logistics-sync", "logistics_worker"

    def __init__(self, plans, jobs):
        super().__init__(jobs.engine)
        self.plans, self.jobs = plans, jobs

    def _consume(self):
        self.plans.tick()
        for _ in range(10):
            if self.stopping.is_set() or not self.jobs.step():
                return
