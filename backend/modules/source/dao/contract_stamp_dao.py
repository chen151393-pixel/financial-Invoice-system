"""采购合同印章配置读写。"""

from sqlalchemy import insert, select, update

from ..entity import contract_stamps as stamps


def listing(connection):
    return list(
        connection.execute(
            select(stamps.c.title, stamps.c.revision, stamps.c.updated_at).order_by(stamps.c.title)
        ).mappings()
    )


def by_titles(connection, titles):
    if not titles:
        return {}
    found = connection.execute(select(stamps.c.title, stamps.c.content).where(stamps.c.title.in_(titles)))
    return dict(found.tuples().all())


def revision(connection, title):
    return connection.scalar(select(stamps.c.revision).where(stamps.c.title == title).with_for_update())


def save(connection, title, current, content, actor, now):
    values = {"content": content, "revision": current + 1, "updated_by": actor, "updated_at": now}
    if current:
        connection.execute(update(stamps).where(stamps.c.title == title).values(**values))
    else:
        connection.execute(insert(stamps).values(title=title, **values))
