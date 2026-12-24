"use client";

import { useState } from "react";
import { cachedStream, rememberStream } from "@/lib/client-cache";
import { listItems } from "@/lib/client-api";
import { type ItemQuery, itemsPath } from "@/lib/item-query";
import type { ItemsPage } from "@/lib/types";
import { useAuthenticated } from "./SessionProvider";

type Status = "idle" | "loading" | "error";

export function useItemStream(query: ItemQuery, initial: ItemsPage) {
  const cacheKey = `${useAuthenticated() ? "owner" : "guest"}:${itemsPath(query)}`;
  const [page, setPage] = useState(() => cachedStream(cacheKey, initial));
  const [status, setStatus] = useState<Status>("idle");

  const loadMore = async () => {
    if (!page.next_cursor || status === "loading") return;
    setStatus("loading");
    try {
      const next = await listItems(query, page.next_cursor);
      const merged = { items: [...page.items, ...next.items], next_cursor: next.next_cursor };
      rememberStream(cacheKey, merged);
      setPage(merged);
      setStatus("idle");
    } catch {
      setStatus("error");
    }
  };

  return { items: page.items, hasMore: Boolean(page.next_cursor), status, loadMore };
}
