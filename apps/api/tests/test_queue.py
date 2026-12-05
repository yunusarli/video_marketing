import threading
from datetime import timedelta

import pytest

from vmp import models as m
from vmp.db import get_sessionmaker
from vmp.jobs import queue
from vmp.jobs.worker import run_once


def test_a_job_with_the_same_dedupe_key_is_enqueued_once(db):
    first = queue.enqueue(db, "produce_video", {"n": 1}, dedupe_key="slot-1")
    second = queue.enqueue(db, "produce_video", {"n": 2}, dedupe_key="slot-1")
    db.commit()
    assert first is not None
    assert second is None
    assert db.query(m.Job).count() == 1


def test_jobs_without_a_dedupe_key_are_all_enqueued(db):
    queue.enqueue(db, "x", {})
    queue.enqueue(db, "x", {})
    db.commit()
    assert db.query(m.Job).count() == 2


def test_a_delayed_job_is_not_claimed_before_its_time(db):
    queue.enqueue(db, "x", {}, run_at=m.now() + timedelta(hours=1))
    db.commit()
    assert queue.claim(db, "w1") is None


def test_claim_marks_the_job_running_and_counts_the_attempt(db):
    queue.enqueue(db, "x", {"a": 1})
    db.commit()
    job = queue.claim(db, "w1")
    assert job is not None
    assert job.status == "running"
    assert job.attempts == 1
    assert job.locked_by == "w1"
    assert queue.claim(db, "w2") is None


def test_a_failing_job_is_retried_up_to_its_limit_then_marked_failed(db):
    queue.enqueue(db, "x", {}, max_attempts=2)
    db.commit()

    job = queue.claim(db, "w")
    queue.fail(db, job, "boom", retry_in=timedelta(0))
    assert job.status == "queued"
    assert job.last_error == "boom"

    job = queue.claim(db, "w")
    assert job.attempts == 2
    queue.fail(db, job, "boom again", retry_in=timedelta(0))
    assert job.status == "failed"
    assert job.finished_at is not None
    assert queue.claim(db, "w") is None


def test_two_workers_never_claim_the_same_job(db):
    for i in range(30):
        queue.enqueue(db, "x", {"i": i})
    db.commit()

    claimed: list[str] = []
    lock = threading.Lock()

    def work(name: str) -> None:
        with get_sessionmaker()() as session:
            while (job := queue.claim(session, name)) is not None:
                with lock:
                    claimed.append(str(job.id))
                queue.complete(session, job)

    threads = [threading.Thread(target=work, args=(f"w{i}",)) for i in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert len(claimed) == 30
    assert len(set(claimed)) == 30


def test_a_job_left_running_by_a_dead_worker_is_requeued(db):
    queue.enqueue(db, "x", {})
    db.commit()
    job = queue.claim(db, "dead")
    job.locked_at = m.now() - timedelta(hours=3)
    db.commit()

    assert queue.requeue_stale(db, older_than=timedelta(hours=1)) == 1
    assert queue.claim(db, "alive") is not None


def test_run_once_runs_the_handler_and_marks_the_job_done(db):
    seen = []
    queue.enqueue(db, "greet", {"name": "Ada"})
    db.commit()

    assert run_once("w", handlers={"greet": lambda payload: seen.append(payload["name"])})
    assert seen == ["Ada"]
    db.expire_all()
    assert db.query(m.Job).one().status == "done"
    assert run_once("w", handlers={"greet": lambda payload: None}) is False


def test_run_once_runs_async_handlers(db):
    seen = []

    async def handler(payload):
        seen.append(payload["n"])

    queue.enqueue(db, "a", {"n": 7})
    db.commit()
    run_once("w", handlers={"a": handler})
    assert seen == [7]


def test_run_once_records_a_failure_and_requeues(db):
    def handler(payload):
        raise RuntimeError("render crashed")

    queue.enqueue(db, "x", {}, max_attempts=2)
    db.commit()
    run_once("w", handlers={"x": handler}, retry_in=timedelta(0))
    db.expire_all()
    job = db.query(m.Job).one()
    assert job.status == "queued"
    assert "render crashed" in job.last_error


def test_a_job_of_an_unknown_kind_fails_without_retrying(db):
    queue.enqueue(db, "mystery", {})
    db.commit()
    run_once("w", handlers={})
    db.expire_all()
    job = db.query(m.Job).one()
    assert job.status == "failed"
    assert "mystery" in job.last_error


def test_a_handler_can_give_up_without_retrying(db):
    def handler(payload):
        raise queue.GiveUp("slot is in the past")

    queue.enqueue(db, "x", {}, max_attempts=5)
    db.commit()
    run_once("w", handlers={"x": handler})
    db.expire_all()
    assert db.query(m.Job).one().status == "failed"


@pytest.mark.parametrize("attempt,expected", [(1, 60), (2, 240), (3, 540)])
def test_retry_delay_grows_with_attempts(attempt, expected):
    assert queue.retry_delay(attempt) == timedelta(seconds=expected)
