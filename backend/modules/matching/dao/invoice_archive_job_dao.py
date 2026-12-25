"""归档队列按发票唯一，消费结果只更新相同轮次的任务。"""

from sqlalchemy import insert, select, update

from ..entity import archive_jobs as jobs


def enqueue(connection, invoice_id, values, now):
    current = connection.scalar(select(jobs.c.id).where(jobs.c.invoice_id == invoice_id).with_for_update())
    if current is None:
        statement = insert(jobs).values(invoice_id=invoice_id, revision=1, created_at=now)
    else:
        statement = update(jobs).where(jobs.c.id == current).values(revision=jobs.c.revision + 1)
    connection.execute(statement.values(updated_at=now, **values))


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
