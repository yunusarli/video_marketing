"""A worker that is told to stop hands its jobs back at once (a deploy restarts it)."""

from vmp import models as m
from vmp.jobs import queue, worker


def test_a_stopping_worker_puts_its_running_job_back_without_using_up_an_attempt(db):
    queue.enqueue(db, "produce_video", {"video_id": "x"})
    db.commit()
    job = queue.claim(db, "host-1-0")
    assert job is not None and job.attempts == 1

    released = worker.hand_back("host-1")

    db.expire_all()
    job = db.get(m.Job, job.id)
    assert released == 1
    assert job.status == "queued"
    assert job.attempts == 0
    assert job.locked_at is None
    assert job.run_at <= m.now()
    again = queue.claim(db, "host-2-0")
    assert again is not None and again.id == job.id


def test_a_stopping_worker_leaves_other_workers_jobs_and_finished_ones(db):
    queue.enqueue(db, "produce_video", {"video_id": "mine-done"})
    queue.enqueue(db, "produce_video", {"video_id": "theirs"})
    db.commit()
    done = queue.claim(db, "host-1-0")
    queue.complete(db, done)
    theirs = queue.claim(db, "host-10-0")

    released = worker.hand_back("host-1")

    db.expire_all()
    assert released == 0
    assert db.get(m.Job, done.id).status == "done"
    assert db.get(m.Job, theirs.id).status == "running"
