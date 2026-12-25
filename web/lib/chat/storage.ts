import type { ChatMessage } from "./types";

export type SavedChat = { threadId: string; open: boolean; dismissedId: number | null; messages: ChatMessage[] };

const KEY = "devvault-chat-v1";
const MAX_MESSAGES = 40;

const settle = (message: ChatMessage): ChatMessage =>
  message.role === "assistant" && message.state === "streaming" ? { ...message, state: "interrupted" } : message;

export function loadChat(): SavedChat | null {
  try {
    const saved = JSON.parse(sessionStorage.getItem(KEY) ?? "null") as SavedChat | null;
    return saved && Array.isArray(saved.messages) ? { ...saved, messages: saved.messages.map(settle) } : null;
  } catch {
    return null;
  }
}

export function saveChat(chat: SavedChat): void {
  try {
    sessionStorage.setItem(KEY, JSON.stringify({ ...chat, messages: chat.messages.slice(-MAX_MESSAGES) }));
  } catch {
    return;
  }
}

export function forgetChat(): void {
  try {
    sessionStorage.removeItem(KEY);
  } catch {
    return;
  }
}
