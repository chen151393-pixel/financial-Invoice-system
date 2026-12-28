"""归档队列按发票唯一，消费结果只更新相同轮次的任务。"""

from sqlalchemy import func, insert, select, update

from ..entity import archive_jobs as jobs


def enqueue(connection, invoice_id, values, now):
    current = connection.scalar(select(jobs.c.id).where(jobs.c.invoice_id == invoice_id).with_for_update())
    if current is None:
        statement = insert(jobs).values(invoice_id=invoice_id, revision=1, created_at=now)
    else:
        statement = update(jobs).where(jobs.c.id == current).values(revision=jobs.c.revision + 1)
    connection.execute(statement.values(updated_at=now, **values))


def get(connection, job_id, *, lock=False):
    query = select(jobs).where(jobs.c.id == job_id)
    if lock:
        query = query.with_for_update()
    row = connection.execute(query).mappings().first()
    return dict(row) if row else None


def restart(connection, job_id, version_id, reason, now):
    """重新开始一轮：递增轮次，使仍在执行的旧结果不能写回。"""
    connection.execute(
        update(jobs)
        .where(jobs.c.id == job_id)
        .values(version_id=version_id, reason=reason, updated_at=now, **_fresh(now))
    )


def restart_failed(connection, invoice_id, now):
    connection.execute(
        update(jobs)
        .where(jobs.c.invoice_id == invoice_id, jobs.c.status == "failed")
        .values(reason="已人工上传，等待核对归档记录", updated_at=now, **_fresh(now))
    )


def _fresh(now):
    return {
        "revision": jobs.c.revision + 1,
        "status": "pending",
        "attempts": 0,
        "next_attempt_at": now,
    }


# 与 invoice_archive_policy.archive_state 对应的查询条件；已归档和已跳过的任务不在处理列表展示。
STATES = {
    "failed": (jobs.c.status == "failed",),
    "retrying": (jobs.c.status == "pending", jobs.c.attempts > 0),
    "waiting": (jobs.c.status == "pending", jobs.c.attempts == 0),
}


def count_states(connection):
    return {
        state: connection.scalar(select(func.count()).select_from(jobs).where(*conditions))
        for state, conditions in STATES.items()
    }


def page(connection, state, page, page_size):
    query = (
        select(jobs)
        .where(*STATES[state])
        .order_by(jobs.c.updated_at.desc(), jobs.c.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return [dict(row) for row in connection.execute(query).mappings()]


def due(connection, now):
    query = (
        select(jobs)
        .where(jobs.c.status == "pending", jobs.c.next_attempt_at <= now)
        .order_by(jobs.c.next_attempt_at, jobs.c.id)
        .limit(10)
    )
    return [dict(row) for row in connection.execute(query).mappings()]


def _same(job):
    return (
        jobs.c.id == job["id"],
        jobs.c.revision == job["revision"],
        jobs.c.status == "pending",
        jobs.c.attempts == job["attempts"],
    )


def current(connection, job):
    return connection.scalar(select(jobs.c.id).where(*_same(job))) is not None


def finish(connection, job, values, now):
    connection.execute(update(jobs).where(*_same(job)).values(updated_at=now, **values))
