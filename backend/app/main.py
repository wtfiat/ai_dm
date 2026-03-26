from contextlib import asynccontextmanager
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from . import models, schemas
from .config import get_settings
from .db import get_db, init_db
from .services import DMService, EvaluationService, LLMService, MemoryService

settings = get_settings()
llm_service = LLMService(settings)
memory_service = MemoryService(llm_service=llm_service, settings=settings)
dm_service = DMService(llm_service=llm_service, memory_service=memory_service, settings=settings)
evaluation_service = EvaluationService(dm_service=dm_service, settings=settings)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title=settings.app_name, lifespan=lifespan, debug=settings.debug)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", response_model=schemas.HealthResponse)
def health(db: Session = Depends(get_db)) -> schemas.HealthResponse:
    try:
        db.execute(models.Base.metadata.tables["campaigns"].select().limit(1))
        database_status = "ok"
    except Exception:
        database_status = "unavailable"
    return schemas.HealthResponse(
        status="ok",
        app_name=settings.app_name,
        database=database_status,
        ollama_base_url=settings.ollama_base_url,
        reasoning_model=settings.reasoning_model,
        narration_model=settings.narration_model,
    )


@app.get("/api/v1/tools/contracts", response_model=list[schemas.ToolContract])
def tool_contracts() -> list[schemas.ToolContract]:
    return list(memory_service.list_tool_contracts())


@app.get("/api/v1/providers/ollama/status", response_model=schemas.ProviderStatusResponse)
def ollama_status() -> schemas.ProviderStatusResponse:
    return schemas.ProviderStatusResponse.model_validate(llm_service.ollama_status())


@app.post("/api/v1/campaigns", response_model=schemas.CampaignRead, status_code=201)
def create_campaign(payload: schemas.CampaignCreate, db: Session = Depends(get_db)) -> schemas.CampaignRead:
    campaign = models.Campaign(name=payload.name, description=payload.description, system=payload.system)
    db.add(campaign)
    db.commit()
    db.refresh(campaign)
    return schemas.CampaignRead.model_validate(campaign)


@app.get("/api/v1/campaigns", response_model=list[schemas.CampaignRead])
def list_campaigns(db: Session = Depends(get_db)) -> list[schemas.CampaignRead]:
    campaigns = db.query(models.Campaign).order_by(models.Campaign.created_at.desc()).all()
    return [schemas.CampaignRead.model_validate(campaign) for campaign in campaigns]


@app.post("/api/v1/sessions", response_model=schemas.SessionRead, status_code=201)
def create_session(payload: schemas.SessionCreate, db: Session = Depends(get_db)) -> schemas.SessionRead:
    if not memory_service.has_campaign(db, payload.campaign_id):
        raise HTTPException(status_code=404, detail="Campaign not found")
    session = models.CampaignSession(campaign_id=payload.campaign_id, name=payload.name, summary=payload.summary)
    db.add(session)
    db.commit()
    db.refresh(session)
    return schemas.SessionRead.model_validate(session)


@app.get("/api/v1/campaigns/{campaign_id}/sessions", response_model=list[schemas.SessionRead])
def list_sessions(campaign_id: UUID, db: Session = Depends(get_db)) -> list[schemas.SessionRead]:
    if not memory_service.has_campaign(db, campaign_id):
        raise HTTPException(status_code=404, detail="Campaign not found")
    sessions = (
        db.query(models.CampaignSession)
        .filter(models.CampaignSession.campaign_id == campaign_id)
        .order_by(models.CampaignSession.created_at.desc())
        .all()
    )
    return [schemas.SessionRead.model_validate(session) for session in sessions]


@app.post("/api/v1/memories", response_model=schemas.MemoryRead, status_code=201)
def create_memory(payload: schemas.MemoryCreate, db: Session = Depends(get_db)) -> schemas.MemoryRead:
    if not memory_service.has_campaign(db, payload.campaign_id):
        raise HTTPException(status_code=404, detail="Campaign not found")
    if not memory_service.has_session(db, payload.session_id, payload.campaign_id):
        raise HTTPException(status_code=404, detail="Session not found")
    memory = memory_service.create_memory(db, payload)
    db.commit()
    db.refresh(memory)
    return schemas.MemoryRead.model_validate(memory)


@app.post("/api/v1/respond", response_model=schemas.DMResponse)
def respond(payload: schemas.DMRespondRequest, db: Session = Depends(get_db)) -> schemas.DMResponse:
    if not memory_service.has_campaign(db, payload.campaign_id):
        raise HTTPException(status_code=404, detail="Campaign not found")
    if not memory_service.has_session(db, payload.session_id, payload.campaign_id):
        raise HTTPException(status_code=404, detail="Session not found")
    return dm_service.respond(db, payload)


@app.post("/api/v1/foundry/respond", response_model=schemas.DMResponse)
def foundry_respond(payload: schemas.FoundryRespondRequest, db: Session = Depends(get_db)) -> schemas.DMResponse:
    if not memory_service.has_campaign(db, payload.campaign_id):
        raise HTTPException(status_code=404, detail="Campaign not found")
    if not memory_service.has_session(db, payload.session_id, payload.campaign_id):
        raise HTTPException(status_code=404, detail="Session not found")
    return dm_service.respond_from_foundry(db, payload)


@app.post("/api/v1/evals/run", response_model=schemas.EvalRunResponse)
def run_evals(payload: schemas.EvalRunRequest) -> schemas.EvalRunResponse:
    return evaluation_service.run(payload)
