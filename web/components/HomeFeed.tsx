"use client";

import Link from "next/link";
import { homeLayout } from "@/lib/feed";
import type { Card, Feed } from "@/lib/types";
import { useAuthenticated } from "./SessionProvider";
import { HeroStory, RailItem, RankedItem, StoryCard, ToyCard } from "./Stories";

export function HomeFeed({ feed }: { feed: Feed }) {
  const layout = homeLayout(feed);
  return (
    <>
      {layout.lead ? <LeadSection lead={layout.lead} rail={layout.rail} ranked={layout.ranked} /> : null}
      {layout.news.length ? <NewsSection cards={layout.news} /> : null}
      {layout.toys.length ? <ToysSection cards={layout.toys} /> : null}
      {layout.videos.length ? <VideoSection videos={layout.videos} /> : null}
    </>
  );
}

function LeadSection({ lead, rail, ranked }: { lead: Card; rail: Card[]; ranked: Card[] }) {
  return (
    <section className="lead">
      <HeroStory card={lead} />
      <aside className="rail">
        {rail.length ? <span className="rail-title">Đáng chú ý</span> : null}
        {rail.map((card) => (
          <RailItem key={card.id} card={card} />
        ))}
        <span className="rail-title rail-title-spaced">Điểm cao nhất hôm nay</span>
        {ranked.map((card, index) => (
          <RankedItem key={card.id} card={card} rank={index + 1} />
        ))}
      </aside>
    </section>
  );
}

function NewsSection({ cards }: { cards: Card[] }) {
  return (
    <section className="section">
      <div className="section-head">
        <h2>Tin tức công nghệ</h2>
        <span className="meta">Dev · Bảo mật · AI · Việt Nam</span>
      </div>
      <div className="grid">
        {cards.map((card) => (
          <StoryCard key={card.id} card={card} />
        ))}
      </div>
    </section>
  );
}

function ToysSection({ cards }: { cards: Card[] }) {
  const authenticated = useAuthenticated();
  return (
    <section className="toys">
      <div className="toys-head">
        <div>
          <span className="toys-kicker">Đồ chơi Dev hôm nay</span>
          <h2>Repo, tool &amp; mẹo đáng thử</h2>
        </div>
        {authenticated ? (
          <Link href="/vault" className="toys-link">
            Mở Kho của tôi →
          </Link>
        ) : null}
      </div>
      <div className="grid">
        {cards.map((card) => (
          <ToyCard key={card.id} card={card} />
        ))}
      </div>
    </section>
  );
}

function VideoSection({ videos }: { videos: Card[] }) {
  return (
    <section className="section">
      <div className="section-head">
        <h2>Video mới</h2>
        <span className="meta">Tóm tắt từ transcript</span>
      </div>
      <div className="grid">
        {videos.map((card) => (
          <StoryCard key={card.id} card={card} />
        ))}
      </div>
    </section>
  );
}
