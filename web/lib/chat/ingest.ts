import type { IngestDraft } from "../types";
import type { ChatEvent, ChatMessage, IngestState } from "./types";

export const VAULT_CHANGED = "devvault:vault-changed";

const KIND_LABELS: Record<string, string> = { repo: "Repo GitHub", video: "Video YouTube", article: "Bài viết" };

export const kindLabel = (draft: Pick<IngestDraft, "kind" | "source">): string => {
  if (draft.kind !== "social_post") return KIND_LABELS[draft.kind] ?? "Bài viết";
  return /^(ảnh|bài) /i.test(draft.source) ? draft.source : `Bài ${draft.source}`;
};

export const startedIngest = (draftId: string): IngestState => ({
  draftId, draft: null, phase: "reading", title: "", tags: [], note: "", vaultId: null, itemId: null, error: "",
});

export function readyIngest(draft: IngestDraft): IngestState {
  const tags = [
    ...draft.tags.map((name) => ({ name, on: true })),
    ...draft.suggestedTags.map((name) => ({ name, on: false })),
  ];
  const phase = draft.outcome === "duplicate" ? "duplicate" : "editing";
  return { ...startedIngest(draft.draftId), draft, phase, title: draft.title, tags, vaultId: draft.duplicateId };
}

export function ingestOf(event: ChatEvent): IngestState | null {
  if (event.type !== "CUSTOM") return null;
  if (event.name === "ingest_draft") return startedIngest(event.value.draftId);
  return event.name === "ingest_preview" || event.name === "ingest_duplicate" ? readyIngest(event.value) : null;
}

export function historyText(message: ChatMessage): string {
  if (message.role === "user") {
    const seen = message.imageText ? `\n\nChữ trong ảnh đã gửi:\n${message.imageText}` : "";
    const sent = message.images?.length ? `Gửi ${message.images.length} ảnh.` : "";
    return `${message.content || sent}${seen}`;
  }
  const draft = message.ingest?.draft;
  if (!draft) return message.content;
  const url = draft.url || draft.links[0]?.url;
  return [`Đã đọc: ${message.ingest?.title || draft.title}`, draft.hook, ...draft.bullets, url].filter(Boolean).join("\n");
}
