import { type ItemQuery, itemsPath } from "./item-query";
import type { FeedbackReason, IngestDraft, ItemsPage, Session, Taste, UploadedImage, VaultEntry, VaultPage, Vote } from "./types";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: { "Content-Type": "application/json", ...init?.headers },
  });
  if (!response.ok) {
    throw new ApiError(`${init?.method ?? "GET"} ${path} failed: ${response.status}`, response.status);
  }
  return response.status === 204 ? (undefined as T) : ((await response.json()) as T);
}

export const getSession = () => request<Session>("/api/auth/me");

export const login = (username: string, password: string) =>
  request<Session>("/api/auth/login", { method: "POST", body: JSON.stringify({ username, password }) });

export const logout = () => request<void>("/api/auth/logout", { method: "POST" });

export const logoutAll = () => request<void>("/api/auth/logout-all", { method: "POST" });

export const listItems = (query: ItemQuery, cursor: string) => request<ItemsPage>(itemsPath(query, cursor));

export const sendFeedback = (itemId: number, vote: Vote | null, reason: FeedbackReason | null) =>
  request<void>(`/api/items/${itemId}/feedback`, {
    method: "POST",
    body: JSON.stringify({ vote, reason }),
  });

export const saveToVault = (itemId: number) =>
  request<VaultEntry>("/api/vault", { method: "POST", body: JSON.stringify({ item_id: itemId }) });

export const addVaultNote = (itemId: number, question: string, text: string) =>
  request<VaultEntry>("/api/vault/notes", {
    method: "POST",
    body: JSON.stringify({ item_id: itemId, heading: question.replace(/\s+/g, " ").slice(0, 120), text }),
  });

export const uploadImage = (file: File) =>
  request<UploadedImage>("/api/ingest/images", { method: "POST", body: file, headers: { "Content-Type": file.type } });

export const getIngestDraft = (draftId: string, signal: AbortSignal) =>
  request<IngestDraft>(`/api/ingest/drafts/${draftId}`, { signal });

export const saveIngestDraft = (draftId: string, title: string, tags: string[], note: string) =>
  request<VaultEntry>(`/api/ingest/drafts/${draftId}/save`, { method: "POST", body: JSON.stringify({ title, tags, note }) });

export const removeFromVault = (entryId: number) => request<void>(`/api/vault/${entryId}`, { method: "DELETE" });

export function searchVault(query: string, tag: string, cursor: number | null): Promise<VaultPage> {
  const params = new URLSearchParams({ q: query, tag });
  if (cursor !== null) params.set("cursor", String(cursor));
  return request<VaultPage>(`/api/vault?${params.toString()}`);
}

export const getTaste = () => request<Taste>("/api/settings/taste");

export const putTaste = (taste: Taste) =>
  request<Taste>("/api/settings/taste", { method: "PUT", body: JSON.stringify(taste) });
