"""Spec 007: a read-only copy of the app's repository in each project."""

import subprocess
from pathlib import Path

import pytest

from vmp.clients.repository import GitClient, GitError, parse_github_url

TOKEN = "ghp_test_token_never_written_anywhere"


def git(folder: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", *args],
        cwd=folder,
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


class Remote:
    """A local repository that stands in for one on GitHub."""

    def __init__(self, base: Path, name: str = "acme/app") -> None:
        self.base = base
        self.name = name
        self.folder = base / f"{name}.git"
        self.folder.mkdir(parents=True)
        git(self.folder, "init", "-q", "-b", "main")
        self.commit({"README.md": "# The app\n", "web/logo.png": "png-bytes"})

    def commit(self, files: dict[str, str | None], branch: str = "main") -> str:
        current = git(self.folder, "symbolic-ref", "--short", "HEAD")
        if current != branch:
            exists = git(self.folder, "branch", "--list", branch)
            git(self.folder, "checkout", "-q", *([] if exists else ["-b"]), branch)
        for name, content in files.items():
            path = self.folder / name
            if content is None:
                path.unlink()
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding="utf-8")
        git(self.folder, "add", "-A")
        git(self.folder, "commit", "-q", "-m", "change")
        commit = git(self.folder, "rev-parse", "HEAD")
        if branch != "main":
            git(self.folder, "checkout", "-q", "main")
        return commit

    @property
    def url(self) -> str:
        return f"https://github.com/{self.name}"


@pytest.fixture
def remote(tmp_path) -> Remote:
    return Remote(tmp_path / "remotes")


@pytest.fixture
def git_client(tmp_path) -> GitClient:
    return GitClient(TOKEN, base_url=(tmp_path / "remotes").as_uri())


def files_in(folder: Path) -> dict[str, str]:
    return {
        p.relative_to(folder).as_posix(): p.read_text(encoding="utf-8")
        for p in folder.rglob("*")
        if p.is_file()
    }


# --- the address ------------------------------------------------------------------------


@pytest.mark.parametrize(
    "address",
    [
        "https://github.com/acme/app",
        "https://github.com/acme/app.git",
        "https://github.com/acme/app/",
        "http://github.com/acme/app",
        "github.com/acme/app",
        "git@github.com:acme/app.git",
        "  https://github.com/acme/app/tree/main/web  ",
    ],
)
def test_a_github_address_is_understood_in_its_usual_forms(address):
    assert parse_github_url(address) == "acme/app"


@pytest.mark.parametrize(
    "address",
    [
        "https://gitlab.com/acme/app",
        "https://github.com/acme",
        "https://github.com/",
        "acme/app",
        "https://github.com.evil.example/acme/app",
        "https://github.com/acme/app;rm -rf",
        "file:///etc/passwd",
        "https://github.com/acme/..",
    ],
)
def test_an_address_that_is_not_a_github_repository_is_refused(address):
    with pytest.raises(ValueError):
        parse_github_url(address)


# --- the fetch --------------------------------------------------------------------------


def test_a_fetch_brings_the_files_of_the_latest_commit(remote, git_client, tmp_path):
    target = tmp_path / "project" / "repo"

    commit = git_client.fetch("acme/app", "", target)

    assert commit == git(remote.folder, "rev-parse", "HEAD")
    assert files_in(target) == {"README.md": "# The app\n", "web/logo.png": "png-bytes"}


def test_a_second_fetch_brings_new_files_and_removes_deleted_ones(remote, git_client, tmp_path):
    target = tmp_path / "project" / "repo"
    git_client.fetch("acme/app", "", target)
    newer = remote.commit({"README.md": None, "docs/pricing.md": "Free"})

    commit = git_client.fetch("acme/app", "", target)

    assert commit == newer
    assert files_in(target) == {"web/logo.png": "png-bytes", "docs/pricing.md": "Free"}


