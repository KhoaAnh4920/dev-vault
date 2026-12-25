import type { IngestDraft } from "../types";

export type CitedCard = {
  ref: string;
  itemId: number | null;
  vaultId?: number | null;
  url: string;
  title: string;
  source: string;
  category: string;
  coverUrl: string | null;
  place: "vault" | "news";
  lane: string | null;
  date: string;
};

export type OpenArticle = { id: number; title: string };

export type AnswerState = "streaming" | "done" | "stopped" | "interrupted" | "error" | "expired";

export type ChatImage = { id: string; url: string };

export type UserMessage = {
  id: string;
  role: "user";
  content: string;
  itemId: number | null;
  images?: ChatImage[];
  imageText?: string;
};

export type TagChoice = { name: string; on: boolean };

export type IngestPhase = "reading" | "editing" | "saving" | "saved" | "dropped" | "duplicate" | "expired";

export type IngestState = {
  draftId: string;
  draft: IngestDraft | null;
  phase: IngestPhase;
  title: string;
  tags: TagChoice[];
  note: string;
  vaultId: number | null;
  itemId: number | null;
  error: string;
};

export type AssistantMessage = {
  id: string;
  role: "assistant";
  content: string;
  itemId: number | null;
  question: string;
  state: AnswerState;
  status: string;
  error: string;
  cards: CitedCard[];
  noteSaved: boolean;
  images?: ChatImage[];
  ingest?: IngestState;
};

export type ChatMessage = UserMessage | AssistantMessage;

export type ChatEvent =
  | { type: "RUN_STARTED" | "RUN_FINISHED" | "TOOL_CALL_START" }
  | { type: "TEXT_MESSAGE_CONTENT"; delta: string }
  | { type: "RUN_ERROR"; message: string }
  | { type: "CUSTOM"; name: "status"; value: string }
  | { type: "CUSTOM"; name: "cards"; value: CitedCard[] }
  | { type: "CUSTOM"; name: "image_text"; value: string }
  | { type: "CUSTOM"; name: "ingest_draft"; value: { draftId: string } }
  | { type: "CUSTOM"; name: "ingest_preview" | "ingest_duplicate"; value: IngestDraft };

export type ChatRequest = {
  threadId: string;
  runId: string;
  messages: { role: "user" | "assistant"; content: string }[];
  forwardedProps: { itemId: number | null; imageIds: string[]; cited: { itemId: number; title: string }[] };
};

export type IngestRequest = { threadId: string; runId: string; text: string; imageIds: string[] };
