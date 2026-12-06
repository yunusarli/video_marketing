from datetime import timedelta

import pytest

from vmp import models as m
from vmp.clients.uploadpost import PlatformStatus, UploadPostError, UploadStatus
from vmp.video.publish import PublishError, publish, refresh_status


@pytest.fixture
def video(db, fmt, services):
    services.storage.save("projects/p/videos/v.mp4", b"mp4-bytes", "video/mp4")
    video = m.Video(
        project_id=fmt.project_id,
        profile_id=fmt.profile_id,
        format_id=fmt.id,
        status="reviewed",
        storage_key="projects/p/videos/v.mp4",
        caption="Which one are you guilty of?",
        hashtags=["dating", "texting"],
    )
    db.add(video)
    db.commit()
    return video


def test_publish_sends_profile_platforms_caption_and_the_video(db, video, services):
    publish(db, video, services)
    db.commit()

    upload = services.uploadpost.uploads[0]
    assert upload["user"] == "amora_us"
    assert upload["platforms"] == ["tiktok", "instagram"]
    assert upload["caption"] == "Which one are you guilty of? #dating #texting"
    assert upload["video_file"] is not None or upload["video_url"].startswith("http")
    assert upload["scheduled_at"] is None
    assert upload["is_ai_generated"] is False
    assert upload["idempotency_key"] == str(video.id)

    posts = db.query(m.Post).order_by(m.Post.platform).all()
    assert [(p.platform, p.request_id, p.status) for p in posts] == [
        ("instagram", "req-1", "submitted"),
        ("tiktok", "req-1", "submitted"),
    ]
    assert video.status == "scheduled"


def test_publish_with_a_slot_time_schedules_the_post(db, video, services):
    when = m.now() + timedelta(hours=3)
    publish(db, video, services, scheduled_at=when)
    db.commit()

    upload = services.uploadpost.uploads[0]
    assert upload["scheduled_at"] == when
    assert upload["timezone"] == "America/New_York"
    post = db.query(m.Post).first()
    assert post.status == "scheduled"
    assert post.upload_job_id == "job-1"
    assert post.scheduled_at == when


def test_publishing_twice_does_not_send_twice(db, video, services):
    publish(db, video, services)
    db.commit()
    publish(db, video, services)
    db.commit()
    assert len(services.uploadpost.uploads) == 1
    assert db.query(m.Post).count() == 2


def test_videos_with_generated_images_carry_the_ai_label(db, video, services):
    video.uses_generated_images = True
    publish(db, video, services)
    assert services.uploadpost.uploads[0]["is_ai_generated"] is True


def test_only_a_reviewed_video_can_be_published(db, video, services):
    video.status = "rendered"
    with pytest.raises(PublishError):
        publish(db, video, services)
    assert services.uploadpost.uploads == []


def test_a_rejected_upload_leaves_the_video_reviewed(db, video, services):
    services.uploadpost.upload_error = UploadPostError("upload-post answered 429: cap", 429)
    with pytest.raises(PublishError) as excinfo:
        publish(db, video, services)
    assert "cap" in str(excinfo.value)
    assert video.status == "reviewed"
    assert db.query(m.Post).count() == 0


def test_only_the_profiles_platforms_are_posted_to(db, video, profile, services):
    profile.platforms = ["instagram"]
    db.commit()
    publish(db, video, services)
    assert services.uploadpost.uploads[0]["platforms"] == ["instagram"]


def test_status_refresh_marks_the_video_published_and_stores_post_ids(db, video, services):
    publish(db, video, services)
    db.commit()
    services.uploadpost.complete("req-1", ["tiktok", "instagram"])

    done = refresh_status(db, video, services)
    db.commit()

    assert done is True
    assert video.status == "published"
    tiktok = db.query(m.Post).filter_by(platform="tiktok").one()
    assert tiktok.status == "published"
    assert tiktok.platform_post_id == "tiktok-post-req-1"
    assert tiktok.published_at is not None


def test_status_refresh_keeps_waiting_while_the_upload_is_pending(db, video, services):
    publish(db, video, services)
    db.commit()
    assert refresh_status(db, video, services) is False
    assert video.status == "scheduled"


def test_one_platform_failing_still_publishes_the_other(db, video, services):
    publish(db, video, services)
    db.commit()
    services.uploadpost.statuses["req-1"] = UploadStatus(
        status="completed",
        platforms={
            "tiktok": PlatformStatus("completed", "tt-1"),
            "instagram": PlatformStatus("failed", error="media rejected"),
        },
    )
    assert refresh_status(db, video, services) is True
    assert video.status == "published"
    instagram = db.query(m.Post).filter_by(platform="instagram").one()
    assert instagram.status == "failed"
    assert instagram.error == "media rejected"
    assert db.query(m.Notification).filter_by(kind="post_failed").count() == 1


def test_every_platform_failing_fails_the_video(db, video, services):
    publish(db, video, services)
    db.commit()
    services.uploadpost.statuses["req-1"] = UploadStatus(
        status="completed",
        platforms={
            "tiktok": PlatformStatus("failed", error="spam risk"),
            "instagram": PlatformStatus("failed", error="media rejected"),
        },
    )
    assert refresh_status(db, video, services) is True
    assert video.status == "failed"
    assert "spam risk" in video.error


def test_a_video_in_local_storage_is_uploaded_as_a_file(db, video, services):
    publish(db, video, services)
    upload = services.uploadpost.uploads[0]
    assert upload["video_file"] == services.storage.path("projects/p/videos/v.mp4")
    assert upload["video_url"] == ""


def test_a_video_in_a_bucket_is_handed_over_as_a_link(db, video, services):
    class BucketStorage:
        def local_path(self, key):
            return None

        def url(self, key, expires=None):
            return f"https://storage.example/{key}?signed"

    services.storage = BucketStorage()
    publish(db, video, services)
    upload = services.uploadpost.uploads[0]
    assert upload["video_file"] is None
    assert upload["video_url"] == "https://storage.example/projects/p/videos/v.mp4?signed"


def test_a_profile_with_youtube_posts_there_too(db, video, services):
    profile = db.get(m.Profile, video.profile_id)
    profile.platforms = ["youtube"]
    db.commit()
    publish(db, video, services)
    db.commit()
    assert services.uploadpost.uploads[0]["platforms"] == ["youtube"]
    assert [p.platform for p in db.query(m.Post).all()] == ["youtube"]


def test_a_file_missing_from_local_storage_falls_back_to_the_link(db, video, services):
    services.storage.delete(video.storage_key)
    publish(db, video, services)
    upload = services.uploadpost.uploads[0]
    assert upload["video_file"] is None
    assert upload["video_url"].startswith("http")


def test_the_youtube_privacy_setting_is_passed_on(db, video, services, settings, monkeypatch):
    monkeypatch.setattr(settings, "youtube_privacy", "private")
    publish(db, video, services)
    assert services.uploadpost.uploads[0]["youtube_privacy"] == "private"
