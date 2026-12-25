import type { ChatEvent, ChatRequest, IngestRequest } from "./types";

export class SessionExpired extends Error {}

const DATA_PREFIX = "data: ";

function parseBlock(block: string): ChatEvent[] {
  const data = block
    .split("\n")
    .filter((line) => line.startsWith(DATA_PREFIX))
    .map((line) => line.slice(DATA_PREFIX.length))
    .join("\n");
  return data ? [JSON.parse(data) as ChatEvent] : [];
}

async function* readEvents(body: ReadableStream<Uint8Array>): AsyncGenerator<ChatEvent> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) return;
      const blocks = (buffer + decoder.decode(value, { stream: true })).split("\n\n");
      buffer = blocks.pop() ?? "";
      yield* blocks.flatMap(parseBlock);
    }
  } finally {
    reader.releaseLock();
  }
}

export const streamChat = (request: ChatRequest, signal: AbortSignal) => streamEvents("/api/chat", request, signal);

export const streamIngest = (request: IngestRequest, signal: AbortSignal) => streamEvents("/api/ingest", request, signal);

async function* streamEvents(path: string, request: unknown, signal: AbortSignal): AsyncGenerator<ChatEvent> {
  const response = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
    body: JSON.stringify(request),
    signal,
  });
  if (response.status === 401) throw new SessionExpired();
  if (!response.ok || !response.body) throw new Error(`${path} failed: ${response.status}`);
  yield* readEvents(response.body);
}