def test_a_named_branch_is_fetched(remote, git_client, tmp_path):
    target = tmp_path / "project" / "repo"
    commit = remote.commit({"beta.txt": "beta"}, branch="beta")

    assert git_client.fetch("acme/app", "beta", target) == commit
    assert "beta.txt" in files_in(target)
    assert not (remote.folder / "beta.txt").exists()  # main, the default, does not have it


def test_a_failed_fetch_says_why_and_leaves_the_previous_copy(remote, git_client, tmp_path):
    target = tmp_path / "project" / "repo"
    git_client.fetch("acme/app", "", target)
    before = files_in(target)

    with pytest.raises(GitError) as missing_branch:
        git_client.fetch("acme/app", "no-such-branch", target)
    with pytest.raises(GitError) as missing_repo:
        git_client.fetch("acme/nothing", "", target)

    assert "no-such-branch" in str(missing_branch.value)
    assert str(missing_repo.value)
    assert TOKEN not in str(missing_branch.value) + str(missing_repo.value)
    assert files_in(target) == before
    assert [p.name for p in target.parent.iterdir()] == ["repo"]


def test_the_token_is_in_no_file_after_a_fetch(remote, git_client, tmp_path):
    project = tmp_path / "project"

    git_client.fetch("acme/app", "", project / "repo")

    for path in project.rglob("*"):
        if path.is_file():
            assert TOKEN.encode() not in path.read_bytes(), path
    assert not (project / "repo" / ".git").exists()


def test_leftovers_of_a_fetch_that_was_cut_off_do_not_get_in_the_way(remote, git_client, tmp_path):
    target = tmp_path / "project" / "repo"
    git_client.fetch("acme/app", "", target)
    (target.parent / "repo.new").mkdir()
    (target.parent / "repo.new" / "half").write_text("x")

    git_client.fetch("acme/app", "", target)

    assert files_in(target) == {"README.md": "# The app\n", "web/logo.png": "png-bytes"}
    assert [p.name for p in target.parent.iterdir()] == ["repo"]


def test_a_client_without_a_token_is_not_configured():
    assert GitClient("").configured is False
    assert GitClient("x").configured is True


# --- the project's repository -----------------------------------------------------------

from datetime import UTC, datetime, timedelta  # noqa: E402

from tests.test_handlers import run_jobs  # noqa: E402
from vmp import models as m  # noqa: E402
from vmp.video import workspace as ws  # noqa: E402


@pytest.fixture
def github(services, git_client, remote):
    """The services with a GitHub that is the local remote."""
    services.repository = git_client
    return remote


def fetch_jobs(db, *statuses):
    query = db.query(m.Job).filter_by(kind="fetch_repository")
    if statuses:
        query = query.filter(m.Job.status.in_(statuses))
    return query.count()


def save(client, project, **values):
    return client.patch(f"/api/projects/{project.id}", json=values)


def test_saving_an_address_queues_one_fetch(client, db, project, github):
    response = save(client, project, repo_url="git@github.com:acme/app.git")

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["repo_url"] == "https://github.com/acme/app"
    assert body["repo_branch"] == ""
    assert body["repo_state"] == "fetching"
    assert fetch_jobs(db) == 1

    again = save(client, project, repo_url="https://github.com/acme/app")
    assert again.status_code == 200
    assert fetch_jobs(db) == 1


def test_a_project_without_a_repository_says_so(client, project, services):
    body = client.get(f"/api/projects/{project.id}").json()
    assert (body["repo_url"], body["repo_state"], body["repo_commit"]) == ("", "none", "")
    assert body["repo_fetched_at"] is None


def test_a_project_can_be_created_with_its_repository(client, db, github):
    response = client.post(
        "/api/projects", json={"name": "New", "repo_url": github.url, "repo_branch": "main"}
    )
    assert response.status_code == 201, response.text
    assert response.json()["repo_state"] == "fetching"
    assert response.json()["repo_branch"] == "main"
    assert fetch_jobs(db) == 1


