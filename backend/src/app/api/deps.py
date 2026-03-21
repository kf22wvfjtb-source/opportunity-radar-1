from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.database import get_db
from app.repos.raw_post_repo import RawPostRepo
from app.repos.opportunity_repo import OpportunityRepo
from app.repos.report_repo import ReportRepo
from app.repos.source_repo import SourceRepo
from app.repos.preference_repo import PreferenceRepo
from app.repos.feedback_repo import FeedbackRepo
from app.repos.opportunity_link_repo import OpportunityLinkRepo
from app.repos.user_repo import UserRepo
from app.repos.note_repo import NoteRepo
from app.repos.notification_repo import NotificationRepo
from app.repos.fact_repo import FactRepo
from app.repos.opportunity_snapshot_repo import OpportunitySnapshotRepo
from app.repos.pipeline_run_repo import PipelineRunRepo
from app.repos.invite_code_repo import InviteCodeRepo
from app.repos.feedback_submission_repo import FeedbackSubmissionRepo


async def get_raw_post_repo(db: AsyncSession = Depends(get_db)) -> RawPostRepo:
    return RawPostRepo(db)


async def get_opportunity_repo(db: AsyncSession = Depends(get_db)) -> OpportunityRepo:
    return OpportunityRepo(db)


async def get_report_repo(db: AsyncSession = Depends(get_db)) -> ReportRepo:
    return ReportRepo(db)


async def get_source_repo(db: AsyncSession = Depends(get_db)) -> SourceRepo:
    return SourceRepo(db)


async def get_preference_repo(db: AsyncSession = Depends(get_db)) -> PreferenceRepo:
    return PreferenceRepo(db)


async def get_feedback_repo(db: AsyncSession = Depends(get_db)) -> FeedbackRepo:
    return FeedbackRepo(db)


async def get_opportunity_link_repo(db: AsyncSession = Depends(get_db)) -> OpportunityLinkRepo:
    return OpportunityLinkRepo(db)


async def get_user_repo(db: AsyncSession = Depends(get_db)) -> UserRepo:
    return UserRepo(db)


async def get_note_repo(db: AsyncSession = Depends(get_db)) -> NoteRepo:
    return NoteRepo(db)


async def get_notification_repo(db: AsyncSession = Depends(get_db)) -> NotificationRepo:
    return NotificationRepo(db)


async def get_fact_repo(db: AsyncSession = Depends(get_db)) -> FactRepo:
    return FactRepo(db)


async def get_opportunity_snapshot_repo(db: AsyncSession = Depends(get_db)) -> OpportunitySnapshotRepo:
    return OpportunitySnapshotRepo(db)


async def get_pipeline_run_repo(db: AsyncSession = Depends(get_db)) -> PipelineRunRepo:
    return PipelineRunRepo(db)


async def get_invite_code_repo(db: AsyncSession = Depends(get_db)) -> InviteCodeRepo:
    return InviteCodeRepo(db)


async def get_interaction_repo(db: AsyncSession = Depends(get_db)):
    from app.repos.interaction_repo import InteractionRepo
    return InteractionRepo(db)


async def get_translation_service(db: AsyncSession = Depends(get_db)):
    from app.llm import get_llm_provider
    from app.services.translator import TranslationService

    llm = get_llm_provider()
    return TranslationService(llm=llm, session=db)


from app.repos.opportunity_embedding_repo import OpportunityEmbeddingRepo


async def get_opportunity_embedding_repo(db: AsyncSession = Depends(get_db)) -> OpportunityEmbeddingRepo:
    return OpportunityEmbeddingRepo(db)


def get_embedding_provider():
    from app.llm.embedding_provider import EmbeddingProvider
    from app.config import settings
    return EmbeddingProvider(
        api_key=settings.qwen_api_key,
        base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        model=settings.embedding_model,
        dim=settings.embedding_dim,
        batch_size=settings.embedding_batch_size,
        concurrency=settings.embedding_concurrency,
    )


async def get_feedback_submission_repo(db: AsyncSession = Depends(get_db)) -> FeedbackSubmissionRepo:
    return FeedbackSubmissionRepo(db)
