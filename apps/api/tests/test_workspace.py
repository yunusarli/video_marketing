from vmp import models as m
from vmp.video import workspace as ws


def test_a_new_format_gets_a_template_seeded_from_the_starter(db, fmt):
    folder = ws.ensure_template(fmt)
    assert (folder / "index.tsx").is_file()
    assert "registerVideo" in (folder / "index.tsx").read_text(encoding="utf-8")
    assert ws.short(fmt.profile_id) in folder.as_posix()
    assert ws.short(fmt.project_id) in folder.as_posix()


def test_ensure_template_does_not_overwrite_the_agents_work(db, fmt):
    folder = ws.ensure_template(fmt)
    (folder / "index.tsx").write_text("// custom", encoding="utf-8")
    ws.ensure_template(fmt)
    assert (folder / "index.tsx").read_text(encoding="utf-8") == "// custom"


def test_saving_a_version_freezes_a_copy_and_records_it(db, fmt):
    folder = ws.ensure_template(fmt)
    version = ws.save_version(db, fmt, "first")
    db.commit()

    assert version.number == 1
    assert fmt.current_template_version == 1
    assert (ws.version_dir(fmt, 1) / "index.tsx").is_file()

    (folder / "index.tsx").write_text("// changed", encoding="utf-8")
    second = ws.save_version(db, fmt, "second")
    db.commit()

    assert second.number == 2
    assert fmt.current_template_version == 2
    assert "registerVideo" in (ws.version_dir(fmt, 1) / "index.tsx").read_text(encoding="utf-8")
    assert (ws.version_dir(fmt, 2) / "index.tsx").read_text(encoding="utf-8") == "// changed"
    assert db.query(m.TemplateVersion).count() == 2


def test_saving_without_changes_does_not_create_a_version(db, fmt):
    ws.ensure_template(fmt)
    first = ws.save_version(db, fmt)
    again = ws.save_version(db, fmt)
    assert again.number == first.number
    assert db.query(m.TemplateVersion).count() == 1


def test_a_video_gets_its_own_copy_and_records_the_version(db, fmt):
    ws.ensure_template(fmt)
    ws.save_version(db, fmt)
    video = m.Video(project_id=fmt.project_id, profile_id=fmt.profile_id, format_id=fmt.id)
    db.add(video)
    db.flush()

    folder = ws.prepare_video_dir(db, video, fmt)

    assert video.template_version == 1
    assert (folder / "template" / "index.tsx").is_file()
    assert (folder / "public").is_dir()
    # A change to the copy does not touch the format's template.
    (folder / "template" / "index.tsx").write_text("// variation", encoding="utf-8")
    assert "registerVideo" in (ws.template_dir(fmt) / "index.tsx").read_text(encoding="utf-8")


def test_preparing_a_video_creates_the_first_version_when_there_is_none(db, fmt):
    video = m.Video(project_id=fmt.project_id, profile_id=fmt.profile_id, format_id=fmt.id)
    db.add(video)
    db.flush()
    ws.prepare_video_dir(db, video, fmt)
    assert video.template_version == 1


def test_restoring_a_version_rolls_the_template_back(db, fmt):
    folder = ws.ensure_template(fmt)
    ws.save_version(db, fmt)
    (folder / "index.tsx").write_text("// bad idea", encoding="utf-8")
    ws.save_version(db, fmt)

    ws.restore_version(db, fmt, 1)

    assert fmt.current_template_version == 1
    assert "registerVideo" in (folder / "index.tsx").read_text(encoding="utf-8")


def test_a_video_copy_can_be_refreshed_from_a_newer_version(db, fmt):
    ws.ensure_template(fmt)
    ws.save_version(db, fmt)
    video = m.Video(project_id=fmt.project_id, profile_id=fmt.profile_id, format_id=fmt.id)
    db.add(video)
    db.flush()
    folder = ws.prepare_video_dir(db, video, fmt)
    (ws.template_dir(fmt) / "index.tsx").write_text("// fixed overflow", encoding="utf-8")

    version = ws.adopt_working_template(db, video, fmt, "Fix text overflow")

    assert version.number == 2
    assert video.template_version == 2
    assert (folder / "template" / "index.tsx").read_text(encoding="utf-8") == "// fixed overflow"


def test_two_profiles_have_separate_folders(db, project, profile, fmt):
    other = m.Profile(project_id=project.id, upload_post_username="amora_uk")
    db.add(other)
    db.flush()
    other_fmt = m.Format(project_id=project.id, profile_id=other.id, name="Tips")
    db.add(other_fmt)
    db.flush()
    a, b = ws.format_dir(fmt), ws.format_dir(other_fmt)
    assert a != b
    assert ws.profile_dir(project.id, profile.id) not in b.parents


def test_the_kit_reference_holds_the_kits_real_source(tmp_path):
    path = ws.write_kit_reference(tmp_path)
    text = path.read_text(encoding="utf-8")
    assert path.name == "KIT.md"
    assert "export const Captions" in text
    assert "export type VideoProps" in text
    assert "registerVideo" in text
    # Motion and sound are part of the kit an agent builds with.
    assert "export function wordTime" in text
    assert "export const Rise" in text
    assert "export const Music" in text and "export const Sfx" in text


def test_a_video_folder_gets_the_kit_reference_outside_its_template(db, fmt):
    video = m.Video(project_id=fmt.project_id, profile_id=fmt.profile_id, format_id=fmt.id)
    db.add(video)
    db.flush()
    folder = ws.prepare_video_dir(db, video, fmt)
    assert (folder / "KIT.md").is_file()
    assert not (folder / "template" / "KIT.md").exists()
