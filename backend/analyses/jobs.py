"""Persistent job state with a small in-process executor for the Django/SQLite deployment."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import logging
from threading import Lock

from django.db import connections, transaction
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from ideas.revisions import check_revision
from .models import AnalysisJob
from .services.orchestrator import final_report_ready, run_idea_analysis
from .services.report_builder import finalize_report

logger = logging.getLogger(__name__)
_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="analysis")
_guard = Lock()
_scheduled = set()
ACTIVE = ("QUEUED", "RUNNING")


def payload(job):
    version = job.version
    return {
        "job_id": job.pk, "idea_id": version.idea_id, "title": version.idea.title,
        "version_no": version.version_no, "status": job.status, "stage": job.stage,
        "report_id": job.report_id, "updated_at": job.updated_at.isoformat(),
    }


def expire(query):
    # A process restart can strand a running job. Do not automatically bill a second AI call.
    now = timezone.now()
    query.filter(status="RUNNING", updated_at__lt=now - timedelta(minutes=15)).update(
        status="FAILED", updated_at=now)


def enqueue(version, force_refresh):
    AnalysisJob.objects.filter(version=version).exclude(status__in=ACTIVE).delete()
    job = AnalysisJob.objects.create(version=version, revision=version.revision, force_refresh=force_refresh)
    transaction.on_commit(lambda: schedule(job.pk))
    return job


def schedule(pk):
    with _guard:
        if pk in _scheduled:
            return
        _scheduled.add(pk)
    _pool.submit(_worker, pk)


def _worker(pk):
    try:
        execute(pk)
    except Exception as exc:
        logger.error("Analysis worker %s unavailable (%s)", pk, type(exc).__name__)
    finally:
        connections.close_all()
        with _guard:
            _scheduled.discard(pk)


def execute(pk):
    query = AnalysisJob.objects.filter(pk=pk)
    if not query.filter(status="QUEUED").update(status="RUNNING", updated_at=timezone.now()):
        return
    running = query.filter(status="RUNNING")

    def progress(stage):
        if not running.update(stage=stage, updated_at=timezone.now()):
            raise RuntimeError("Job is no longer active")

    try:
        job = running.select_related("version__idea__user").get()
        check_revision(job.version, job.revision)
        report, _ = run_idea_analysis(job.version, force_refresh=job.force_refresh, progress=progress)
        if not final_report_ready(report):
            progress("RISKS")
            report = finalize_report(report, requester_id=job.version.idea.user_id, progress=progress)
        running.update(status="COMPLETED", stage="REPORT", report=report, updated_at=timezone.now())
    except Exception as exc:
        logger.warning("Analysis job %s failed (%s)", pk, type(exc).__name__)
        running.update(status="FAILED", updated_at=timezone.now())


class AnalysisJobsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        query = AnalysisJob.objects.filter(version__idea__user=request.user)
        expire(query)
        jobs = list(query.select_related("version__idea").order_by("-updated_at"))
        for job in jobs:
            if job.status == "QUEUED":
                schedule(job.pk)
        return Response([payload(job) for job in jobs], headers={"Cache-Control": "no-store"})
