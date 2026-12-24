import Link from "next/link";
import { categoryLabel } from "@/lib/categories";
import { timeAgo } from "@/lib/format";
import { topicHref } from "@/lib/topics";
import type { Card } from "@/lib/types";
import { ActionBar } from "./ActionBar";
import { CoverImage } from "./CoverImage";
import { InlineText } from "./InlineText";

const href = (card: Card) => `/items/${card.id}`;
const byline = (card: Card) => [card.source, timeAgo(card.published_at)].filter(Boolean).join(" · ");

export function TopicBadge({ card }: { card: Pick<Card, "category" | "lane"> }) {
  const target = topicHref(card);
  const label = categoryLabel(card.category);
  if (!target) {
    return (
      <span className="kicker" data-category={card.category}>
        {label}
      </span>
    );
  }
  return (
    <Link href={target} className="kicker" data-category={card.category}>
      {label}
    </Link>
  );
}

function Kicker({ card }: { card: Card }) {
  return (
    <div className="row">
      <TopicBadge card={card} />
      {card.score ? <span className="score">{card.score}</span> : null}
    </div>
  );
}

export function HeroStory({ card }: { card: Card }) {
  return (
    <article className="hero story">
      <Link href={href(card)} aria-label={card.title}>
        <CoverImage src={card.cover_url} category={card.category} eager />
      </Link>
      <Kicker card={card} />
      <Link href={href(card)}>
        <h2>{card.title}</h2>
      </Link>
      <p>
        <InlineText text={card.hook} />
      </p>
      <ActionBar card={card} label={byline(card)} />
    </article>
  );
}

export function RailItem({ card }: { card: Card }) {
  return (
    <Link href={href(card)} className="rail-item">
      <div className="rail-item-text">
        <span className="kicker" data-category={card.category}>
          {categoryLabel(card.category)}
        </span>
        <span className="rail-item-title">{card.title}</span>
        <span className="meta">{byline(card)}</span>
      </div>
      <CoverImage src={card.cover_url} category={card.category} />
    </Link>
  );
}

export function StoryCard({ card }: { card: Card }) {
  return (
    <article className="story">
      <Link href={href(card)} aria-label={card.title}>
        <CoverImage src={card.cover_url} category={card.category} />
      </Link>
      <Kicker card={card} />
      <Link href={href(card)} className="story-title">
        {card.title}
      </Link>
      <p className="story-hook">
        <InlineText text={card.hook} />
      </p>
      <ActionBar card={card} label={byline(card)} />
    </article>
  );
}

export function StreamRow({ card }: { card: Card }) {
  return (
    <article className="vault-entry story-row">
      <Link href={href(card)} aria-label={card.title}>
        <CoverImage src={card.cover_url} category={card.category} />
      </Link>
      <div className="vault-entry-body">
        <Kicker card={card} />
        <Link href={href(card)} className="story-title">
          {card.title}
        </Link>
        <p className="story-hook">
          <InlineText text={card.hook} />
        </p>
        <ActionBar card={card} label={card.source} />
      </div>
    </article>
  );
}

export function ToyCard({ card }: { card: Card }) {
  return (
    <article className="story toy">
      <Link href={href(card)} aria-label={card.title}>
        <CoverImage src={card.cover_url} category={card.category} />
      </Link>
      <div className="row">
        {card.tags.slice(0, 3).map((tag) => (
          <span key={tag} className="tag">
            {tag}
          </span>
        ))}
      </div>
      <Link href={href(card)} className="story-title">
        {card.title}
      </Link>
      <p className="story-hook">
        <InlineText text={card.hook} />
      </p>
      <ActionBar card={card} label={card.source} />
    </article>
  );
}

export function RankedItem({ card, rank }: { card: Card; rank: number }) {
  return (
    <Link href={href(card)} className="ranked">
      <span className="ranked-n">{rank}</span>
      <span className="ranked-title">{card.title}</span>
      {card.score ? <span className="score">{card.score}</span> : null}
    </Link>
  );
}
