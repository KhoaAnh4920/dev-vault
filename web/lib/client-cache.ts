import type { Card, ItemsPage } from "./types";

export type OwnerState = Pick<Card, "vote" | "vote_reason" | "vault_id" | "has_note">;

const streams = new Map<string, ItemsPage>();
const ownerStates = new Map<number, Partial<OwnerState>>();

export function cachedStream(key: string, initial: ItemsPage): ItemsPage {
  const cached = streams.get(key);
  return cached && cached.items[0]?.id === initial.items[0]?.id ? cached : initial;
}

export const rememberStream = (key: string, page: ItemsPage): void => void streams.set(key, page);

export const ownerStateOf = (id: number): Partial<OwnerState> | undefined => ownerStates.get(id);

export const rememberOwnerState = (id: number, change: Partial<OwnerState>): void =>
  void ownerStates.set(id, { ...ownerStates.get(id), ...change });
