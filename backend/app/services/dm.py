import json
from uuid import UUID

from sqlalchemy.orm import Session

from .. import models, schemas
from ..config import Settings, get_settings
from .llm import LLMService
from .memory import MemoryService


class DMService:
    def __init__(self, llm_service: LLMService, memory_service: MemoryService, settings: Settings | None = None) -> None:
        self.llm_service = llm_service
        self.memory_service = memory_service
        self.settings = settings or get_settings()

    def respond(self, db: Session, request: schemas.DMRespondRequest) -> schemas.DMResponse:
        recent_events = self.memory_service.recent_events(
            db,
            campaign_id=request.campaign_id,
            session_id=request.session_id,
        )
        memories = self.memory_service.search_memories(
            db,
            campaign_id=request.campaign_id,
            session_id=request.session_id,
            query=self._memory_query(request, recent_events),
        )
        prompt_context = schemas.PromptContext(recent_events=recent_events, memories=memories)
        system_prompt = self._system_prompt()
        user_prompt = self._user_prompt(request, prompt_context)
        structured, latency_ms, raw_payload, models_used = self.llm_service.generate_dm_turn(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
        )
        player_event = self.memory_service.record_event(
            db,
            campaign_id=request.campaign_id,
            session_id=request.session_id,
            event_type="player_action",
            actor_name=request.player_name,
            content=request.player_action,
            summary=request.scene_summary,
            payload=request.additional_context,
        )
        dm_event = self.memory_service.record_event(
            db,
            campaign_id=request.campaign_id,
            session_id=request.session_id,
            event_type="dm_response",
            actor_name="Dungeon Master",
            content=structured.narration,
            summary=structured.event_summary,
            payload={"actions": [action.model_dump() for action in structured.actions]},
        )
        memory_ids = self._persist_memory_candidates(
            db=db,
            campaign_id=request.campaign_id,
            session_id=request.session_id,
            candidates=structured.memory_candidates,
            event_summary=structured.event_summary,
        )
        for model_name in models_used:
            self.memory_service.record_model_run(
                db,
                campaign_id=request.campaign_id,
                session_id=request.session_id,
                model_name=model_name,
                purpose="dm_turn",
                latency_ms=latency_ms,
                request_payload={
                    "system_prompt": system_prompt,
                    "user_prompt": user_prompt,
                    "player_event_id": str(player_event.id),
                },
                response_payload=raw_payload,
            )
        db.commit()
        return schemas.DMResponse(
            narration=structured.narration,
            reasoning_summary=structured.reasoning_summary,
            event_summary=structured.event_summary,
            actions=structured.actions,
            memory_ids=memory_ids,
            models_used=models_used,
            latency_ms=latency_ms,
            prompt_context=prompt_context,
        )

    def respond_from_foundry(self, db: Session, request: schemas.FoundryRespondRequest) -> schemas.DMResponse:
        scene_summary = self._foundry_scene_summary(request.scene, request.chat_history)
        dm_request = schemas.DMRespondRequest(
            campaign_id=request.campaign_id,
            session_id=request.session_id,
            player_name=request.player_name,
            player_action=request.player_action,
            scene_summary=scene_summary,
            additional_context={
                **request.additional_context,
                "scene": request.scene.model_dump() if request.scene else None,
                "chat_history": request.chat_history,
            },
        )
        return self.respond(db, dm_request)

    def evaluate_turn(
        self,
        *,
        request: schemas.DMRespondRequest,
        reasoning_model: str,
        narration_model: str,
    ) -> tuple[schemas.DMStructuredOutput, int]:
        prompt_context = schemas.PromptContext(recent_events=[], memories=[])
        structured, latency_ms, _, _ = self.llm_service.generate_dm_turn(
            system_prompt=self._system_prompt(),
            user_prompt=self._user_prompt(request, prompt_context),
            reasoning_model=reasoning_model,
            narration_model=narration_model,
        )
        return structured, latency_ms

    def _persist_memory_candidates(
        self,
        *,
        db: Session,
        campaign_id: UUID,
        session_id: UUID | None,
        candidates: list[str],
        event_summary: str,
    ) -> list[UUID]:
        memory_ids: list[UUID] = []
        items = candidates[:3]
        if event_summary and event_summary not in items:
            items = [event_summary, *items]
        for item in items[:3]:
            normalized = item.strip()
            if not normalized:
                continue
            memory = self.memory_service.create_memory(
                db,
                schemas.MemoryCreate(
                    campaign_id=campaign_id,
                    session_id=session_id,
                    memory_type="session_summary",
                    title=self._memory_title(normalized),
                    content=normalized,
                    importance=0.7,
                    payload={"source": "dm_turn"},
                ),
            )
            memory_ids.append(memory.id)
        return memory_ids

    @staticmethod
    def _memory_title(content: str) -> str:
        compact = " ".join(content.split())
        return compact[:80] if len(compact) > 80 else compact

    @staticmethod
    def _memory_query(request: schemas.DMRespondRequest, recent_events: list[schemas.EventContext]) -> str:
        event_text = "\n".join(event.content for event in recent_events[-3:])
        return f"Player: {request.player_name or 'Unknown'}\nAction: {request.player_action}\nScene: {request.scene_summary or ''}\nRecent events: {event_text}"

    @staticmethod
    def _foundry_scene_summary(scene: schemas.FoundrySceneContext | None, chat_history: list[str]) -> str | None:
        if scene is None and not chat_history:
            return None
        scene_payload = scene.model_dump() if scene else {}
        return json.dumps({"scene": scene_payload, "chat_history": chat_history[-10:]}, ensure_ascii=False)

    @staticmethod
    def _system_prompt() -> str:
        return (
            "You are an expert Dungeon Master running a Dungeons & Dragons campaign. "
            "Stay grounded in provided world state, recent events, and memory. "
            "Do not invent facts that contradict the context. "
            "Return a JSON object with keys: reasoning_summary, narration, event_summary, actions, memory_candidates. "
            "Actions must be an array of objects with action_type, description, payload. "
            "Memory_candidates must be short durable facts worth storing."
        )

    @staticmethod
    def _user_prompt(request: schemas.DMRespondRequest, prompt_context: schemas.PromptContext) -> str:
        recent_events = [event.model_dump(mode="json") for event in prompt_context.recent_events]
        memories = [memory.model_dump(mode="json") for memory in prompt_context.memories]
        payload = {
            "campaign_id": str(request.campaign_id),
            "session_id": str(request.session_id) if request.session_id else None,
            "player_name": request.player_name,
            "player_action": request.player_action,
            "scene_summary": request.scene_summary,
            "additional_context": request.additional_context,
            "recent_events": recent_events,
            "memories": memories,
        }
        return json.dumps(payload, ensure_ascii=False, indent=2)