@pytest.mark.parametrize(
    "values",
    [{"repo_url": "https://gitlab.com/acme/app"}, {"repo_url": "x", "repo_branch": "main"}],
)
def test_an_address_that_is_not_github_is_refused_by_the_project(
    client, db, project, github, values
):
    response = save(client, project, **values)

    assert response.status_code == 422
    assert "GitHub" in response.text
    db.refresh(project)
    assert project.repo_url == "" and fetch_jobs(db) == 0


def test_a_strange_branch_name_is_refused(client, db, project, github):
    response = save(client, project, repo_url=github.url, repo_branch="--upload-pack=x")
    assert response.status_code == 422
    assert "branch" in response.text
    assert fetch_jobs(db) == 0


def test_without_a_token_saving_an_address_is_refused(client, db, project, services):
    response = save(client, project, repo_url="https://github.com/acme/app")

    assert response.status_code == 422
    assert "GITHUB_TOKEN" in response.text
    db.refresh(project)
    assert project.repo_url == "" and fetch_jobs(db) == 0


def test_the_fetch_job_fills_the_projects_folder(client, db, project, github):
    save(client, project, repo_url=github.url)

    run_jobs()

    db.refresh(project)
    assert files_in(ws.project_repo_dir(project.id)) == {
        "README.md": "# The app\n",
        "web/logo.png": "png-bytes",
    }
    assert project.repo_commit == git(github.folder, "rev-parse", "HEAD")
    assert project.repo_fetched_at is not None and project.repo_error == ""
    body = client.get(f"/api/projects/{project.id}").json()
    assert body["repo_state"] == "fetched"
    assert body["repo_commit"] == project.repo_commit


def test_the_button_fetches_again(client, db, project, github):
    save(client, project, repo_url=github.url)
    run_jobs()
    newer = github.commit({"README.md": None, "new.txt": "new"})

    response = client.post(f"/api/projects/{project.id}/repository/fetch")
    assert response.status_code == 200, response.text
    assert response.json()["repo_state"] == "fetching"
    pressed_twice = client.post(f"/api/projects/{project.id}/repository/fetch")
    assert pressed_twice.status_code == 200
    assert fetch_jobs(db, "queued") == 1
    run_jobs()

    db.refresh(project)
    assert project.repo_commit == newer
    assert set(files_in(ws.project_repo_dir(project.id))) == {"web/logo.png", "new.txt"}


def test_a_fetch_requested_while_one_runs_waits_its_turn(client, db, project, github):
    save(client, project, repo_url=github.url)
    job = db.query(m.Job).filter_by(kind="fetch_repository").one()
    job.status = "running"
    db.commit()

    client.post(f"/api/projects/{project.id}/repository/fetch")

    assert fetch_jobs(db, "queued") == 1 and fetch_jobs(db, "running") == 1


def test_the_button_needs_a_repository(client, project, github):
    response = client.post(f"/api/projects/{project.id}/repository/fetch")
    assert response.status_code == 409


def test_the_daily_tick_fetches_every_repository_once_a_day(client, db, project, github):
    from vmp.jobs import scheduler

    other = m.Project(workspace_id=project.workspace_id, name="No repository")
    db.add(other)
    db.commit()
    save(client, project, repo_url=github.url)
    run_jobs()
    assert fetch_jobs(db) == 1

    start = datetime(2026, 12, 7, 9, 0, tzinfo=UTC)
    for hours in (0, 1, 5):
        scheduler.tick(db, start + timedelta(hours=hours))
    db.commit()
    assert fetch_jobs(db) == 2
    scheduler.tick(db, start + timedelta(days=1))
    db.commit()

    assert fetch_jobs(db) == 3
    payloads = {j.payload["project_id"] for j in db.query(m.Job).filter_by(kind="fetch_repository")}
    assert payloads == {str(project.id)}


