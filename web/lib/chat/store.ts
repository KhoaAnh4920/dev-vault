import { getIngestDraft, removeFromVault, saveIngestDraft, ApiError } from "../client-api";
import { rememberOwnerState } from "../client-cache";
import type { IngestDraft, VaultEntry } from "../types";
import type { SendMode } from "./detect";
import { historyText, ingestOf, readyIngest, startedIngest, VAULT_CHANGED } from "./ingest";
import { SessionExpired, streamChat, streamIngest } from "./sse";
import { forgetChat, loadChat, saveChat } from "./storage";
import type { AssistantMessage, ChatEvent, ChatImage, ChatMessage, ChatRequest, IngestState, OpenArticle, UserMessage } from "./types";

export type ChatState = {
  threadId: string;
  open: boolean;
  article: OpenArticle | null;
  dismissedId: number | null;
  messages: ChatMessage[];
};

const SAVE_DELAY_MS = 400;
const SENT_MESSAGES = 24;
const MAX_CITED = 20;
const RECOVER_DELAY_MS = 3000;
const RECOVER_ATTEMPTS = 200;
const INITIAL: ChatState = { threadId: "", open: false, article: null, dismissedId: null, messages: [] };

let state = INITIAL;
let running: AbortController | null = null;
let saveTimer: ReturnType<typeof setTimeout> | null = null;
let hydrated = false;
const listeners = new Set<() => void>();

const newId = () => Array.from(crypto.getRandomValues(new Uint8Array(12)), (byte) => byte.toString(16).padStart(2, "0")).join("");

export const getChat = () => state;
export const getServerChat = () => INITIAL;

export function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => void listeners.delete(listener);
}

export function persistNow() {
  if (saveTimer) clearTimeout(saveTimer);
  saveTimer = null;
  if (!hydrated) return;
  const { threadId, open, dismissedId, messages } = state;
  saveChat({ threadId, open, dismissedId, messages });
}

function update(change: Partial<ChatState>) {
  state = { ...state, ...change };
  if (hydrated) saveTimer ??= setTimeout(persistNow, SAVE_DELAY_MS);
  listeners.forEach((listener) => listener());
}

export function hydrateChat() {
  if (hydrated) return;
  hydrated = true;
  const saved = loadChat();
  if (!saved) return;
  update(saved);
  const last = saved.messages.at(-1);
  if (last?.role === "assistant" && last.state === "interrupted" && last.ingest?.phase === "reading" && last.ingest.draftId) resume(last.id, last.ingest.draftId);
}

export function clearChat() {
  running?.abort();
  running = null;
  if (saveTimer) clearTimeout(saveTimer);
  saveTimer = null;
  hydrated = false;
  forgetChat();
  update({ threadId: "", open: false, dismissedId: null, messages: [] });
}

export const setOpen = (open: boolean) => update({ open });

export function setArticle(article: OpenArticle | null) {
  const changed = article !== null && article.id !== state.dismissedId;
  update({ article, dismissedId: changed ? null : state.dismissedId });
}

export const dismissArticle = () => update({ dismissedId: state.article?.id ?? null });

export const activeArticle = ({ article, dismissedId }: ChatState) =>
  article && article.id !== dismissedId ? article : null;

export const isStreaming = ({ messages }: ChatState) =>
  messages.some((message) => message.role === "assistant" && message.state === "streaming");

export function newConversation() {
  running?.abort();
  running = null;
  update({ threadId: "", messages: [], dismissedId: null });
}

function patchAnswer(id: string, change: (answer: AssistantMessage) => Partial<AssistantMessage>) {
  update({
    messages: state.messages.map((message) =>
      message.id === id && message.role === "assistant" ? { ...message, ...change(message) } : message,
    ),
  });
}

function eventChange(answer: AssistantMessage, event: ChatEvent): Partial<AssistantMessage> {
  if (event.type === "TOOL_CALL_START") return { content: "" };
  if (event.type === "TEXT_MESSAGE_CONTENT") {
    return { content: answer.content + event.delta, status: answer.ingest ? "" : answer.status };
  }
  const ingest = ingestOf(event);
  if (ingest) return { ingest };
  if (event.type === "RUN_FINISHED") return { state: "done" };
  if (event.type === "RUN_ERROR") return { state: "error", error: event.message };
  if (event.type !== "CUSTOM") return {};
  return event.name === "status" ? { status: event.value } : event.name === "cards" ? { cards: event.value } : {};
}

