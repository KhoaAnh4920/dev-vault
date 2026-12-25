import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { ArticleDock } from "@/components/chat/ArticleDock";
import { RichText } from "@/components/chat/RichText";
import { CoverImage } from "@/components/CoverImage";
import { InlineText } from "@/components/InlineText";
import { StoryCard, TopicBadge } from "@/components/Stories";
import { timeAgo } from "@/lib/format";
import { fetchItem, fetchItems } from "@/lib/server-api";
import { relatedQuery } from "@/lib/topics";
import type { ItemDetail } from "@/lib/types";

const RELATED_SIZE = 6;

type Props = { params: Promise<{ id: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const item = await fetchItem((await params).id);
  return { title: item?.title ?? "Bài viết" };
}

function Links({ item }: { item: ItemDetail }) {
  return (
    <div className="row">
      <a className="button" href={item.url} target="_blank" rel="noopener noreferrer">
        Đọc bài gốc ↗
      </a>
      {item.discussion_url && item.discussion_url !== item.url ? (
        <a className="button button-ghost" href={item.discussion_url} target="_blank" rel="noopener noreferrer">
          Xem thảo luận ↗
        </a>
      ) : null}
    </div>
  );
}

export default async function ItemPage({ params }: Props) {
  const item = await fetchItem((await params).id);
  if (!item) notFound();
  return (
    <>
      <article className="article">
        <Link href="/" className="meta">
          ← Trang chủ
        </Link>
        <div className="row">
          <TopicBadge card={item} />
          <span className="meta">
            <b>{item.source}</b>
            {item.published_at ? ` · ${timeAgo(item.published_at)}` : ""}
          </span>
        </div>
        <h1>{item.title}</h1>
        {item.original_title !== item.title ? <span className="original-title">{item.original_title}</span> : null}
        <CoverImage src={item.cover_url} category={item.category} alt="" eager />
        <p className="article-lead">
          <InlineText text={item.hook} />
        </p>
        <ArticleBody item={item} />
        {item.vault_note ? (
          <section className="article-note">
            <h2>Ghi chú</h2>
            <RichText text={item.vault_note} />
          </section>
        ) : null}
        <ArticleDock item={item} />
        <Links item={item} />
      </article>
      <RelatedNews item={item} />
    </>
  );
}

async function RelatedNews({ item }: { item: ItemDetail }) {
  const page = await fetchItems({ ...relatedQuery(item), exclude_ids: String(item.id), limit: RELATED_SIZE });
  if (!page?.items.length) return null;
  return (
    <section className="section">
      <div className="section-head">
        <h2>Cùng chuyên mục</h2>
      </div>
      <div className="grid">
        {page.items.map((card) => (
          <StoryCard key={card.id} card={card} />
        ))}
      </div>
    </section>
  );
}

function ArticleBody({ item }: { item: ItemDetail }) {
  return (
    <>
      {item.bullets.length ? (
        <ul className="article-points">
          {item.bullets.map((point) => (
            <li key={point}>
              <InlineText text={point} />
            </li>
          ))}
        </ul>
      ) : null}
      {item.why_it_matters ? (
        <div className="why">
          <b>Vì sao đáng đọc</b>
          <InlineText text={item.why_it_matters} />
        </div>
      ) : null}
      {item.tags.length ? (
        <div className="row">
          {item.tags.map((tag) => (
            <span key={tag} className="tag">
              {tag}
            </span>
          ))}
        </div>
      ) : null}
    </>
  );
}