def test_a_failed_fetch_is_reported_and_the_next_good_one_clears_it(client, db, project, github):
    github.commit({"beta.txt": "beta"}, branch="beta")
    save(client, project, repo_url=github.url, repo_branch="beta")
    run_jobs()
    before = files_in(ws.project_repo_dir(project.id))
    git(github.folder, "branch", "-m", "beta", "gamma")

    client.post(f"/api/projects/{project.id}/repository/fetch")
    run_jobs()

    db.refresh(project)
    assert "beta" in project.repo_error
    assert files_in(ws.project_repo_dir(project.id)) == before
    body = client.get(f"/api/projects/{project.id}").json()
    assert body["repo_state"] == "failed" and body["repo_error"] == project.repo_error
    notices = db.query(m.Notification).filter_by(kind="repository_fetch_failed").all()
    assert len(notices) == 1
    assert notices[0].severity == "warning" and notices[0].resolved_at is None
    assert notices[0].project_id == project.id
    # Not tried again by itself: the job is finished, not waiting for a retry.
    assert fetch_jobs(db, "queued", "running") == 0

    git(github.folder, "branch", "-m", "gamma", "beta")
    client.post(f"/api/projects/{project.id}/repository/fetch")
    run_jobs()

    db.expire_all()
    assert project.repo_error == ""
    assert db.query(m.Notification).filter_by(kind="repository_fetch_failed").one().resolved_at
    assert client.get(f"/api/projects/{project.id}").json()["repo_state"] == "fetched"


def test_removing_the_address_deletes_the_copy(client, db, project, github):
    save(client, project, repo_url=github.url)
    run_jobs()
    assert ws.project_repo_dir(project.id).is_dir()

    response = save(client, project, repo_url="")

    assert response.status_code == 200
    body = response.json()
    assert (body["repo_url"], body["repo_state"], body["repo_commit"]) == ("", "none", "")
    assert body["repo_fetched_at"] is None
    assert not ws.project_repo_dir(project.id).exists()


def test_another_repository_replaces_the_copy(client, db, project, github, tmp_path):
    second = Remote(tmp_path / "remotes", "acme/other")
    second.commit({"README.md": None, "other.txt": "other"})
    save(client, project, repo_url=github.url)
    run_jobs()

    response = save(client, project, repo_url=second.url)

    assert response.json()["repo_commit"] == ""
    assert not ws.project_repo_dir(project.id).exists()
    run_jobs()
    assert set(files_in(ws.project_repo_dir(project.id))) == {"web/logo.png", "other.txt"}


def test_a_fetch_for_a_project_that_dropped_its_repository_does_nothing(
    client, db, project, github
):
    save(client, project, repo_url=github.url)
    db.refresh(project)
    project.repo_url = ""
    db.commit()

    run_jobs()

    assert not ws.project_repo_dir(project.id).exists()
    assert db.query(m.Notification).count() == 0


def test_deleting_a_project_removes_its_copy(client, db, project, github):
    save(client, project, repo_url=github.url)
    run_jobs()
    folder = ws.project_repo_dir(project.id)
    assert folder.is_dir()

    assert client.delete(f"/api/projects/{project.id}").status_code == 204

    assert not folder.exists()


# --- the agents and the copy ------------------------------------------------------------

from vmp.agents.roles import ROLES, Scope, build_request  # noqa: E402
from vmp.agents.runner import check_tool_path, run_tool  # noqa: E402

COMMIT = "0123456789abcdef0123456789abcdef01234567"


def give_copy(db, project, files=None):
    """A fetched copy, as the fetch job leaves it."""
    folder = ws.project_repo_dir(project.id)
    for name, content in (files or {"README.md": "# The app", "web/logo.png": "png"}).items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(content, encoding="utf-8")
    project.repo_url = "https://github.com/acme/app"
    project.repo_commit = COMMIT
    project.repo_fetched_at = m.now()
    db.commit()
    return folder