function citedItems(messages: ChatMessage[]): ChatRequest["forwardedProps"]["cited"] {
  const cards = messages.flatMap((message) => (message.role === "assistant" ? message.cards : []));
  const byId = new Map(cards.flatMap((card) => (card.itemId === null ? [] : [[card.itemId, card.title.slice(0, 300)] as const])));
  return [...byId].slice(-MAX_CITED).map(([itemId, title]) => ({ itemId, title }));
}

function failure(answer: AssistantMessage, error: unknown, signal: AbortSignal): Partial<AssistantMessage> {
  if (signal.aborted) return { state: "stopped" };
  if (error instanceof SessionExpired) return { state: "expired", error: "Phiên đăng nhập đã hết hạn." };
  if (answer.content) return { state: "interrupted" };
  return { state: "error", error: "Mất kết nối. Thử hỏi lại." };
}

function keepImageText(answerId: string, imageText: string) {
  const index = state.messages.findIndex((message) => message.id === answerId) - 1;
  const change = (message: ChatMessage, position: number): ChatMessage =>
    position === index && message.role === "user" ? { ...message, imageText } : message;
  update({ messages: state.messages.map(change) });
}

const answerOf = (id: string) =>
  state.messages.find((message): message is AssistantMessage => message.id === id && message.role === "assistant");

const wait = (delay: number, signal: AbortSignal) =>
  new Promise<void>((resolve) => {
    const timer = setTimeout(resolve, delay);
    signal.addEventListener("abort", () => (clearTimeout(timer), resolve()), { once: true });
  });

function recovered(draft: IngestDraft): Partial<AssistantMessage> {
  if (draft.status === "failed") return { state: "error", error: draft.error, status: "" };
  if (draft.outcome === "notice") return { state: "done", content: draft.message, status: "" };
  return { state: "done", status: draft.reading, ingest: readyIngest(draft) };
}

async function recover(answerId: string, draftId: string, signal: AbortSignal) {
  patchAnswer(answerId, () => ({ state: "streaming", status: "Đang đọc tiếp…" }));
  for (let attempt = 0; attempt < RECOVER_ATTEMPTS && !signal.aborted; attempt += 1) {
    try {
      const draft = await getIngestDraft(draftId, signal);
      if (draft.status !== "running") return patchAnswer(answerId, () => recovered(draft));
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) throw new SessionExpired();
      if (error instanceof ApiError && error.status === 410) break;
    }
    await wait(RECOVER_DELAY_MS, signal);
  }
  patchAnswer(answerId, () => ({ state: signal.aborted ? "stopped" : "interrupted", status: "" }));
}

async function follow(answerId: string, events: AsyncIterable<ChatEvent>, controller: AbortController) {
  try {
    for await (const event of events) {
      if (controller.signal.aborted) return;
      if (event.type === "CUSTOM" && event.name === "image_text") keepImageText(answerId, event.value);
      patchAnswer(answerId, (answer) => eventChange(answer, event));
    }
  } catch (error) {
    if (controller.signal.aborted || error instanceof SessionExpired || !answerOf(answerId)?.ingest?.draftId) throw error;
  }
}

async function consume(answerId: string, events: AsyncIterable<ChatEvent>, controller: AbortController) {
  try {
    await follow(answerId, events, controller);
    const answer = answerOf(answerId);
    if (answer?.state === "streaming" && answer.ingest?.phase === "reading" && answer.ingest.draftId && !controller.signal.aborted) {
      await recover(answerId, answer.ingest.draftId, controller.signal);
    }
    const unfinished = controller.signal.aborted ? "stopped" : "interrupted";
    patchAnswer(answerId, (current) => (current.state === "streaming" ? { state: unfinished } : {}));
  } catch (error) {
    patchAnswer(answerId, (answer) => failure(answer, error, controller.signal));
  } finally {
    if (running === controller) running = null;
    persistNow();
  }
}

async function* nothing(): AsyncGenerator<ChatEvent> {}

function resume(answerId: string, draftId: string) {
  running = new AbortController();
  patchAnswer(answerId, () => ({ state: "streaming", ingest: startedIngest(draftId) }));
  void consume(answerId, nothing(), running);
}

export type Outgoing = { text: string; images?: ChatImage[]; mode?: SendMode; itemId?: number | null };

function begin(question: string, itemId: number | null, images: ChatImage[]) {
  const threadId = state.threadId || newId();
  const asked: UserMessage = { id: newId(), role: "user", content: question, itemId, images };
  const answer: AssistantMessage = {
    id: newId(), role: "assistant", content: "", itemId, question, images, state: "streaming", status: "", error: "", cards: [], noteSaved: false,
  };
  const history = [...state.messages, asked];
  running = new AbortController();
  update({ threadId, messages: [...history, answer] });
  return { threadId, answer, history, controller: running };
}

