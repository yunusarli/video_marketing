"""Worker: claims jobs and runs their handlers. Start with `python -m vmp.jobs.worker`."""

import asyncio
import inspect
import logging
import os
import signal
import socket
import threading
import time
import traceback
from collections.abc import Callable, Mapping
from datetime import timedelta
from typing import Any

from vmp.db import get_sessionmaker
from vmp.jobs import queue

log = logging.getLogger("vmp.worker")

Handler = Callable[[dict[str, Any]], Any]


def run_once(
    worker: str,
    handlers: Mapping[str, Handler] | None = None,
    *,
    retry_in: timedelta | None = None,
    heartbeat_seconds: float = 60.0,
) -> bool:
    """Run one due job. Returns False when there was nothing to do."""
    if handlers is None:
        from vmp.jobs.handlers import HANDLERS

        handlers = HANDLERS
    with get_sessionmaker()() as db:
        job = queue.claim(db, worker)
        if job is None:
            return False
        handler = handlers.get(job.kind)
        if handler is None:
            queue.fail(db, job, f"no handler for job kind {job.kind!r}", give_up=True)
            return True
        log.info("job %s %s attempt %s", job.kind, job.id, job.attempts)
        alive = threading.Event()
        beat = threading.Thread(
            target=_heartbeat, args=(job.id, alive, heartbeat_seconds), daemon=True
        )
        beat.start()
        try:
            payload = {**job.payload, "_attempt": job.attempts, "_max_attempts": job.max_attempts}
            result = handler(payload)
            if inspect.isawaitable(result):
                asyncio.run(_await(result))
        except queue.GiveUp as exc:
            queue.fail(db, job, str(exc), give_up=True)
        except Exception as exc:  # a job must never take the worker down
            log.exception("job %s %s failed", job.kind, job.id)
            detail = f"{type(exc).__name__}: {exc}\n{traceback.format_exc(limit=8)}"
            queue.fail(db, job, detail, retry_in=retry_in)
        else:
            queue.complete(db, job)
        finally:
            alive.set()
            beat.join()
        return True


def _heartbeat(job_id: Any, done: threading.Event, seconds: float) -> None:
    """Refresh the job's lock while it runs, so a long job is not taken for a dead one."""
    while not done.wait(seconds):
        try:
            with get_sessionmaker()() as db:
                queue.touch(db, job_id)
        except Exception:
            log.exception("heartbeat failed for job %s", job_id)


async def _await(awaitable: Any) -> Any:
    return await awaitable


def hand_back(name: str) -> int:
    """Give this process's running jobs back to the queue. Returns how many."""
    with get_sessionmaker()() as db:
        released = queue.release(db, name)
    if released:
        log.info("stopping: handed %s running job(s) back to the queue", released)
    return released


def _interrupt(signum: int, frame: Any) -> None:
    raise KeyboardInterrupt


def run_forever(concurrency: int = 3, poll_seconds: float = 2.0) -> None:
    """Run jobs on several threads until the process is stopped."""
    stop = threading.Event()
    name = f"{socket.gethostname()}-{os.getpid()}"

    def loop(index: int) -> None:
        worker = f"{name}-{index}"
        while not stop.is_set():
            try:
                worked = run_once(worker)
            except Exception:
                log.exception("worker loop error")
                worked = False
            if not worked:
                stop.wait(poll_seconds)

    with get_sessionmaker()() as db:
        from vmp.jobs.scheduler import STALE_AFTER

        queue.requeue_stale(db, STALE_AFTER)
    threads = [threading.Thread(target=loop, args=(i,), daemon=True) for i in range(concurrency)]
    for thread in threads:
        thread.start()
    # A deploy stops the container with SIGTERM: treat it like Ctrl-C.
    signal.signal(signal.SIGTERM, _interrupt)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        stop.set()
        hand_back(name)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    from vmp.jobs.scheduler import ensure_tick

    with get_sessionmaker()() as session:
        ensure_tick(session)
        session.commit()
    from vmp.settings import get_settings

    run_forever(concurrency=get_settings().worker_concurrency)