def scope_for(role, project, profile, fmt):
    level = ROLES[role].level
    if level == "project":
        return Scope(project.id)
    if level == "profile":
        return Scope(project.id, profile.id)
    return Scope(project.id, profile.id, fmt.id)


def allowed(request, tool, **tool_input):
    return check_tool_path(
        tool, tool_input, request.allowed_roots, request.cwd, request.read_only_roots
    )


def test_the_roles_are_the_ones_these_tests_cover():
    assert set(ROLES) == {
        "intake", "competitor", "format_research", "analytics", "hook_research", "video"
    }  # fmt: skip


@pytest.mark.parametrize("role", sorted(ROLES))
def test_every_agent_is_told_about_the_copy_and_can_read_it(
    role, db, project, profile, fmt, services
):
    folder = give_copy(db, project)

    request = build_request(db, role, scope_for(role, project, profile, fmt), "hi")

    assert str(folder) in request.system_prompt
    assert COMMIT[:7] in request.system_prompt
    assert {"Read", "Glob", "Grep"} <= set(request.builtin_tools)
    assert allowed(request, "Read", file_path=str(folder / "README.md")) is None
    assert allowed(request, "Glob", pattern="**/*.png", path=str(folder)) is None
    assert allowed(request, "Grep", pattern="app", path=str(folder / "web")) is None


@pytest.mark.parametrize("role", sorted(ROLES))
@pytest.mark.parametrize("tool", ["Write", "Edit", "NotebookEdit"])
def test_no_agent_can_change_the_copy(role, tool, db, project, profile, fmt, services):
    folder = give_copy(db, project)
    request = build_request(db, role, scope_for(role, project, profile, fmt), "hi")

    for target in (folder / "README.md", folder / "new.txt", folder):
        reason = allowed(request, tool, file_path=str(target), notebook_path=str(target))
        assert reason is not None and "read-only" in reason


@pytest.mark.parametrize("role", sorted(ROLES))
def test_an_agent_without_a_copy_hears_nothing_about_a_repository(
    role, db, project, profile, fmt, services
):
    project.repo_url = "https://github.com/acme/app"  # named, but not fetched yet
    db.commit()

    request = build_request(db, role, scope_for(role, project, profile, fmt), "hi")

    assert "repository" not in request.system_prompt.lower()
    assert request.read_only_roots == []
    assert "copy_repo_file" not in [t.name for t in request.tools]
    reason = allowed(request, "Read", file_path=str(ws.project_repo_dir(project.id) / "x"))
    assert reason is not None


@pytest.mark.parametrize("role", sorted(ROLES))
def test_an_agent_cannot_read_another_projects_copy(role, db, project, profile, fmt, services):
    give_copy(db, project)
    other = m.Project(workspace_id=project.workspace_id, name="Other app")
    db.add(other)
    db.commit()
    theirs = give_copy(db, other, {"secret.md": "theirs"})

    request = build_request(db, role, scope_for(role, project, profile, fmt), "hi")

    assert str(theirs) not in request.system_prompt
    assert allowed(request, "Read", file_path=str(theirs / "secret.md")) is not None
    assert allowed(request, "Glob", pattern="*", path=str(theirs)) is not None
    is_error, text = await_tool(request, {"source": str(theirs / "secret.md"), "target": "s.md"})
    assert is_error is True, text


def await_tool(request, args):
    import anyio

    return anyio.run(run_tool, request, "copy_repo_file", args)


@pytest.mark.parametrize("role", sorted(ROLES))
def test_an_agent_copies_a_file_into_its_own_folder(role, db, project, profile, fmt, services):
    folder = give_copy(db, project)
    request = build_request(db, role, scope_for(role, project, profile, fmt), "hi")
    assert request.cwd is not None

    is_error, text = await_tool(request, {"source": "web/logo.png", "target": "brand/logo.png"})

    assert is_error is False, text
    copied = request.cwd / "brand" / "logo.png"
    assert copied.read_text(encoding="utf-8") == "png"
    assert "brand/logo.png" in text
    assert (folder / "web" / "logo.png").is_file()  # copied, not moved
    assert allowed(request, "Read", file_path=str(copied)) is None


