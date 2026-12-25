import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { ArticleBody } from "@/components/ArticleBody";
import { ArticleContext } from "@/components/chat/ArticleContext";
import { RichText } from "@/components/chat/RichText";
import { CoverImage } from "@/components/CoverImage";
import { InlineText } from "@/components/InlineText";
import { timeAgo } from "@/lib/format";
import { requireLogin } from "@/lib/require-login";
import { fetchVaultEntry } from "@/lib/server-api";
import type { VaultDetail } from "@/lib/types";

type Props = { params: Promise<{ id: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const entry = await fetchVaultEntry((await params).id);
  return { title: entry?.title ?? "Kho của tôi" };
}

export default async function VaultEntryPage({ params }: Props) {
  const { id } = await params;
  await requireLogin(`/vault/${id}`);
  const entry = await fetchVaultEntry(id);
  if (!entry) notFound();
  return (
    <article className="article">
      {entry.item_id !== null ? <ArticleContext id={entry.item_id} title={entry.title} /> : null}
      <Link href="/vault" className="meta">
        ← Kho của tôi
      </Link>
      <span className="meta">
        <b>{entry.source}</b> · lưu {timeAgo(entry.created_at)}
      </span>
      <h1>{entry.title}</h1>
      {entry.original_title ? <span className="original-title">{entry.original_title}</span> : null}
      <CoverImage src={entry.cover_url} category={entry.category ?? "dev"} eager />
      {entry.hook ? (
        <p className="article-lead">
          <InlineText text={entry.hook} />
        </p>
      ) : null}
      <ArticleBody item={entry} />
      {entry.note ? (
        <section className="article-note">
          <h2>Ghi chú</h2>
          <RichText text={entry.note} />
        </section>
      ) : null}
      <Gallery images={entry.images} />
      <EntryLinks entry={entry} />
      <SourceText entry={entry} />
    </article>
  );
}

function Gallery({ images }: Pick<VaultDetail, "images">) {
  if (!images.length) return null;
  return (
    <section className="vault-block">
      <h2>Ảnh đã lưu</h2>
      <div className="gallery">
        {images.map((image, index) => (
          <a key={image.url} href={image.url} target="_blank" rel="noopener noreferrer">
            <img src={image.url} width={image.width} height={image.height} alt={`Ảnh ${index + 1}`} loading="lazy" />
          </a>
        ))}
      </div>
    </section>
  );
}

function EntryLinks({ entry }: { entry: VaultDetail }) {
  return (
    <>
      {entry.links.length ? (
        <section className="vault-block">
          <h2>Link trong bài</h2>
          <ul className="vault-links">
            {entry.links.map((link) => (
              <li key={link.url}>
                <a href={link.url} target="_blank" rel="noopener noreferrer">
                  {link.title}
                </a>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      <div className="row">
        {entry.url ? (
          <a className="button" href={entry.url} target="_blank" rel="noopener noreferrer">
            Mở bài gốc ↗
          </a>
        ) : null}
        {entry.discussion_url && entry.discussion_url !== entry.url ? (
          <a className="button button-ghost" href={entry.discussion_url} target="_blank" rel="noopener noreferrer">
            Xem thảo luận ↗
          </a>
        ) : null}
      </div>
    </>
  );
}

function SourceText({ entry }: { entry: VaultDetail }) {
  if (!entry.source_text) return null;
  return (
    <details className="source-text" open={entry.kind === "social_post"}>
      <summary>Nội dung gốc</summary>
      <RichText text={entry.source_text} />
    </details>
  );
}
