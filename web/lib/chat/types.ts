export type CitedCard = {
  ref: string;
  itemId: number | null;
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

export type UserMessage = { id: string; role: "user"; content: string; itemId: number | null };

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
};

export type ChatMessage = UserMessage | AssistantMessage;

export type ChatEvent =
  | { type: "RUN_STARTED" | "RUN_FINISHED" | "TOOL_CALL_START" }
  | { type: "TEXT_MESSAGE_CONTENT"; delta: string }
  | { type: "RUN_ERROR"; message: string }
  | { type: "CUSTOM"; name: "status"; value: string }
  | { type: "CUSTOM"; name: "cards"; value: CitedCard[] };

export type ChatRequest = {
  threadId: string;
  runId: string;
  messages: { role: "user" | "assistant"; content: string }[];
  forwardedProps: { itemId: number | null; cited: { itemId: number; title: string }[] };
};