@pytest.mark.parametrize(
    "args, word",
    [
        ({"source": "../assets/x.png", "target": "x.png"}, "repository"),
        ({"source": "web/../../x.png", "target": "x.png"}, "repository"),
        ({"source": "nothing.png", "target": "x.png"}, "no file"),
        ({"source": "web", "target": "x"}, "no file"),
        ({"source": "web/logo.png", "target": "../x.png"}, "own folder"),
        ({"source": "web/logo.png", "target": "a/../../x.png"}, "own folder"),
        ({"source": "web/logo.png", "target": ""}, "target"),
    ],
)
def test_the_copy_tool_stays_inside_the_copy_and_the_agents_folder(
    args, word, db, project, services, tmp_path
):
    give_copy(db, project)
    request = build_request(db, "competitor", Scope(project.id), "hi")
    assert request.cwd is not None
    before = sorted(p.as_posix() for p in ws.project_dir(project.id).rglob("*"))

    is_error, text = await_tool(request, args)

    assert is_error is True
    assert word in text
    assert sorted(p.as_posix() for p in ws.project_dir(project.id).rglob("*")) == before


def test_the_copy_tool_refuses_absolute_paths_outside(db, project, services, tmp_path):
    give_copy(db, project)
    outside = tmp_path / "outside.txt"
    outside.write_text("x")
    request = build_request(db, "competitor", Scope(project.id), "hi")

    from_outside = await_tool(request, {"source": str(outside), "target": "x.txt"})
    to_outside = await_tool(
        request, {"source": "README.md", "target": str(tmp_path / "written.txt")}
    )

    assert from_outside[0] is True and to_outside[0] is True
    assert not (tmp_path / "written.txt").exists()


def test_the_copy_tool_does_not_write_into_the_copy(db, project, services):
    folder = give_copy(db, project)
    request = build_request(db, "competitor", Scope(project.id), "hi")

    is_error, _ = await_tool(
        request, {"source": "README.md", "target": str(folder / "README-2.md")}
    )

    assert is_error is True
    assert not (folder / "README-2.md").exists()


# --- found in review --------------------------------------------------------------------


def test_a_copy_set_aside_by_a_fetch_that_was_cut_off_is_put_back(remote, git_client, tmp_path):
    target = tmp_path / "project" / "repo"
    git_client.fetch("acme/app", "", target)
    before = files_in(target)
    target.rename(target.with_name("repo.old"))  # the worker died between the two renames

    with pytest.raises(GitError):
        git_client.fetch("acme/nothing", "", target)

    assert files_in(target) == before
    assert [p.name for p in target.parent.iterdir()] == ["repo"]


def test_a_link_in_the_repository_does_not_become_a_link_on_disk(remote, git_client, tmp_path):
    outside = tmp_path / "outside.txt"
    outside.write_text("not part of the repository")
    blob = (
        subprocess.run(
            ["git", "hash-object", "-w", "--stdin"],
            cwd=remote.folder,
            input=str(outside).encode(),
            capture_output=True,
            check=True,
        )
        .stdout.decode()
        .strip()
    )
    git(remote.folder, "update-index", "--add", "--cacheinfo", f"120000,{blob},link.txt")
    git(remote.folder, "commit", "-q", "-m", "a link")
    target = tmp_path / "project" / "repo"

    git_client.fetch("acme/app", "", target)

    link = target / "link.txt"
    assert link.exists() and not link.is_symlink()
    assert link.read_text() != "not part of the repository"


