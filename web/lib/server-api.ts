import "server-only";
import { cookies } from "next/headers";
import { cache } from "react";
import { type ItemQuery, itemsPath } from "./item-query";
import type { Feed, ItemDetail, ItemsPage, Session, VaultDetail, Weather } from "./types";

const WORKER_URL = process.env.WORKER_URL ?? "http://127.0.0.1:8000";
const TIMEOUT_MS = 6000;
const SESSION_COOKIE = "__Host-devvault_session";

async function sessionHeaders(): Promise<HeadersInit> {
  const token = (await cookies()).get(SESSION_COOKIE)?.value;
  return token ? { Cookie: `${SESSION_COOKIE}=${token}` } : {};
}

async function getJson<T>(path: string): Promise<T | null> {
  const headers = await sessionHeaders();
  try {
    const response = await fetch(`${WORKER_URL}${path}`, {
      cache: "no-store",
      headers,
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
    return response.ok ? ((await response.json()) as T) : null;
  } catch {
    return null;
  }
}

export const fetchSession = cache(() => getJson<Session>("/api/auth/me"));

export const fetchFeed = () => getJson<Feed>("/api/feed");

export const fetchItems = (query: ItemQuery) => getJson<ItemsPage>(itemsPath(query));

export const fetchItem = (id: string) => getJson<ItemDetail>(`/api/items/${encodeURIComponent(id)}`);

export const fetchVaultEntry = cache((id: string) => getJson<VaultDetail>(`/api/vault/${encodeURIComponent(id)}`));

export const fetchWeather = () => getJson<Weather>("/api/weather");
