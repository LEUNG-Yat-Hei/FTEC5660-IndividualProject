import type { Attachment, ChatMethod, Conversation, HighchartsProduct, Message, Role } from "./types";
import { apiFetch } from "@/components/auth/api";

interface ChatQueryResponse {
  request_id: string;
  message: string;
  model: string;
  attachments: Array<{
    filename: string;
    content_type: string | null;
  }>;
}

export interface ChatStreamEvent {
  type: string;
  conversation_id?: string;
  tool_name?: string;
  message?: string;
  response?: string;
  content?: string;
  chart_title?: string;
  chart_product?: HighchartsProduct;
  chart_config?: Record<string, unknown>;
}

function isStreamEvent(value: unknown): value is Record<string, unknown> & { type: string } {
  return (
    typeof value === "object" &&
    value !== null &&
    "type" in value &&
    typeof value.type === "string"
  );
}

function getMarkdownText(value: unknown): string | undefined {
  if (typeof value === "string") return value;
  if (!Array.isArray(value)) return undefined;

  const text = value
    .map((block) => {
      if (typeof block === "string") return block;
      if (
        typeof block === "object" &&
        block !== null &&
        "type" in block &&
        block.type === "text" &&
        "text" in block &&
        typeof block.text === "string"
      ) {
        return block.text;
      }
      return "";
    })
    .join("");

  return text || undefined;
}

function getHighchartsProduct(value: unknown): HighchartsProduct | undefined {
  return value === "core" || value === "stock" || value === "maps" || value === "gantt"
    ? value
    : undefined;
}

function getHighchartsConfig(value: unknown): Record<string, unknown> | undefined {
  return typeof value === "object" && value !== null && !Array.isArray(value)
    ? value as Record<string, unknown>
    : undefined;
}

interface ConversationMessageResponse {
  id: string;
  role: Role;
  content: string;
  created_at: string;
}

export class AgentUnavailableError extends Error {}

export async function fetchDefaultChatMethod(): Promise<ChatMethod> {
  const response = await apiFetch("/api/chat/config", { cache: "no-store" });
  if (!response.ok) {
    throw new Error(`Chat configuration request failed with status ${response.status}`);
  }
  const config: unknown = await response.json();
  if (
    typeof config !== "object" || config === null || !("default_method" in config)
    || (config.default_method !== "general" && config.default_method !== "llm_compiler")
  ) {
    throw new Error("Chat configuration returned an invalid method.");
  }
  return config.default_method;
}

export async function fetchConversations(): Promise<Conversation[]> {
  const response = await apiFetch("/api/conversations", { cache: "no-store" });
  if (!response.ok) {
    throw new Error(`Conversations API request failed with status ${response.status}`);
  }

  const conversations = (await response.json()) as Conversation[];
  return conversations.sort(
    (first, second) => new Date(second.updated_at).getTime() - new Date(first.updated_at).getTime(),
  );
}

export async function fetchConversationMessages(conversationId: string): Promise<Message[]> {
  const response = await apiFetch(`/api/${encodeURIComponent(conversationId)}`, { cache: "no-store" });
  if (!response.ok) {
    throw new Error(`Conversation messages API request failed with status ${response.status}`);
  }

  const messages = (await response.json()) as ConversationMessageResponse[];
  return messages.map((message) => ({
    id: message.id,
    role: message.role,
    content: message.content,
    attachments: [],
    createdAt: new Date(message.created_at).getTime(),
  }));
}

export async function sendChatQuery(
  query: string,
  attachments: Attachment[],
  model: string,
  method: ChatMethod,
  conversationId: string | null,
  onStreamEvent?: (event: ChatStreamEvent) => void,
): Promise<ChatQueryResponse | null> {
  const formData = new FormData();
  formData.append("query", query);
  formData.append("model", model);
  formData.append("method", method);

  for (const attachment of attachments) {
    if (attachment.file) {
      formData.append("files", attachment.file, attachment.name);
    }
  }

  const endpoint = conversationId
    ? `/api/${encodeURIComponent(conversationId)}/messages`
    : "/api/messages";
  const response = await apiFetch(endpoint, {
    method: "POST",
    body: formData,
  });

  if (!response.ok) {
    if (response.status === 503) {
      throw new AgentUnavailableError("The selected chat method is unavailable.");
    }
    throw new Error(`Chat API request failed with status ${response.status}`);
  }

  if (response.headers.get("content-type")?.startsWith("text/event-stream")) {
    const streamedResponse = await consumeEventStream(response, onStreamEvent);
    if (streamedResponse === null) {
      return null;
    }

    return {
      request_id: "",
      message: streamedResponse,
      model,
      attachments: [],
    };
  }

  return (await response.json()) as ChatQueryResponse;
}

async function consumeEventStream(
  response: Response,
  onStreamEvent?: (event: ChatStreamEvent) => void,
): Promise<string | null> {
  if (!response.body) {
    throw new Error("Chat API returned an empty event stream.");
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let completedResponse: string | null = null;

  function processEvent(rawEvent: string) {
    const data = rawEvent
      .split(/\r?\n/)
      .filter((line) => line.startsWith("data:"))
      .map((line) => line.slice("data:".length).trimStart())
      .join("\n");
    if (!data) return;

    const parsed: unknown = JSON.parse(data);
    if (!isStreamEvent(parsed)) {
      throw new Error("Chat API returned an invalid event.");
    }

    const content = getMarkdownText(parsed.content);
    const event: ChatStreamEvent = {
      type: parsed.type,
      ...(typeof parsed.conversation_id === "string" ? { conversation_id: parsed.conversation_id } : {}),
      ...(typeof parsed.tool_name === "string" ? { tool_name: parsed.tool_name } : {}),
      ...(typeof parsed.message === "string" ? { message: parsed.message } : {}),
      ...(typeof parsed.response === "string" ? { response: parsed.response } : {}),
      ...(content !== undefined ? { content } : {}),
      ...(typeof parsed.chart_title === "string" ? { chart_title: parsed.chart_title } : {}),
      ...(getHighchartsProduct(parsed.chart_product) !== undefined
        ? { chart_product: getHighchartsProduct(parsed.chart_product) }
        : {}),
      ...(getHighchartsConfig(parsed.chart_config) !== undefined
        ? { chart_config: getHighchartsConfig(parsed.chart_config) }
        : {}),
    };
    if (event.type === "error") {
      throw new Error(event.message ?? "Chat processing failed.");
    }
    if (event.type === "complete") {
      if (typeof event.response !== "string") {
        throw new Error("Chat API returned a completion event without a response.");
      }
      completedResponse = event.response;
    }

    onStreamEvent?.(event);
  }

  while (true) {
    const { done, value } = await reader.read();
    buffer += decoder.decode(value, { stream: !done });

    const events = buffer.split(/\r?\n\r?\n/);
    buffer = events.pop() ?? "";
    events.forEach(processEvent);

    if (done) {
      processEvent(buffer);
      return completedResponse;
    }
  }
}