def test_git_gets_the_token_for_github_only_and_none_of_the_other_secrets(monkeypatch):
    import base64

    monkeypatch.setenv("UPLOAD_POST_API_KEY", "another-secret")
    monkeypatch.setenv("GIT_TRACE", "1")
    client = GitClient(TOKEN)

    env = client._env()

    assert "UPLOAD_POST_API_KEY" not in env and "GIT_TRACE" not in env
    assert "PATH" in env
    assert env["GIT_CONFIG_KEY_0"] == "http.https://github.com/.extraHeader"
    encoded = base64.b64encode(f"x-access-token:{TOKEN}".encode()).decode()
    assert encoded in env["GIT_CONFIG_VALUE_0"]
    message = client._reason(f"fatal: {TOKEN} and Authorization: Basic {encoded} refused")
    assert TOKEN not in message and encoded not in message


def test_two_fetches_of_one_project_do_not_run_together(project):
    import threading

    from vmp import repository

    entered, release = threading.Event(), threading.Event()
    second_in = threading.Event()

    def first():
        with repository._one_at_a_time(project.id):
            entered.set()
            release.wait(10)

    def second():
        with repository._one_at_a_time(project.id):
            second_in.set()

    threads = [threading.Thread(target=first), threading.Thread(target=second)]
    threads[0].start()
    assert entered.wait(10)
    threads[1].start()
    assert not second_in.wait(0.7)  # held back while the first one is inside
    release.set()
    assert second_in.wait(10)
    for thread in threads:
        thread.join(10)


class ChangesMind:
    """A GitHub whose fetch is slow enough for the owner to change the project meanwhile."""

    configured = True

    def __init__(self, inner, meanwhile):
        self.inner, self.meanwhile = inner, meanwhile

    def fetch(self, repository, branch, target):
        commit = self.inner.fetch(repository, branch, target)
        self.meanwhile()
        return commit


@pytest.mark.parametrize("new_address", ["", "https://github.com/acme/other"])
def test_an_address_changed_during_a_fetch_does_not_keep_the_old_copy(
    new_address, client, db, project, github, services, tmp_path
):
    Remote(tmp_path / "remotes", "acme/other").commit({"other.txt": "other"})
    save(client, project, repo_url=github.url)
    real = services.repository
    services.repository = ChangesMind(
        real, lambda: save(client, project, repo_url=new_address).raise_for_status()
    )

    from vmp.jobs import worker

    assert worker.run_once("test") is True  # the fetch of the first address
    services.repository = real

    db.refresh(project)
    assert project.repo_commit == "" and project.repo_fetched_at is None
    assert not ws.project_repo_dir(project.id).exists()
    run_jobs()
    db.refresh(project)
    if new_address:
        assert "other.txt" in files_in(ws.project_repo_dir(project.id))
        assert project.repo_commit
    else:
        assert not ws.project_repo_dir(project.id).exists() and project.repo_commit == ""


def test_what_the_intake_agent_copied_is_still_there_at_the_next_message(db, project, services):
    give_copy(db, project)
    request = build_request(db, "intake", Scope(project.id), "hi")
    is_error, text = await_tool(request, {"source": "web/logo.png", "target": "logo.png"})
    assert is_error is False, text

    again = build_request(db, "intake", Scope(project.id), "and now?")

    assert again.cwd is not None and (again.cwd / "logo.png").is_file()


def video_of(db, project, profile, fmt):
    video = m.Video(project_id=project.id, profile_id=profile.id, format_id=fmt.id)
    db.add(video)
    db.commit()
    return video


