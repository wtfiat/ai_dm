from collections import defaultdict

from .. import schemas
from ..config import Settings, get_settings
from .dm import DMService


class EvaluationService:
    def __init__(self, dm_service: DMService, settings: Settings | None = None) -> None:
        self.dm_service = dm_service
        self.settings = settings or get_settings()

    def run(self, request: schemas.EvalRunRequest) -> schemas.EvalRunResponse:
        scenarios = request.scenarios or self._default_scenarios()
        models = request.models or self.settings.eval_models
        results: list[schemas.EvalResult] = []
        latency_index: dict[str, list[int]] = defaultdict(list)
        for model_name in models:
            for scenario in scenarios:
                structured, latency_ms = self.dm_service.evaluate_turn(
                    request=schemas.DMRespondRequest(
                        campaign_id=request.campaign_id or self._zero_uuid(),
                        session_id=request.session_id,
                        player_name=scenario.player_name,
                        player_action=scenario.player_action,
                        scene_summary=scenario.scene_summary,
                        additional_context=scenario.additional_context,
                    ),
                    reasoning_model=model_name,
                    narration_model=model_name,
                )
                results.append(
                    schemas.EvalResult(
                        scenario_name=scenario.name,
                        model=model_name,
                        narration=structured.narration,
                        reasoning_summary=structured.reasoning_summary,
                        latency_ms=latency_ms,
                    )
                )
                latency_index[model_name].append(latency_ms)
        average_latency_ms = {
            model: round(sum(latencies) / len(latencies), 2) if latencies else 0.0
            for model, latencies in latency_index.items()
        }
        return schemas.EvalRunResponse(results=results, average_latency_ms=average_latency_ms)

    @staticmethod
    def _default_scenarios() -> list[schemas.EvalScenario]:
        return [
            schemas.EvalScenario(
                name="Tavern negotiation",
                player_name="Aria",
                player_action="I offer the innkeeper 5 gold for information about the missing caravan.",
                scene_summary="The party is in a crowded frontier tavern at dusk, searching for leads about a missing caravan.",
            ),
            schemas.EvalScenario(
                name="Dungeon caution",
                player_name="Brom",
                player_action="I inspect the suspicious stone tile for traps before anyone steps on it.",
                scene_summary="The party stands in a torchlit crypt corridor with signs of old mechanical traps.",
            ),
            schemas.EvalScenario(
                name="NPC reaction",
                player_name="Selene",
                player_action="I tell the village elder that we found the relic hidden under the chapel.",
                scene_summary="The village elder has been anxious about an ancient relic tied to local omens.",
            ),
        ]

    @staticmethod
    def _zero_uuid():
        from uuid import UUID

        return UUID("00000000-0000-0000-0000-000000000000")
