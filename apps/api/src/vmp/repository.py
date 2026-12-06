"""A project's repository: its address, its read-only copy and the fetch (ADR-0017)."""

from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from vmp import models as m
from vmp.clients.repository import GitError, check_branch, parse_github_url, remove_tree
from vmp.db import get_engine, session_scope
from vmp.jobs import queue
from vmp.notifications import notify_project, resolve
from vmp.services import get_services
from vmp.video import workspace as ws

JOB = "fetch_repository"


class RepositoryError(Exception):
    pass


def notice_key(project_id: UUID) -> str:
    return f"repository:{project_id}"


def _jobs(db: Session, project_id: UUID, *statuses: str) -> bool:
    job = db.scalar(
        select(m.Job.id)
        .where(
            m.Job.kind == JOB,
            m.Job.status.in_(statuses),
            m.Job.payload["project_id"].astext == str(project_id),
        )
        .limit(1)
    )
    return job is not None


def state(db: Session, project: m.Project) -> str:
    """none, fetching, fetched, failed or never (an address that was not fetched yet)."""
    if not project.repo_url:
        return "none"
    if _jobs(db, project.id, "queued", "running"):
        return "fetching"
    if project.repo_error:
        return "failed"
    return "fetched" if project.repo_commit else "never"


def request_fetch(db: Session, project: m.Project) -> None:
    """Queue a fetch, unless one is already waiting. One that runs does not count: the new
    one waits its turn, so a change made meanwhile is not missed."""
    if not project.repo_url:
        raise RepositoryError("The project has no repository")
    if not _jobs(db, project.id, "queued"):
        queue.enqueue(db, JOB, {"project_id": str(project.id)})


def _forget_copy(db: Session, project: m.Project) -> None:
    remove_tree(ws.project_repo_dir(project.id))
    project.repo_commit = ""
    project.repo_fetched_at = None
    project.repo_error = ""
    resolve(db, project.workspace_id, notice_key(project.id))


def set_repository(db: Session, project: m.Project, url: str, branch: str) -> None:
    """Set, change or remove the project's repository. Raises ValueError for a bad address."""
    url, branch = url.strip(), branch.strip()
    # Wait for a fetch that is recording its result, so that it cannot write over this.
    db.refresh(project, with_for_update=True)
    if not url:
        if project.repo_url or project.repo_branch:
            project.repo_url = project.repo_branch = ""
            _forget_copy(db, project)
        return
    normal = f"https://github.com/{parse_github_url(url)}"
    branch = check_branch(branch)
    if not get_services().repository.configured:
        raise ValueError(
            "Reading a repository needs a GitHub token: set GITHUB_TOKEN (a fine-grained "
            "token with read-only access to the repositories' contents)"
        )
    if (normal, branch) == (project.repo_url, project.repo_branch):
        return
    project.repo_url, project.repo_branch = normal, branch
    # Another repository or branch: the old copy must not be read as if it were the new one.
    _forget_copy(db, project)
    db.flush()
    request_fetch(db, project)


def delete_copy(project_id: UUID) -> None:
    remove_tree(ws.project_repo_dir(project_id))


@contextmanager
def _one_at_a_time(project_id: UUID) -> Iterator[None]:
    """Two fetches of one project never run together; the second waits for the first."""
    # Held by a transaction of its own, so it is given back however the fetch ends.
    with get_engine().connect() as connection, connection.begin():
        connection.execute(
            text("select pg_advisory_xact_lock(hashtext(:key))"),
            {"key": f"repository:{project_id}"},
        )
        yield


def fetch(project_id: UUID) -> None:
    """Refresh the project's copy. A failure is recorded and reported, not raised: fetching
    again straight away would fail the same way."""
    with _one_at_a_time(project_id):
        with session_scope() as db:
            project = db.get(m.Project, project_id)
            if project is None or not project.repo_url:
                delete_copy(project_id)
                return
            url, branch = project.repo_url, project.repo_branch
        error, commit = "", ""
        try:
            commit = get_services().repository.fetch(
                parse_github_url(url), branch, ws.project_repo_dir(project_id)
            )
        except (GitError, ValueError, OSError) as exc:
            error = str(exc) or type(exc).__name__
        with session_scope() as db:
            # Locked, so an address being changed right now is either seen here or waits.
            project = db.get(m.Project, project_id, with_for_update=True)
            if project is None or (project.repo_url, project.repo_branch) != (url, branch):
                # Changed or removed while fetching: this copy belongs to nothing.
                delete_copy(project_id)
                return
            if error:
                project.repo_error = error
                notify_project(
                    db,
                    project_id,
                    kind="repository_fetch_failed",
                    severity="warning",
                    title=f"{project.name}: the repository could not be fetched",
                    body=f"{url}{' (branch ' + branch + ')' if branch else ''}: {error} "
                    "The agents keep reading the previous copy. It is tried again tomorrow, "
                    "or when you press Fetch on the project page.",
                    link=f"/projects/{project_id}",
                    dedupe_key=notice_key(project_id),
                )
                return
            project.repo_commit = commit
            project.repo_fetched_at = m.now()
            project.repo_error = ""
            resolve(db, project.workspace_id, notice_key(project_id))
