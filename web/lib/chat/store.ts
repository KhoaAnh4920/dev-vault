import { SessionExpired, streamChat } from "./sse";
import { forgetChat, loadChat, saveChat } from "./storage";
import type { AssistantMessage, ChatEvent, ChatMessage, ChatRequest, OpenArticle } from "./types";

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
  if (saved) update(saved);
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
  if (event.type === "TEXT_MESSAGE_CONTENT") return { content: answer.content + event.delta };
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

async function consume(answerId: string, request: ChatRequest, controller: AbortController) {
  try {
    for await (const event of streamChat(request, controller.signal)) {
      if (controller.signal.aborted) return;
      patchAnswer(answerId, (answer) => eventChange(answer, event));
    }
    patchAnswer(answerId, (answer) => (answer.state === "streaming" ? { state: "interrupted" } : {}));
  } catch (error) {
    patchAnswer(answerId, (answer) => failure(answer, error, controller.signal));
  } finally {
    if (running === controller) running = null;
    persistNow();
  }
}

export function ask(text: string, itemId: number | null = activeArticle(state)?.id ?? null) {
  const question = text.trim();
  if (!question || isStreaming(state)) return;
  const threadId = state.threadId || newId();
  const asked: ChatMessage = { id: newId(), role: "user", content: question, itemId };
  const answer: AssistantMessage = {
    id: newId(), role: "assistant", content: "", itemId, question, state: "streaming", status: "", error: "", cards: [], noteSaved: false,
  };
  const history = [...state.messages, asked];
  const messages = history.filter((message) => message.content).slice(-SENT_MESSAGES);
  running = new AbortController();
  update({ threadId, messages: [...history, answer] });
  const request: ChatRequest = {
    threadId,
    runId: answer.id,
    messages: messages.map(({ role, content }) => ({ role, content })),
    forwardedProps: { itemId, cited: citedItems(history) },
  };
  void consume(answer.id, request, running);
}

export function stop() {
  running?.abort();
}

export function retry(answer: AssistantMessage) {
  if (isStreaming(state)) return;
  const index = state.messages.findIndex((message) => message.id === answer.id);
  update({ messages: state.messages.filter((_, position) => position !== index && position !== index - 1) });
  ask(answer.question, answer.itemId);
}

export const markNoteSaved = (answerId: string) => patchAnswer(answerId, () => ({ noteSaved: true }));

export function forgetSavedNotes(itemId: number) {
  update({
    messages: state.messages.map((message) =>
      message.role === "assistant" && message.itemId === itemId ? { ...message, noteSaved: false } : message,
    ),
  });
}
