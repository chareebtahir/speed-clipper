"""Simple file-backed job queue so long streams don't crash the whole run."""
from __future__ import annotations

import json
import logging
import traceback
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

log = logging.getLogger("speedclip.queue")


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class Job:
    id: str
    type: str
    payload: dict[str, Any]
    status: str = "pending"  # pending | running | done | failed
    created_at: str = field(default_factory=_utc_now)
    updated_at: str = field(default_factory=_utc_now)
    error: str | None = None
    result: dict[str, Any] | None = None
    attempts: int = 0


class JobQueue:
    def __init__(self, jobs_dir: Path) -> None:
        self.jobs_dir = jobs_dir
        self.jobs_dir.mkdir(parents=True, exist_ok=True)

    def _path(self, job_id: str) -> Path:
        return self.jobs_dir / f"{job_id}.json"

    def enqueue(self, job_type: str, payload: dict[str, Any]) -> Job:
        job = Job(id=str(uuid.uuid4())[:12], type=job_type, payload=payload)
        self._save(job)
        log.info("Enqueued job %s type=%s", job.id, job.type)
        return job

    def list_jobs(self, status: str | None = None) -> list[Job]:
        jobs = []
        for p in sorted(self.jobs_dir.glob("*.json")):
            job = self._load(p)
            if status is None or job.status == status:
                jobs.append(job)
        return jobs

    def process_pending(self, handlers: dict[str, Callable[[Job], dict[str, Any]]], max_jobs: int = 5) -> list[Job]:
        done: list[Job] = []
        for job in self.list_jobs("pending")[:max_jobs]:
            handler = handlers.get(job.type)
            if not handler:
                job.status = "failed"
                job.error = f"No handler for type={job.type}"
                job.updated_at = _utc_now()
                self._save(job)
                continue
            job.status = "running"
            job.attempts += 1
            job.updated_at = _utc_now()
            self._save(job)
            try:
                result = handler(job)
                job.result = result
                job.status = "done"
                job.error = None
            except Exception as e:
                log.exception("Job %s failed: %s", job.id, e)
                job.status = "failed"
                job.error = f"{e}\n{traceback.format_exc()}"
            job.updated_at = _utc_now()
            self._save(job)
            done.append(job)
        return done

    def _save(self, job: Job) -> None:
        self._path(job.id).write_text(json.dumps(asdict(job), indent=2), encoding="utf-8")

    def _load(self, path: Path) -> Job:
        data = json.loads(path.read_text(encoding="utf-8"))
        return Job(**data)
