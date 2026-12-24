import type { ItemQuery } from "./item-query";
import type { Card } from "./types";

export type Topic = { slug: string; label: string; query: ItemQuery };

export const TOPICS: readonly Topic[] = [
  { slug: "ai", label: "AI", query: { category: "ai" } },
  { slug: "dev", label: "Dev", query: { category: "dev" } },
  { slug: "security", label: "Bảo mật", query: { category: "security" } },
  { slug: "vietnam", label: "Việt Nam", query: { category: "vietnam" } },
  { slug: "video", label: "Video", query: { category: "video" } },
  { slug: "toys", label: "Đồ chơi Dev", query: { lane: "toys" } },
];

type Placement = Pick<Card, "category" | "lane">;

export const findTopic = (slug: string): Topic | undefined => TOPICS.find((topic) => topic.slug === slug);

export function topicHref({ category, lane }: Placement): string | null {
  const slug = lane === "toys" ? "toys" : category;
  return findTopic(slug) ? `/category/${slug}` : null;
}

export const relatedQuery = ({ category, lane }: Placement): ItemQuery => (lane === "toys" ? { lane } : { category });
