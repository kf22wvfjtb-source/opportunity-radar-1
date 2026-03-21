import logging
from dataclasses import dataclass, field

from app.config import settings

logger = logging.getLogger(__name__)


@dataclass
class StageCost:
    stage: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    cost_usd: float = 0.0
    model: str = ""
    call_count: int = 0


@dataclass
class RunCosts:
    stages: list[StageCost] = field(default_factory=list)
    total_tokens: int = 0
    total_cost_usd: float = 0.0


class LangfuseService:
    def __init__(self):
        self._client = None
        if settings.langfuse_public_key and settings.langfuse_secret_key:
            try:
                from langfuse.api.client import FernLangfuse

                self._client = FernLangfuse(
                    x_langfuse_sdk_name="opportunity-radar",
                    x_langfuse_sdk_version="1.0.0",
                    x_langfuse_public_key=settings.langfuse_public_key,
                    username=settings.langfuse_public_key,
                    password=settings.langfuse_secret_key,
                    base_url=settings.langfuse_host,
                )
            except Exception as e:
                logger.warning(f"Failed to init Langfuse client: {e}")

    def get_run_costs(self, session_id: str) -> RunCosts:
        """Query Langfuse for all LLM costs in a pipeline run session."""
        if not self._client:
            return RunCosts()

        try:
            traces_resp = self._client.trace.list(session_id=session_id, limit=100)
            traces = traces_resp.data if traces_resp.data else []

            if not traces:
                return RunCosts()

            stage_map: dict[str, StageCost] = {}

            for trace in traces:
                obs_resp = self._client.observations.list(
                    trace_id=trace.id, type="GENERATION", limit=200
                )
                observations = obs_resp.data if obs_resp.data else []

                for obs in observations:
                    name = obs.name or "unknown"
                    if name not in stage_map:
                        stage_map[name] = StageCost(stage=name)

                    sc = stage_map[name]
                    usage = getattr(obs, "usage", None)
                    inp = getattr(usage, "input", 0) or 0 if usage else 0
                    out = getattr(usage, "output", 0) or 0 if usage else 0
                    cost = getattr(obs, "total_cost", 0) or 0

                    sc.prompt_tokens += inp
                    sc.completion_tokens += out
                    sc.total_tokens += inp + out
                    sc.cost_usd += cost
                    sc.call_count += 1
                    if obs.model:
                        sc.model = obs.model

            stages = sorted(stage_map.values(), key=lambda s: s.stage)
            total_tokens = sum(s.total_tokens for s in stages)
            total_cost = sum(s.cost_usd for s in stages)

            return RunCosts(
                stages=stages,
                total_tokens=total_tokens,
                total_cost_usd=total_cost,
            )
        except Exception as e:
            logger.error(f"Failed to fetch Langfuse costs for session {session_id}: {e}")
            return RunCosts()
