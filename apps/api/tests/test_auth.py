def test_login_with_the_right_password_opens_a_session(anon_client):
    r = anon_client.post(
        "/api/auth/login", json={"email": "owner@example.com", "password": "correct horse"}
    )
    assert r.status_code == 200
    me = anon_client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["email"] == "owner@example.com"


def test_login_with_a_wrong_password_is_refused(anon_client):
    r = anon_client.post("/api/auth/login", json={"email": "owner@example.com", "password": "nope"})
    assert r.status_code == 401
    assert anon_client.get("/api/auth/me").status_code == 401


def test_login_with_a_wrong_email_is_refused(anon_client):
    r = anon_client.post(
        "/api/auth/login", json={"email": "other@example.com", "password": "correct horse"}
    )
    assert r.status_code == 401


def test_protected_routes_need_a_session(anon_client):
    assert anon_client.get("/api/projects").status_code == 401
    assert anon_client.get("/api/notifications").status_code == 401


def test_health_is_public(anon_client):
    r = anon_client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_logout_ends_the_session(client):
    assert client.get("/api/auth/me").status_code == 200
    client.post("/api/auth/logout")
    assert client.get("/api/auth/me").status_code == 401


def test_a_forged_cookie_is_refused(anon_client):
    anon_client.cookies.set("vmp_session", "not-a-token")
    assert anon_client.get("/api/auth/me").status_code == 401


def test_health_reports_the_running_version(anon_client, settings, monkeypatch):
    monkeypatch.setattr(settings, "git_sha", "abc123")
    assert anon_client.get("/api/health").json()["version"] == "abc123"
