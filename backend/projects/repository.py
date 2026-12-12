from sqlalchemy import column, select, table
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Connection, MappingResult, RowMapping

projects = table(
    "projects",
    column("id"),
    column("owner"),
    column("name"),
    column("ssh_url"),
    column("clone_path"),
    column("created_at"),
    schema="public",
)


def list_projects(connection: Connection) -> MappingResult:
    statement = select(projects).order_by(projects.c.owner, projects.c.name)
    return connection.execute(statement).mappings()


def find_project(connection: Connection, project_id: int) -> RowMapping | None:
    statement = select(projects).where(projects.c.id == project_id)
    return connection.execute(statement).mappings().one_or_none()


def find_by_ssh_url(connection: Connection, ssh_url: str) -> RowMapping | None:
    statement = select(projects).where(projects.c.ssh_url == ssh_url)
    return connection.execute(statement).mappings().one_or_none()


def insert_project(
    connection: Connection, *, owner: str, name: str, ssh_url: str, clone_path: str,
) -> RowMapping | None:
    statement = (
        insert(projects)
        .values(owner=owner, name=name, ssh_url=ssh_url, clone_path=clone_path)
        .on_conflict_do_nothing(index_elements=[projects.c.ssh_url])
        .returning(*projects.c)
    )
    return connection.execute(statement).mappings().one_or_none()
