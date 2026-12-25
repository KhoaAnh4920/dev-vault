"use client";

import Link from "next/link";
import { timeAgo } from "@/lib/format";
import type { VaultEntry } from "@/lib/types";
import { confirmNoteLoss, notePreview } from "@/lib/vault-note";
import { CoverImage } from "./CoverImage";
import { InlineText } from "./InlineText";
import { useVaultSearch } from "./useVaultSearch";

export function VaultBrowser() {
  const vault = useVaultSearch();
  return (
    <section className="section">
      <div className="vault-search">
        <label htmlFor="vault-q" className="visually-hidden">
          Tìm trong Kho
        </label>
        <input
          id="vault-q"
          className="input"
          type="search"
          placeholder="Tìm trong Kho, gõ không dấu cũng được"
          value={vault.query}
          onChange={(event) => vault.setQuery(event.target.value)}
        />
      </div>
      <TagFilter tags={vault.tags} active={vault.tag} onPick={vault.setTag} />
      <VaultList entries={vault.entries} status={vault.status} filtered={Boolean(vault.query || vault.tag)} onRemove={vault.remove} />
      {vault.cursor !== null ? (
        <button type="button" className="button button-ghost" onClick={vault.loadMore}>
          Xem thêm
        </button>
      ) : null}
    </section>
  );
}

function TagFilter({ tags, active, onPick }: { tags: string[]; active: string; onPick: (tag: string) => void }) {
  if (!tags.length) return null;
  return (
    <div className="chips" role="group" aria-label="Lọc theo tag">
      {["", ...tags].map((tag) => (
        <button key={tag || "all"} type="button" className="chip" aria-pressed={active === tag} onClick={() => onPick(tag)}>
          {tag || "Tất cả"}
        </button>
      ))}
    </div>
  );
}

type ListProps = { entries: VaultEntry[]; status: string; filtered: boolean; onRemove: (entry: VaultEntry) => Promise<void> };

function VaultList({ entries, status, filtered, onRemove }: ListProps) {
  if (status === "error") return <p className="empty">Không tải được Kho. Thử lại sau.</p>;
  if (status === "ready" && !entries.length) {
    return <p className="empty">{filtered ? "Không có bài nào khớp." : "Kho còn trống. Bấm biểu tượng lưu ở bài bất kỳ."}</p>;
  }
  return (
    <div>
      {entries.map((entry) => (
        <VaultRow key={entry.id} entry={entry} onRemove={onRemove} />
      ))}
    </div>
  );
}

function VaultRow({ entry, onRemove }: { entry: VaultEntry; onRemove: (entry: VaultEntry) => Promise<void> }) {
  const remove = () => {
    if (!entry.note || confirmNoteLoss()) void onRemove(entry);
  };
  const href = entry.item_id ? `/items/${entry.item_id}` : entry.url;
  return (
    <article className="vault-entry">
      <Link href={href} aria-label={entry.title}>
        <CoverImage src={entry.cover_url} category={entry.category ?? "dev"} />
      </Link>
      <div className="vault-entry-body">
        <Link href={href} className="story-title">
          {entry.title}
        </Link>
        <p className="story-hook">
          <InlineText text={entry.hook} />
        </p>
        {entry.note ? (
          <div className="note">
            <span>{notePreview(entry.note)}</span>
          </div>
        ) : null}
        <div className="row meta">
          <span style={{ flex: 1 }}>
            {entry.source} · lưu {timeAgo(entry.created_at)}
          </span>
          <button type="button" className="reason" onClick={remove}>
            Bỏ khỏi Kho
          </button>
        </div>
      </div>
    </article>
  );
}