def test_the_agents_that_make_the_videos_read_the_copy_too(
    db, project, profile, fmt, services, tmp_path
):
    from vmp.video import agents as video_agents

    folder = give_copy(db, project)
    video = video_of(db, project, profile, fmt)
    work = tmp_path / "video"
    (work / "template").mkdir(parents=True)
    requests = {
        "scriptwriter": video_agents.script_request(db, video, fmt, None, [], {}),
        "video_variation": video_agents.variation_request(db, video, fmt, work),
        "video_fix": video_agents.fix_adapter(work, {})(
            build_request(db, "video", Scope(project.id, profile.id, fmt.id), "Text overflows")
        ),
        "reviewer": video_agents.review_request(db, video, fmt, work, [], {}),
    }

    for role, request in requests.items():
        assert request.role == role
        assert str(folder) in request.system_prompt, role
        assert allowed(request, "Read", file_path=str(folder / "README.md")) is None, role
        assert allowed(request, "Glob", pattern="**/*.png") is None or request.cwd != folder
        assert allowed(request, "Write", file_path=str(folder / "x.txt")) is not None, role
    # The script writer has no folder of its own: it looks around in the copy, nowhere else.
    script = requests["scriptwriter"]
    assert script.cwd == folder and script.allowed_roots == []
    assert "copy_repo_file" not in [t.name for t in script.tools]
    assert allowed(script, "Glob", pattern="**/*.md") is None
    assert allowed(script, "Read", file_path=str(tmp_path / "elsewhere.txt")) is not None
    assert "copy_repo_file" in [t.name for t in requests["video_fix"].tools]


def test_the_video_agents_hear_nothing_without_a_copy(db, project, profile, fmt, services):
    from vmp.video import agents as video_agents

    request = video_agents.script_request(
        db, video_of(db, project, profile, fmt), fmt, None, [], {}
    )

    assert "repository" not in request.system_prompt.lower()
    assert request.cwd is None and request.builtin_tools == []


# --- an agent that looks in the wrong place is shown the right one -----------------------


def test_the_agent_is_told_what_is_at_the_top_of_the_copy(db, project, services):
    give_copy(db, project, {"PRODUCT.md": "x", "docs/brief.md": "x", "web/logo.png": "png"})

    request = build_request(db, "intake", Scope(project.id), "hi")

    brief = request.system_prompt.split("The app's repository:")[1]
    assert "PRODUCT.md, docs/, web/" in brief


def test_a_long_top_level_is_cut_short(db, project, services):
    give_copy(db, project, {f"file{n:03}.md": "x" for n in range(80)})

    request = build_request(db, "intake", Scope(project.id), "hi")

    assert "file000.md" in request.system_prompt
    assert "file079.md" not in request.system_prompt
    assert "and 40 more" in request.system_prompt


@pytest.mark.parametrize("where", ["..", "../other"])
def test_a_search_outside_is_pointed_to_the_copy(where, db, project, services):
    folder = give_copy(db, project)
    request = build_request(db, "intake", Scope(project.id), "hi")
    assert request.cwd is not None

    reason = allowed(request, "Glob", pattern="**/*", path=str(request.cwd / where))

    assert reason is not None
    assert str(folder) in reason


def test_a_refusal_names_no_repository_when_there_is_none(db, project, services):
    request = build_request(db, "intake", Scope(project.id), "hi")
    assert request.cwd is not None

    reason = allowed(request, "Glob", pattern="**/*", path=str(request.cwd / ".."))

    assert reason is not None
    assert "repository" not in reason


@pytest.mark.parametrize(
    "source, shown",
    [
        ("README.md", ["PRODUCT.md", "docs/", "web/"]),
        ("docs/README.md", ["brief.md"]),
        ("docs/missing/deep.md", ["brief.md"]),
        ("docs", ["brief.md"]),
    ],
)
def test_a_wrong_guess_is_answered_with_what_is_there(source, shown, db, project, services):
    give_copy(db, project, {"PRODUCT.md": "x", "docs/brief.md": "x", "web/logo.png": "png"})
    request = build_request(db, "intake", Scope(project.id), "hi")

    is_error, text = await_tool(request, {"source": source, "target": "x.md"})

    assert is_error is True
    for name in shown:
        assert name in text
