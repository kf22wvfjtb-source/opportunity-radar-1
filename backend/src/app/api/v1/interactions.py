import uuid
import logging

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel

from app.api.deps import get_interaction_repo, get_opportunity_repo
from app.auth import get_current_user_id
from app.repos.interaction_repo import InteractionRepo
from app.repos.opportunity_repo import OpportunityRepo

router = APIRouter(prefix="/interactions", tags=["interactions"])
logger = logging.getLogger(__name__)

VALID_ACTIONS = {"view", "dwell", "click_source", "dismiss", "star"}
HIGH_SIGNAL_ACTIONS = {"click_source", "star"}
BATCH_THRESHOLD = 10


class RecordInteractionRequest(BaseModel):
    opportunity_id: uuid.UUID
    action: str  # view, dwell, click_source, dismiss
    metadata: dict | None = None  # {duration_ms, dismiss_reason, source_url}


@router.post("", status_code=201)
async def record_interaction(
    body: RecordInteractionRequest,
    background_tasks: BackgroundTasks,
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: InteractionRepo = Depends(get_interaction_repo),
    opportunity_repo: OpportunityRepo = Depends(get_opportunity_repo),
):
    if body.action not in VALID_ACTIONS:
        raise HTTPException(400, f"Invalid action. Must be one of: {VALID_ACTIONS}")

    opp = await opportunity_repo.get_by_id_for_user(body.opportunity_id, user_id)
    if not opp:
        raise HTTPException(404, "Opportunity not found")

    interaction = await repo.create(
        user_id=user_id,
        opportunity_id=body.opportunity_id,
        action=body.action,
        metadata=body.metadata,
    )

    # High-signal real-time reinforcement (no LLM)
    if body.action in HIGH_SIGNAL_ACTIONS and opp.category:
        background_tasks.add_task(
            _reinforce_from_action, user_id, opp.category, opp.title, body.action
        )

    # Check if batch threshold met
    background_tasks.add_task(_check_batch_threshold, user_id)

    return {"id": str(interaction.id), "action": interaction.action}


async def _reinforce_from_action(
    user_id: uuid.UUID, category: str, title: str, action: str
) -> None:
    """Background task: reinforce existing facts matching the opportunity category."""
    from app.models.database import async_session
    from app.repos.fact_repo import FactRepo
    from app.repos.interaction_repo import InteractionRepo
    from app.services.implicit_learner import ImplicitLearner
    from app.llm import get_llm_provider
    from app.api.deps import get_embedding_provider

    try:
        async with async_session() as session:
            learner = ImplicitLearner(
                llm=get_llm_provider(),
                fact_repo=FactRepo(session),
                interaction_repo=InteractionRepo(session),
                embedding_provider=get_embedding_provider(),
            )
            await learner.reinforce_from_action(user_id, category, title, action)
    except Exception as e:
        logger.warning(f"Background reinforcement failed: {e}")


async def _check_batch_threshold(user_id: uuid.UUID) -> None:
    """Background task: check if unprocessed interactions >= threshold and trigger batch."""
    from app.models.database import async_session
    from app.repos.fact_repo import FactRepo
    from app.repos.interaction_repo import InteractionRepo
    from app.repos.user_repo import UserRepo
    from app.services.implicit_learner import ImplicitLearner
    from app.services.fact_consolidator import FactConsolidator
    from app.services.narrative_generator import NarrativeGenerator
    from app.repos.preference_repo import PreferenceRepo
    from app.llm import get_llm_provider

    try:
        async with async_session() as session:
            interaction_repo = InteractionRepo(session)
            count = await interaction_repo.count_unprocessed_for_learning(user_id)
            if count < BATCH_THRESHOLD:
                return

            user = await UserRepo(session).get_by_id(user_id)
            from app.config import DEFAULT_LANGUAGE
            language = user.language if user and user.language else DEFAULT_LANGUAGE

            llm = get_llm_provider()
            fact_repo = FactRepo(session)
            consolidator = FactConsolidator(llm=llm, fact_repo=fact_repo)
            learner = ImplicitLearner(
                llm=llm,
                fact_repo=fact_repo,
                interaction_repo=interaction_repo,
                consolidator=consolidator,
            )
            created = await learner.batch_analyze(user_id, language=language)
            if created:
                try:
                    pref_repo = PreferenceRepo(session)
                    narrator = NarrativeGenerator(llm=llm, fact_repo=fact_repo, preference_repo=pref_repo)
                    summary = await narrator.generate(user_id, language=language)
                    await pref_repo.update_narrative(summary, user_id=user_id)
                    logger.info(f"Narrative refreshed after implicit learning for user {user_id}")
                except Exception as narr_err:
                    logger.warning(f"Narrative refresh after batch learning failed: {narr_err}")
    except Exception as e:
        logger.warning(f"Background batch analysis failed: {e}")
