import pytest
from sqlalchemy.exc import IntegrityError

from vmp import models as m


def test_tables_can_store_the_hierarchy(db):
    ws = m.Workspace(name="Owner")
    db.add(ws)
    db.flush()
    project = m.Project(workspace_id=ws.id, name="Amora")
    db.add(project)
    db.flush()
    profile = m.Profile(project_id=project.id, upload_post_username="amora_us")
    db.add(profile)
    db.flush()
    fmt = m.Format(project_id=project.id, profile_id=profile.id, name="Story")
    db.add(fmt)
    db.commit()

    assert fmt.status == "candidate"
    assert profile.platforms == ["tiktok", "instagram"]
    assert project.profile == {}


def test_upload_post_username_is_unique(db):
    ws = m.Workspace(name="Owner")
    db.add(ws)
    db.flush()
    project = m.Project(workspace_id=ws.id, name="Amora")
    db.add(project)
    db.flush()
    db.add(m.Profile(project_id=project.id, upload_post_username="same"))
    db.add(m.Profile(project_id=project.id, upload_post_username="same"))
    with pytest.raises(IntegrityError):
        db.commit()
