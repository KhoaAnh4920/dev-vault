import type { operations } from "./api-types";

type ItemsParams = NonNullable<operations["get_items_api_items_get"]["parameters"]["query"]>;

export type ItemQuery = Pick<ItemsParams, "category" | "lane" | "q" | "exclude_ids" | "limit">;

export function itemsPath(query: ItemQuery, cursor?: string): string {
  const entries = Object.entries({ ...query, cursor }).filter(([, value]) => value);
  return `/api/items?${new URLSearchParams(entries.map(([key, value]) => [key, String(value)]))}`;
}
