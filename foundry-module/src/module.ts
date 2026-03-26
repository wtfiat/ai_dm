declare const Hooks: any;
declare const game: any;
declare const ChatMessage: any;
declare const ui: any;
declare const canvas: any;

const MODULE_ID = "ai-dm-bridge";
const COMMAND_PREFIX = "/aidm";

Hooks.once("init", () => {
  game.settings.register(MODULE_ID, "backendUrl", {
    name: "AI DM Backend URL",
    hint: "Base URL of the local AI DM backend service.",
    scope: "world",
    config: true,
    type: String,
    default: "http://127.0.0.1:8010"
  });

  game.settings.register(MODULE_ID, "campaignId", {
    name: "Campaign ID",
    hint: "Campaign UUID created by the AI DM backend.",
    scope: "world",
    config: true,
    type: String,
    default: ""
  });

  game.settings.register(MODULE_ID, "sessionId", {
    name: "Session ID",
    hint: "Optional session UUID created by the AI DM backend.",
    scope: "world",
    config: true,
    type: String,
    default: ""
  });

  game.settings.register(MODULE_ID, "chatHistoryLimit", {
    name: "Chat History Limit",
    hint: "How many recent chat messages to send with each AI DM request.",
    scope: "world",
    config: true,
    type: Number,
    default: 12
  });
});

Hooks.once("ready", () => {
  console.log(`${MODULE_ID} ready`);
});

Hooks.on("chatMessage", (_log: unknown, messageText: string) => {
  if (!messageText?.startsWith(COMMAND_PREFIX)) {
    return;
  }

  const prompt = messageText.slice(COMMAND_PREFIX.length).trim();
  if (!prompt) {
    ui.notifications.warn("Usage: /aidm <player action or prompt>");
    return false;
  }

  void sendPrompt(prompt);
  return false;
});

async function sendPrompt(playerAction: string): Promise<void> {
  const backendUrl = getSetting("backendUrl");
  const campaignId = getSetting("campaignId");
  const sessionId = normalizeOptional(getSetting("sessionId"));

  if (!backendUrl || !campaignId) {
    ui.notifications.error("Configure the AI DM backend URL and campaign ID in module settings.");
    return;
  }

  const payload = {
    campaign_id: campaignId,
    session_id: sessionId,
    player_name: game.user?.name ?? "Unknown Player",
    player_action: playerAction,
    scene: buildSceneContext(),
    chat_history: buildChatHistory(),
    additional_context: {
      world_id: game.world?.id ?? null,
      world_title: game.world?.title ?? null,
      system_id: game.system?.id ?? null,
      scene_viewed: game.scenes?.current?.id ?? null
    }
  };

  try {
    ui.notifications.info("AI DM is thinking...");
    const response = await fetch(`${stripTrailingSlash(backendUrl)}/api/v1/foundry/respond`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json"
      },
      body: JSON.stringify(payload)
    });

    if (!response.ok) {
      const errorText = await response.text();
      throw new Error(errorText || `Request failed with status ${response.status}`);
    }

    const result = await response.json();
    await ChatMessage.create({
      user: game.user?.id,
      speaker: {
        alias: "AI Dungeon Master"
      },
      content: renderResponse(result)
    });
  } catch (error) {
    console.error(`${MODULE_ID} request failed`, error);
    ui.notifications.error("AI DM request failed. Check the browser console and backend logs.");
  }
}

function buildSceneContext(): Record<string, unknown> {
  const viewedScene = game.scenes?.viewed;
  const controlledTokens = (canvas?.tokens?.controlled ?? []).map((token: any) => ({
    name: token.actor?.name ?? token.name ?? "Unknown",
    actor_type: token.actor?.type ?? null,
    selected: true
  }));
  return {
    scene_id: viewedScene?.id ?? null,
    scene_name: viewedScene?.name ?? null,
    scene_description: viewedScene?.description ?? null,
    actors: controlledTokens
  };
}

function buildChatHistory(): string[] {
  const limit = Number(getSetting("chatHistoryLimit") || 12);
  const contents = (game.messages?.contents ?? []).slice(-limit);
  return contents
    .map((message: any) => {
      const alias = message.speaker?.alias || message.alias || "Unknown";
      const text = typeof message.content === "string" ? stripHtml(message.content) : "";
      return `${alias}: ${text}`;
    })
    .filter((entry: string) => entry.trim().length > 0);
}

function renderResponse(result: any): string {
  const narration = result?.narration ?? "";
  const actions = Array.isArray(result?.actions) ? result.actions : [];
  const latency = result?.latency_ms ? `<p><em>Latency: ${result.latency_ms}ms</em></p>` : "";
  const actionHtml = actions.length
    ? `<hr><p><strong>Actions</strong></p><ul>${actions
        .map((action: any) => `<li><strong>${escapeHtml(action.action_type)}:</strong> ${escapeHtml(action.description)}</li>`)
        .join("")}</ul>`
    : "";
  return `<div><p>${escapeHtml(narration).replace(/\n/g, "<br>")}</p>${actionHtml}${latency}</div>`;
}

function getSetting(key: string): string {
  return String(game.settings.get(MODULE_ID, key) ?? "");
}

function normalizeOptional(value: string): string | null {
  const trimmed = value.trim();
  return trimmed.length > 0 ? trimmed : null;
}

function stripTrailingSlash(value: string): string {
  return value.replace(/\/+$/, "");
}

function stripHtml(value: string): string {
  const wrapper = document.createElement("div");
  wrapper.innerHTML = value;
  return wrapper.textContent || wrapper.innerText || "";
}

function escapeHtml(value: string): string {
  const wrapper = document.createElement("div");
  wrapper.innerText = value;
  return wrapper.innerHTML;
}
