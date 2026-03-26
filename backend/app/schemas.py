from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class CampaignCreate(BaseModel):
    name: str
    description: str | None = None
    system: str = "dnd5e"


class CampaignRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    description: str | None
    system: str
    created_at: datetime


class SessionCreate(BaseModel):
    campaign_id: UUID
    name: str
    summary: str | None = None


class SessionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    campaign_id: UUID
    name: str
    summary: str | None
    created_at: datetime


class MemoryCreate(BaseModel):
    campaign_id: UUID
    session_id: UUID | None = None
    entity_id: UUID | None = None
    memory_type: str = "world"
    title: str
    content: str
    importance: float = Field(default=0.5, ge=0.0, le=1.0)
    payload: dict[str, Any] = Field(default_factory=dict)


class MemoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    campaign_id: UUID
    session_id: UUID | None
    entity_id: UUID | None
    memory_type: str
    title: str
    content: str
    importance: float
    payload: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class MemorySearchResult(BaseModel):
    id: UUID
    title: str
    content: str
    memory_type: str
    importance: float
    score: float


class EventContext(BaseModel):
    id: UUID
    event_type: str
    actor_name: str | None
    content: str
    summary: str | None
    created_at: datetime


class FoundryActorContext(BaseModel):
    name: str
    actor_type: str | None = None
    selected: bool = False


class FoundrySceneContext(BaseModel):
    scene_id: str | None = None
    scene_name: str | None = None
    scene_description: str | None = None
    actors: list[FoundryActorContext] = Field(default_factory=list)


class DMAction(BaseModel):
    action_type: str
    description: str
    payload: dict[str, Any] = Field(default_factory=dict)


class PromptContext(BaseModel):
    recent_events: list[EventContext] = Field(default_factory=list)
    memories: list[MemorySearchResult] = Field(default_factory=list)


class DMRespondRequest(BaseModel):
    campaign_id: UUID
    session_id: UUID | None = None
    player_name: str | None = None
    player_action: str
    scene_summary: str | None = None
    additional_context: dict[str, Any] = Field(default_factory=dict)


class FoundryRespondRequest(BaseModel):
    campaign_id: UUID
    session_id: UUID | None = None
    player_name: str | None = None
    player_action: str
    scene: FoundrySceneContext | None = None
    chat_history: list[str] = Field(default_factory=list)
    additional_context: dict[str, Any] = Field(default_factory=dict)


class DMStructuredOutput(BaseModel):
    reasoning_summary: str
    narration: str
    event_summary: str
    actions: list[DMAction] = Field(default_factory=list)
    memory_candidates: list[str] = Field(default_factory=list)


class DMResponse(BaseModel):
    narration: str
    reasoning_summary: str
    event_summary: str
    actions: list[DMAction] = Field(default_factory=list)
    memory_ids: list[UUID] = Field(default_factory=list)
    models_used: list[str] = Field(default_factory=list)
    latency_ms: int
    prompt_context: PromptContext


class ToolContract(BaseModel):
    name: str
    description: str
    input_schema: dict[str, Any]


class EvalScenario(BaseModel):
    name: str
    player_action: str
    scene_summary: str | None = None
    player_name: str | None = None
    additional_context: dict[str, Any] = Field(default_factory=dict)


class EvalRunRequest(BaseModel):
    campaign_id: UUID | None = None
    session_id: UUID | None = None
    models: list[str] = Field(default_factory=list)
    scenarios: list[EvalScenario] = Field(default_factory=list)


class EvalResult(BaseModel):
    scenario_name: str
    model: str
    narration: str
    reasoning_summary: str
    latency_ms: int


class EvalRunResponse(BaseModel):
    results: list[EvalResult]
    average_latency_ms: dict[str, float]


class ProviderStatusResponse(BaseModel):
    provider: str
    reachable: bool
    base_url: str
    available_models: list[str] = Field(default_factory=list)
    detail: str | None = None


class HealthResponse(BaseModel):
    status: str
    app_name: str
    database: str
    ollama_base_url: str
    reasoning_model: str
    narration_model: str
