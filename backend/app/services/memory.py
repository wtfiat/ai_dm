from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import desc, or_, select
from sqlalchemy.orm import Session

from .. import models, schemas
from ..config import Settings, get_settings
from .llm import LLMService


class MemoryService:
    def __init__(self, llm_service: LLMService, settings: Settings | None = None) -> None:
        self.llm_service = llm_service
        self.settings = settings or get_settings()

    def create_memory(self, db: Session, payload: schemas.MemoryCreate) -> models.Memory:
        memory = models.Memory(
            campaign_id=payload.campaign_id,
            session_id=payload.session_id,
            entity_id=payload.entity_id,
            memory_type=payload.memory_type,
            title=payload.title,
            content=payload.content,
            importance=payload.importance,
            payload=payload.payload,
        )
        db.add(memory)
        db.flush()
        embedding_vector = self.llm_service.create_embedding(f"{payload.title}\n\n{payload.content}")
        db.add(
            models.EmbeddingRecord(
                memory_id=memory.id,
                model_name=self.settings.embedding_model,
                dimension=self.settings.embedding_dimension,
                embedding=embedding_vector,
            )
        )
        return memory

    def search_memories(
        self,
        db: Session,
        *,
        campaign_id: UUID,
        session_id: UUID | None,
        query: str,
        limit: int | None = None,
    ) -> list[schemas.MemorySearchResult]:
        embedding_vector = self.llm_service.create_embedding(query)
        distance_expr = models.EmbeddingRecord.embedding.cosine_distance(embedding_vector)
        stmt = (
            select(models.Memory, distance_expr.label("distance"))
            .join(models.EmbeddingRecord, models.EmbeddingRecord.memory_id == models.Memory.id)
            .where(models.Memory.campaign_id == campaign_id)
        )
        if session_id is not None:
            stmt = stmt.where(or_(models.Memory.session_id == session_id, models.Memory.session_id.is_(None)))
        stmt = stmt.order_by(distance_expr).limit(limit or self.settings.memory_limit)
        rows = db.execute(stmt).all()
        results: list[schemas.MemorySearchResult] = []
        for memory, distance in rows:
            similarity = max(0.0, 1.0 - float(distance))
            results.append(
                schemas.MemorySearchResult(
                    id=memory.id,
                    title=memory.title,
                    content=memory.content,
                    memory_type=memory.memory_type,
                    importance=memory.importance,
                    score=round(similarity, 4),
                )
            )
        return results

    def recent_events(
        self,
        db: Session,
        *,
        campaign_id: UUID,
        session_id: UUID | None,
        limit: int | None = None,
    ) -> list[schemas.EventContext]:
        stmt = select(models.Event).where(models.Event.campaign_id == campaign_id)
        if session_id is not None:
            stmt = stmt.where(or_(models.Event.session_id == session_id, models.Event.session_id.is_(None)))
        stmt = stmt.order_by(desc(models.Event.created_at)).limit(limit or self.settings.recent_event_limit)
        events = list(reversed(db.scalars(stmt).all()))
        return [
            schemas.EventContext(
                id=event.id,
                event_type=event.event_type,
                actor_name=event.actor_name,
                content=event.content,
                summary=event.summary,
                created_at=event.created_at,
            )
            for event in events
        ]

    def record_event(
        self,
        db: Session,
        *,
        campaign_id: UUID,
        session_id: UUID | None,
        event_type: str,
        actor_name: str | None,
        content: str,
        summary: str | None,
        payload: dict,
    ) -> models.Event:
        event = models.Event(
            campaign_id=campaign_id,
            session_id=session_id,
            event_type=event_type,
            actor_name=actor_name,
            content=content,
            summary=summary,
            payload=payload,
        )
        db.add(event)
        db.flush()
        return event

    def record_model_run(
        self,
        db: Session,
        *,
        campaign_id: UUID | None,
        session_id: UUID | None,
        model_name: str,
        purpose: str,
        latency_ms: int,
        request_payload: dict,
        response_payload: dict,
    ) -> models.ModelRun:
        model_run = models.ModelRun(
            campaign_id=campaign_id,
            session_id=session_id,
            model_name=model_name,
            purpose=purpose,
            latency_ms=latency_ms,
            request_payload=request_payload,
            response_payload=response_payload,
        )
        db.add(model_run)
        db.flush()
        return model_run

    @staticmethod
    def has_campaign(db: Session, campaign_id: UUID) -> bool:
        return db.get(models.Campaign, campaign_id) is not None

    @staticmethod
    def has_session(db: Session, session_id: UUID | None, campaign_id: UUID | None = None) -> bool:
        if session_id is None:
            return True
        session = db.get(models.CampaignSession, session_id)
        if session is None:
            return False
        if campaign_id is not None and session.campaign_id != campaign_id:
            return False
        return True

    @staticmethod
    def list_tool_contracts() -> Sequence[schemas.ToolContract]:
        return [
            schemas.ToolContract(
                name="lookup_campaign_memory",
                description="Retrieve campaign and session memories using vector search.",
                input_schema={"query": "string", "campaign_id": "uuid", "session_id": "uuid|null", "limit": "integer"},
            ),
            schemas.ToolContract(
                name="record_event",
                description="Persist a player or DM event into the campaign timeline.",
                input_schema={"campaign_id": "uuid", "session_id": "uuid|null", "event_type": "string", "content": "string"},
            ),
            schemas.ToolContract(
                name="create_memory",
                description="Store durable campaign knowledge and embed it for future retrieval.",
                input_schema={"campaign_id": "uuid", "title": "string", "content": "string", "memory_type": "string"},
            ),
            schemas.ToolContract(
                name="generate_dm_response",
                description="Generate a structured DM turn grounded in retrieved state and memory.",
                input_schema={"campaign_id": "uuid", "session_id": "uuid|null", "player_action": "string"},
            ),
        ]
