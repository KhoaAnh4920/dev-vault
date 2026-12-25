"use client";

import { useCallback, useEffect, useState } from "react";
import { VAULT_CHANGED } from "@/lib/chat/ingest";
import { forgetSavedNotes } from "@/lib/chat/store";
import { removeFromVault, searchVault } from "@/lib/client-api";
import { rememberOwnerState } from "@/lib/client-cache";
import type { VaultEntry } from "@/lib/types";

const DEBOUNCE_MS = 250;

export function useVaultSearch() {
  const [query, setQuery] = useState("");
  const [tag, setTag] = useState("");
  const [entries, setEntries] = useState<VaultEntry[]>([]);
  const [tags, setTags] = useState<string[]>([]);
  const [cursor, setCursor] = useState<number | null>(null);
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");

  const load = useCallback(async (from: number | null, append: boolean) => {
    try {
      const page = await searchVault(query, tag, from);
      setEntries((current) => (append ? [...current, ...page.entries] : page.entries));
      setTags(page.tags);
      setCursor(page.next_cursor ?? null);
      setStatus("ready");
    } catch {
      setStatus("error");
    }
  }, [query, tag]);

  useEffect(() => {
    const timer = setTimeout(() => void load(null, false), DEBOUNCE_MS);
    return () => clearTimeout(timer);
  }, [load]);

  useEffect(() => {
    const reload = () => void load(null, false);
    window.addEventListener(VAULT_CHANGED, reload);
    return () => window.removeEventListener(VAULT_CHANGED, reload);
  }, [load]);

  const remove = async (removed: VaultEntry) => {
    await removeFromVault(removed.id);
    setEntries((current) => current.filter((entry) => entry.id !== removed.id));
    if (removed.item_id === null) return;
    rememberOwnerState(removed.item_id, { vault_id: null, has_note: false });
    forgetSavedNotes(removed.item_id);
  };

  const loadMore = () => void load(cursor, true);
  return { query, setQuery, tag, setTag, entries, tags, cursor, status, remove, loadMore };
}
