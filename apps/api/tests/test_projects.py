import uuid

PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00"
    b"\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc\xf8\xcf\xc0\x00\x00\x00\x03\x00\x01\x18\xdd\x8d"
    b"\xb0\x00\x00\x00\x00IEND\xaeB`\x82"
)


def test_create_list_read_update_a_project(client):
    created = client.post(
        "/api/projects",
        json={"name": "Amora", "category": "Dating", "website_url": "https://amora.example"},
    )
    assert created.status_code == 201, created.text
    pid = created.json()["id"]

    listed = client.get("/api/projects").json()
    assert [p["name"] for p in listed] == ["Amora"]

    read = client.get(f"/api/projects/{pid}").json()
    assert read["website_url"] == "https://amora.example"
    assert read["profile"] == {}

    updated = client.patch(f"/api/projects/{pid}", json={"notes": "AI dating coach"})
    assert updated.status_code == 200
    assert updated.json()["notes"] == "AI dating coach"
    assert updated.json()["name"] == "Amora"


def test_a_project_needs_a_name(client):
    assert client.post("/api/projects", json={"name": "  "}).status_code == 422


def test_an_unknown_project_is_not_found(client):
    assert client.get(f"/api/projects/{uuid.uuid4()}").status_code == 404


def test_a_project_of_another_workspace_is_not_visible(client, db):
    from vmp import models as m

    other = m.Workspace(name="Someone else")
    db.add(other)
    db.flush()
    foreign = m.Project(workspace_id=other.id, name="Foreign")
    db.add(foreign)
    db.commit()

    assert client.get(f"/api/projects/{foreign.id}").status_code == 404
    assert client.get("/api/projects").json() == []


def test_upload_list_and_delete_a_screenshot(client, settings):
    pid = client.post("/api/projects", json={"name": "Amora"}).json()["id"]

    up = client.post(
        f"/api/projects/{pid}/assets",
        files={"file": ("home.png", PNG, "image/png")},
        data={"kind": "screenshot", "caption": "Home screen"},
    )
    assert up.status_code == 201, up.text
    asset = up.json()
    assert asset["filename"] == "home.png"
    assert asset["caption"] == "Home screen"

    listed = client.get(f"/api/projects/{pid}/assets").json()
    assert len(listed) == 1
    fetched = client.get(listed[0]["url"])
    assert fetched.status_code == 200
    assert fetched.content == PNG

    stored = list(settings.storage_dir.rglob("*.png"))
    assert len(stored) == 1

    assert client.delete(f"/api/projects/{pid}/assets/{asset['id']}").status_code == 204
    assert client.get(f"/api/projects/{pid}/assets").json() == []
    assert list(settings.storage_dir.rglob("*.png")) == []


def test_upload_refuses_files_that_are_not_images(client):
    pid = client.post("/api/projects", json={"name": "Amora"}).json()["id"]
    r = client.post(
        f"/api/projects/{pid}/assets",
        files={"file": ("run.exe", b"MZ", "application/octet-stream")},
    )
    assert r.status_code == 415


def test_upload_refuses_oversized_files(client, settings, monkeypatch):
    monkeypatch.setattr(settings, "max_upload_bytes", 10)
    pid = client.post("/api/projects", json={"name": "Amora"}).json()["id"]
    r = client.post(f"/api/projects/{pid}/assets", files={"file": ("big.png", PNG, "image/png")})
    assert r.status_code == 413


def test_a_file_url_with_a_bad_signature_is_refused(anon_client):
    assert anon_client.get("/api/files/whatever.png?token=bad").status_code == 403
