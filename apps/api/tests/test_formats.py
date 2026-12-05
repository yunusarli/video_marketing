import pytest

from vmp import formats as f
from vmp import models as m
from vmp.video import workspace as ws


def make(db, profile, name="Story", **kwargs) -> m.Format:
    fmt = f.create_format(db, profile, name=name, **kwargs)
    db.commit()
    return fmt


def test_a_format_created_by_hand_is_building_with_a_first_template_version(db, profile):
    fmt = make(db, profile, description="A short story", cta_style="end_card")
    assert fmt.status == "building"
    assert fmt.cta_style == "end_card"
    assert fmt.current_template_version == 1
    assert (ws.template_dir(fmt) / "index.tsx").is_file()


def test_a_proposed_format_is_a_candidate_without_a_template(db, profile):
    fmt = make(db, profile, status="candidate")
    assert fmt.status == "candidate"
    assert fmt.current_template_version is None


def test_an_unknown_call_to_action_style_is_refused(db, profile):
    with pytest.raises(f.FormatError):
        f.create_format(db, profile, name="X", cta_style="shouting")


def test_approving_makes_a_format_live(db, profile):
    fmt = make(db, profile)
    f.approve(db, fmt)
    assert fmt.status == "live"
    assert fmt.approved_at is not None


def test_approving_saves_the_template_the_owner_saw(db, profile):
    fmt = make(db, profile)
    (ws.template_dir(fmt) / "index.tsx").write_text("// tuned in chat", encoding="utf-8")
    f.approve(db, fmt)
    assert fmt.current_template_version == 2


def test_a_profile_can_have_two_live_formats_and_one_test_format(db, profile):
    f.approve(db, make(db, profile, "A"))
    f.approve(db, make(db, profile, "B"))
    third = make(db, profile, "C")
    with pytest.raises(f.FormatError) as excinfo:
        f.approve(db, third)
    assert "2 live formats" in str(excinfo.value)
    assert third.status == "building"

    test_format = make(db, profile, "T", is_test=True)
    f.approve(db, test_format)
    assert test_format.status == "live"

    second_test = make(db, profile, "T2", is_test=True)
    with pytest.raises(f.FormatError):
        f.approve(db, second_test)


def test_retiring_a_format_frees_its_place(db, profile):
    a = make(db, profile, "A")
    f.approve(db, a)
    f.approve(db, make(db, profile, "B"))
    f.retire(db, a)
    assert a.status == "retired" and a.retired_at is not None
    f.approve(db, make(db, profile, "C"))


def test_only_formats_that_are_not_yet_live_can_be_approved(db, profile):
    fmt = make(db, profile)
    f.approve(db, fmt)
    f.retire(db, fmt)
    with pytest.raises(f.FormatError):
        f.approve(db, fmt)


def test_rejecting_keeps_the_record_so_it_is_not_proposed_again(db, profile):
    fmt = make(db, profile, status="candidate")
    f.reject(db, fmt)
    assert fmt.status == "rejected"
    assert db.get(m.Format, fmt.id) is not None


def test_starting_a_build_enqueues_one_job(db, profile):
    fmt = make(db, profile, status="candidate")
    f.start_build(db, fmt)
    f.start_build(db, fmt)
    db.commit()
    assert fmt.status == "building"
    jobs = db.query(m.Job).filter_by(kind="build_format").all()
    assert len(jobs) == 1
    assert jobs[0].payload == {"format_id": str(fmt.id)}


def test_a_test_format_that_wins_becomes_a_normal_format_when_there_is_room(db, profile):
    f.approve(db, make(db, profile, "A"))
    test_format = make(db, profile, "T", is_test=True)
    f.approve(db, test_format)
    assert f.graduate(db, test_format) is True
    assert test_format.is_test is False


def test_a_test_format_cannot_graduate_when_the_live_places_are_full(db, profile):
    f.approve(db, make(db, profile, "A"))
    f.approve(db, make(db, profile, "B"))
    test_format = make(db, profile, "T", is_test=True)
    f.approve(db, test_format)
    assert f.graduate(db, test_format) is False
    assert test_format.is_test is True


def test_formats_of_other_profiles_shows_names_and_statuses_only(db, project, profile):
    other = m.Profile(project_id=project.id, upload_post_username="amora_uk", name="Amora UK")
    db.add(other)
    db.flush()
    make(db, profile, "Mine")
    theirs = make(db, other, "Texting mistakes", description="Private details")
    f.approve(db, theirs)
    f.reject(db, make(db, other, "POV skits", status="candidate"))

    listed = f.formats_of_other_profiles(db, profile)

    assert listed == [
        {"profile": "Amora UK", "name": "POV skits", "status": "rejected"},
        {"profile": "Amora UK", "name": "Texting mistakes", "status": "live"},
    ]
