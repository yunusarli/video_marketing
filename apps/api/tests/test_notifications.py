from vmp import models as m
from vmp.notifications import notify, resolve


def test_list_and_mark_read(client, db, workspace):
    notify(db, workspace.id, kind="render_failed", title="A video failed", severity="error")
    db.commit()

    items = client.get("/api/notifications").json()
    assert len(items) == 1
    assert items[0]["title"] == "A video failed"
    assert items[0]["read_at"] is None

    assert client.get("/api/notifications/unread-count").json() == {"count": 1}
    client.post(f"/api/notifications/{items[0]['id']}/read")
    assert client.get("/api/notifications/unread-count").json() == {"count": 0}


def test_an_open_problem_is_reported_once(db, workspace):
    for _ in range(3):
        notify(db, workspace.id, kind="token", title="Claude token expired", dedupe_key="claude")
    db.commit()
    assert db.query(m.Notification).count() == 1


def test_a_resolved_problem_can_be_reported_again(db, workspace):
    notify(db, workspace.id, kind="token", title="Claude token expired", dedupe_key="claude")
    resolve(db, workspace.id, "claude")
    notify(db, workspace.id, kind="token", title="Claude token expired", dedupe_key="claude")
    db.commit()
    assert db.query(m.Notification).count() == 2
    assert db.query(m.Notification).filter(m.Notification.resolved_at.is_(None)).count() == 1


def test_mark_all_read(client, db, workspace):
    notify(db, workspace.id, kind="a", title="One")
    notify(db, workspace.id, kind="b", title="Two")
    db.commit()
    client.post("/api/notifications/read-all")
    assert client.get("/api/notifications/unread-count").json() == {"count": 0}