function chatRequest(threadId: string, runId: string, history: ChatMessage[], asked: AssistantMessage): ChatRequest {
  const messages = history
    .map((message) => ({ role: message.role, content: historyText(message) }))
    .filter((message) => message.content)
    .slice(-SENT_MESSAGES);
  const imageIds = (asked.images ?? []).map((image) => image.id);
  return { threadId, runId, messages, forwardedProps: { itemId: asked.itemId, imageIds, cited: citedItems(history) } };
}

export function send({ text, images = [], mode = "chat", itemId = activeArticle(state)?.id ?? null }: Outgoing) {
  const question = text.trim();
  if ((!question && !images.length) || isStreaming(state)) return;
  const { threadId, answer, history, controller } = begin(question, mode === "ingest" ? null : itemId, images);
  if (mode === "chat") {
    void consume(answer.id, streamChat(chatRequest(threadId, answer.id, history, answer), controller.signal), controller);
    return;
  }
  patchAnswer(answer.id, () => ({ ingest: startedIngest("") }));
  const request = { threadId, runId: answer.id, text: question, imageIds: images.map((image) => image.id) };
  void consume(answer.id, streamIngest(request, controller.signal), controller);
}

export const ask = (text: string, itemId?: number | null) => send({ text, itemId });

export function stop() {
  running?.abort();
}

export function retry(answer: AssistantMessage) {
  if (isStreaming(state)) return;
  const index = state.messages.findIndex((message) => message.id === answer.id);
  update({ messages: state.messages.filter((_, position) => position !== index && position !== index - 1) });
  send({ text: answer.question, images: answer.images, mode: answer.ingest ? "ingest" : "chat", itemId: answer.itemId });
}

export const markNoteSaved = (answerId: string) => patchAnswer(answerId, () => ({ noteSaved: true }));

export function forgetSavedNotes(itemId: number) {
  update({
    messages: state.messages.map((message) =>
      message.role === "assistant" && message.itemId === itemId ? { ...message, noteSaved: false } : message,
    ),
  });
}

export const editIngest = (answerId: string, change: Partial<IngestState>) =>
  patchAnswer(answerId, ({ ingest }) => (ingest ? { ingest: { ...ingest, ...change } } : {}));

function vaultChanged(entry: Pick<VaultEntry, "item_id" | "id" | "note"> | null, itemId: number | null) {
  if (itemId !== null) rememberOwnerState(itemId, { vault_id: entry?.id ?? null, has_note: Boolean(entry?.note) });
  window.dispatchEvent(new Event(VAULT_CHANGED));
}

function saveFailure(error: unknown): Partial<IngestState> {
  const status = error instanceof ApiError ? error.status : 0;
  if (status === 410) return { phase: "expired" };
  if (status === 409) return { phase: "editing", error: "Bài này vừa được lưu vào Kho rồi." };
  if (status === 401) return { phase: "editing", error: "Phiên đăng nhập đã hết hạn. Đăng nhập lại rồi lưu." };
  return { phase: "editing", error: "Chưa lưu được. Thử lại." };
}

export async function saveIngest(answerId: string) {
  const ingest = answerOf(answerId)?.ingest;
  if (!ingest || ingest.phase !== "editing" || !ingest.title.trim()) return;
  editIngest(answerId, { phase: "saving", error: "" });
  try {
    const tags = ingest.tags.filter((tag) => tag.on).map((tag) => tag.name);
    const entry = await saveIngestDraft(ingest.draftId, ingest.title.trim(), tags, ingest.note.trim());
    editIngest(answerId, { phase: "saved", vaultId: entry.id, itemId: entry.item_id });
    vaultChanged(entry, entry.item_id);
  } catch (error) {
    editIngest(answerId, saveFailure(error));
  }
}

export async function undoIngest(answerId: string) {
  const ingest = answerOf(answerId)?.ingest;
  if (!ingest?.vaultId) return;
  try {
    await removeFromVault(ingest.vaultId);
  } catch (error) {
    if (!(error instanceof ApiError && error.status === 404)) return editIngest(answerId, { error: "Chưa hoàn tác được. Thử lại." });
  }
  editIngest(answerId, { phase: "editing", vaultId: null, error: "" });
  vaultChanged(null, ingest.itemId);
}
