import type { Card, Edition, Feed } from "./types";

export const editionCards = (edition: Edition | null | undefined): Card[] =>
  edition ? [edition.hero, ...edition.rail, ...edition.grid] : [];

export type HomeLayout = {
  lead: Card | null;
  rail: Card[];
  news: Card[];
  videos: Card[];
  toys: Card[];
  ranked: Card[];
};

const RAIL_SIZE = 3;
const RANKED_SIZE = 5;

export function homeLayout(feed: Feed): HomeLayout {
  const morning = editionCards(feed.morning);
  const articles = morning.filter((card) => card.kind !== "video");
  const toys = editionCards(feed.evening);
  const ranked = [...morning, ...toys].sort((a, b) => (b.score ?? 0) - (a.score ?? 0)).slice(0, RANKED_SIZE);
  return {
    lead: articles[0] ?? null,
    rail: articles.slice(1, 1 + RAIL_SIZE),
    news: articles.slice(1 + RAIL_SIZE),
    videos: morning.filter((card) => card.kind === "video"),
    toys,
    ranked,
  };
}

export const feedCards = (feed: Feed): Card[] => [...editionCards(feed.morning), ...editionCards(feed.evening)];

export type DayGroup = { day: string; cards: Card[] };

export function groupByDay(cards: Card[]): DayGroup[] {
  const days = [...new Set(cards.map((card) => card.edition_date))];
  return days.map((day) => ({ day, cards: cards.filter((card) => card.edition_date === day) }));
}
