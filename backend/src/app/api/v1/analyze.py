import asyncio
import json
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user_id, validate_sse_ticket
from app.models.database import get_db

router = APIRouter(prefix="/analyze", tags=["analyze"])

# In-memory per-user analysis state — survives page refreshes within the
# same server process.  Each entry: {status, progress, subscribers, task}
_analysis_runs: dict[str, dict] = {}


@router.post("/trigger")
async def trigger_analysis(
    background_tasks: BackgroundTasks,
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    """Trigger a manual analysis run in the background for the current user."""
    from app.services.pipeline_factory import run_pipeline_for_user

    background_tasks.add_task(run_pipeline_for_user, user_id)
    return {"status": "triggered", "message": "Analysis pipeline started in background"}


@router.get("/status")
async def analysis_status(
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    """Check if an analysis is currently running for this user."""
    run = _analysis_runs.get(str(user_id))
    if run and run["status"] == "running":
        return {"running": True, "progress": run.get("progress")}
    return {"running": False}


@router.get("/stream")
async def stream_analysis(
    ticket: str = Query(...),
    run_id: str | None = Query(None),
):
    """SSE endpoint that streams pipeline progress in real time.

    If a pipeline is already running for this user, the new client subscribes
    to the existing run (reconnect after page refresh).  Otherwise a new
    pipeline is started.

    Uses query param ``?ticket=<one-time-ticket>`` for auth.  The ticket is
    obtained from ``POST /auth/sse-ticket`` and is consumed on first use
    (30s TTL), so the JWT never appears in URLs.
    """
    user_id = await validate_sse_ticket(ticket)
    from app.services.pipeline import PipelineAlreadyRunningError
    from app.services.pipeline_factory import run_pipeline_for_user

    resume_run_id = uuid.UUID(run_id) if run_id else None
    uid = str(user_id)
    run = _analysis_runs.get(uid)

    # ── Reconnect to an existing run ──────────────────────────────────
    if run and run["status"] == "running":
        queue: asyncio.Queue = asyncio.Queue()
        run["subscribers"].append(queue)
        # Send current progress immediately so the UI catches up
        if run.get("progress"):
            await queue.put({"event": "progress", "data": run["progress"]})
    elif run and run["status"] == "done":
        # Pipeline just finished — send the complete event directly instead
        # of starting a new run (protects against EventSource auto-reconnect).
        queue = asyncio.Queue()
        await queue.put({"event": "complete", "data": {}})
    else:
        # ── Start a new pipeline ──────────────────────────────────────
        queue = asyncio.Queue()
        run = {
            "status": "running",
            "progress": None,
            "subscribers": [queue],
            "task": None,
        }
        _analysis_runs[uid] = run

        async def progress_callback(
            stage: str, detail: str, current: int = 0, total: int = 0,
            *, items: list[dict] | None = None,
        ):
            progress_data = {
                "stage": stage, "detail": detail,
                "current": current, "total": total,
            }
            if items is not None:
                progress_data["items"] = items
            run["progress"] = progress_data
            msg = {"event": "progress", "data": progress_data}
            for sub in run["subscribers"]:
                await sub.put(msg)

        async def run_pipeline():
            try:
                result = await run_pipeline_for_user(
                    user_id, progress_callback=progress_callback,
                    resume_run_id=resume_run_id,
                )
                complete_msg = {
                    "event": "complete",
                    "data": {
                        "report_id": result.get("report_id"),
                        "opportunities_count": result.get("opportunities", 0),
                        "top_opportunities": result.get("top_opportunities", []),
                    },
                }
                for sub in run["subscribers"]:
                    await sub.put(complete_msg)
            except PipelineAlreadyRunningError as e:
                error_msg = {"event": "error", "data": {"message": f"Pipeline already running (run_id={e.run_id})"}}
                for sub in run["subscribers"]:
                    await sub.put(error_msg)
            except Exception as e:
                error_msg = {"event": "error", "data": {"message": str(e)}}
                for sub in run["subscribers"]:
                    await sub.put(error_msg)
            finally:
                run["status"] = "done"
                # Keep entry around long enough to absorb EventSource
                # auto-reconnects, which would otherwise start a new pipeline.
                await asyncio.sleep(30)
                _analysis_runs.pop(uid, None)

        run["task"] = asyncio.create_task(run_pipeline())

    # ── Heartbeat: keep SSE alive during long-running stages ─────────
    heartbeat_task: asyncio.Task | None = None

    async def _heartbeat():
        """Push a keepalive sentinel every 30s so the SSE generator never
        blocks long enough to hit the wait_for timeout."""
        try:
            while True:
                await asyncio.sleep(30)
                await queue.put({"event": "__keepalive__", "data": {}})
        except asyncio.CancelledError:
            pass

    heartbeat_task = asyncio.create_task(_heartbeat())

    # ── SSE generator (shared by new & reconnect paths) ───────────────
    async def event_generator():
        try:
            while True:
                msg = await asyncio.wait_for(queue.get(), timeout=600)
                event_type = msg["event"]
                if event_type == "__keepalive__":
                    yield ": keepalive\n\n"
                    continue
                data = json.dumps(msg["data"], ensure_ascii=False)
                yield f"event: {event_type}\ndata: {data}\n\n"
                if event_type in ("complete", "error"):
                    break
        except asyncio.TimeoutError:
            yield 'event: error\ndata: {"message": "timeout"}\n\n'
        finally:
            if heartbeat_task:
                heartbeat_task.cancel()
            # Unsubscribe this client; pipeline keeps running for others
            if run and queue in run["subscribers"]:
                run["subscribers"].remove(queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


@router.get("/runs/latest")
async def get_latest_run(
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db),
):
    """Get the latest pipeline run and its user-specific status."""
    from app.repos.pipeline_run_repo import PipelineRunRepo

    repo = PipelineRunRepo(session)
    run = await repo.get_latest_run()
    if not run:
        return {"run": None, "user_run": None}

    user_run = await repo.get_user_run_by_run_and_user(run.id, user_id)

    return {
        "run": {
            "id": str(run.id),
            "status": run.status,
            "failed_stage": run.failed_stage,
            "error_message": run.error_message,
            "started_at": run.started_at.isoformat() if run.started_at else None,
            "completed_at": run.completed_at.isoformat() if run.completed_at else None,
            "posts_collected": run.posts_collected,
            "posts_filtered": run.posts_filtered,
            "clusters_formed": run.clusters_formed,
        },
        "user_run": {
            "id": str(user_run.id),
            "status": user_run.status,
            "failed_stage": user_run.failed_stage,
            "error_message": user_run.error_message,
            "opportunities_created": user_run.opportunities_created,
        } if user_run else None,
    }
