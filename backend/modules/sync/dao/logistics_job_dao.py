"""物流作业和分页的持久读取、加锁及写入；事务由 Service 管理。"""

from sqlalchemy import func, insert, select, update

from ..entity.logistics_job import logistics_jobs as jobs
from ..entity.logistics_job import logistics_pages as pages


def get(connection, scope, request_id, lock=False):
    query = select(jobs).where(jobs.c.scope_key == scope, jobs.c.request_id == request_id)
    return connection.execute(query.with_for_update() if lock else query).mappings().first()


def active(connection, scope):
    return (
        connection.execute(
            select(jobs)
            .where(jobs.c.scope_key == scope, jobs.c.phase.in_(("queued", "running")))
            .order_by(jobs.c.id)
            .limit(1)
        )
        .mappings()
        .first()
    )


def create(connection, values):
    return connection.execute(insert(jobs).values(**values)).inserted_primary_key[0]


def change(connection, job_id, values):
    connection.execute(update(jobs).where(jobs.c.id == job_id).values(**values))


def save_page(connection, values):
    connection.execute(insert(pages).values(**values))


def cursor_seen(connection, job_id, digest):
    return (
        connection.execute(
            select(pages.c.id).where(pages.c.job_id == job_id, pages.c.cursor_sha256 == digest)
        ).first()
        is not None
    )


def payloads(connection, job_id):
    # 逐页读取，避免一次性将整轮商品明细加载到内存。
    count = connection.execute(
        select(func.count()).select_from(pages).where(pages.c.job_id == job_id)
    ).scalar_one()
    for page_no in range(count):
        yield connection.execute(
            select(pages.c.payload).where(pages.c.job_id == job_id, pages.c.page_no == page_no)
        ).scalar_one()


def selected_payloads(connection, job_id, page_numbers):
    query = select(pages.c.page_no, pages.c.payload).where(
        pages.c.job_id == job_id, pages.c.page_no.in_(page_numbers)
    )
    with connection.execute(query.execution_options(yield_per=1)) as result:
        yield from result


def listing(connection, scope, page, size):
    where = jobs.c.scope_key == scope
    total = connection.execute(select(func.count()).select_from(jobs).where(where)).scalar_one()
    rows = (
        connection.execute(
            select(jobs).where(where).order_by(jobs.c.id.desc()).offset((page - 1) * size).limit(size)
        )
        .mappings()
        .all()
    )
    return rows, total


def since(connection, start, scope):
    query = select(jobs.c.phase, jobs.c.created_at).where(jobs.c.created_at >= start)
    if scope is not None:
        query = query.where(jobs.c.scope_key == scope)
    return connection.execute(query).mappings().all()
