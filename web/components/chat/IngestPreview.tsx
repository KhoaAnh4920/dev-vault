"use client";

import Link from "next/link";
import { type FormEvent, type KeyboardEvent, useState } from "react";
import { kindLabel } from "@/lib/chat/ingest";
import { editIngest, saveIngest, undoIngest } from "@/lib/chat/store";
import type { IngestState, TagChoice } from "@/lib/chat/types";
import type { IngestDraft } from "@/lib/types";
import { CoverImage } from "../CoverImage";
import { Check, LinkMark } from "../Icons";
import { InlineText } from "../InlineText";
import { closeWhenCovering } from "./CitedCards";

type Props = { answerId: string; ingest: IngestState };

const shortUrl = (url: string) => url.replace(/^https?:\/\/(?:www\.)?/, "").replace(/\/$/, "");

export function IngestResult({ answerId, ingest }: Props) {
  const { draft, phase } = ingest;
  if (!draft) return null;
  if (phase === "duplicate") return <DuplicateCard draft={draft} />;
  if (phase === "saved") return <SavedBar answerId={answerId} ingest={ingest} />;
  if (phase === "expired") return <span className="meta">Bản xem trước đã hết hạn. Gửi lại bài để lưu.</span>;
  if (phase === "dropped") return <DroppedLine answerId={answerId} />;
  return <PreviewForm answerId={answerId} ingest={ingest} draft={draft} />;
}

function DuplicateCard({ draft }: { draft: IngestDraft }) {
  return (
    <Link className="cited-card" href={`/vault/${draft.duplicateId}`} onClick={closeWhenCovering}>
      <CoverImage src={draft.coverUrl} category={draft.category} />
      <span className="cited-text">
        <span className="cited-title">{draft.title}</span>
        <span className="meta">
          <b data-place="vault">Đã có trong Kho</b> · bấm để mở
        </span>
      </span>
    </Link>
  );
}

function SavedBar({ answerId, ingest }: Props) {
  return (
    <div className="saved-bar" role="status">
      <Check size={18} />
      <span>{ingest.error || "Đã lưu vào Kho"}</span>
      <button type="button" onClick={() => void undoIngest(answerId)}>
        Hoàn tác
      </button>
      <Link href={`/vault/${ingest.vaultId}`} onClick={closeWhenCovering}>
        Mở Kho
      </Link>
    </div>
  );
}

function DroppedLine({ answerId }: { answerId: string }) {
  return (
    <span className="answer-notice">
      Không lưu bài này.
      <button type="button" onClick={() => editIngest(answerId, { phase: "editing" })}>
        Mở lại
      </button>
    </span>
  );
}

function PreviewForm({ answerId, ingest, draft }: Props & { draft: IngestDraft }) {
  const saving = ingest.phase === "saving";
  const submit = (event: FormEvent) => {
    event.preventDefault();
    void saveIngest(answerId);
  };
  return (
    <form className="preview" onSubmit={submit}>
      <div className="preview-head">
        <CoverImage src={draft.coverUrl} category={draft.category} />
        <label>
          {kindLabel(draft)}
          <textarea rows={2} aria-label="Tiêu đề" maxLength={300} value={ingest.title} onChange={(event) => editIngest(answerId, { title: event.target.value.replace(/\n/g, " ") })} />
        </label>
      </div>
      <ul>
        {draft.bullets.map((point) => (
          <li key={point}>
            <InlineText text={point} />
          </li>
        ))}
      </ul>
      <FoundLinks draft={draft} />
      {draft.warnings.map((warning) => (
        <p key={warning} className="preview-warning">{warning}</p>
      ))}
      <TagPicker tags={ingest.tags} onChange={(tags) => editIngest(answerId, { tags })} />
      <input className="preview-note" type="text" aria-label="Ghi chú riêng" placeholder="Ghi chú riêng" maxLength={5000} value={ingest.note} onChange={(event) => editIngest(answerId, { note: event.target.value })} />
      {ingest.error ? <p className="preview-warning" role="alert">{ingest.error}</p> : null}
      <div className="preview-actions">
        <button type="submit" disabled={saving || !ingest.title.trim()}>{saving ? "Đang lưu…" : "Lưu vào Kho"}</button>
        <button type="button" disabled={saving} onClick={() => editIngest(answerId, { phase: "dropped" })}>Không lưu</button>
      </div>
    </form>
  );
}

function FoundLinks({ draft }: { draft: IngestDraft }) {
  const main = draft.url && draft.kind !== "social_post" ? [draft.url] : [];
  const urls = [...main, ...draft.links.map((link) => link.url)];
  return urls.map((url) => (
    <a key={url} className="preview-link" href={url} target="_blank" rel="noopener noreferrer">
      <LinkMark size={15} />
      <span>{shortUrl(url)}</span>
    </a>
  ));
}

function TagPicker({ tags, onChange }: { tags: TagChoice[]; onChange: (tags: TagChoice[]) => void }) {
  const [name, setName] = useState("");
  const toggle = (picked: string) => onChange(tags.map((tag) => (tag.name === picked ? { ...tag, on: !tag.on } : tag)));
  const add = () => {
    const added = name.trim();
    setName("");
    if (added) onChange([...tags.filter((tag) => tag.name.toLowerCase() !== added.toLowerCase()), { name: added, on: true }]);
  };
  const onKeyDown = (event: KeyboardEvent) => {
    if (event.key !== "Enter" || event.nativeEvent.isComposing) return;
    event.preventDefault();
    add();
  };
  return (
    <div className="preview-tags" role="group" aria-label="Tag">
      {tags.map((tag) => (
        <button key={tag.name} type="button" aria-pressed={tag.on} onClick={() => toggle(tag.name)}>
          {tag.name}
        </button>
      ))}
      <input type="text" aria-label="Thêm tag" placeholder="Thêm tag" maxLength={40} value={name} onChange={(event) => setName(event.target.value)} onKeyDown={onKeyDown} onBlur={add} />
    </div>
  );
}
