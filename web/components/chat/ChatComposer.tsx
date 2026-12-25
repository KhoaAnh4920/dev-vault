"use client";

import { type ChangeEvent, type FormEvent, type KeyboardEvent, type RefObject, useLayoutEffect, useRef, useState } from "react";
import { canSwitch, defaultMode, type SendMode } from "@/lib/chat/detect";
import { activeArticle, ask, dismissArticle, isStreaming, send, stop } from "@/lib/chat/store";
import { ArrowUp, Close, Picture } from "../Icons";
import { type Attachment, type Attachments, IMAGE_TYPES } from "./useAttachments";
import { useChat } from "./useChat";

const QUICK_PROMPTS = ["Phân tích sâu", "Cách cài & chạy thử", "Ưu/nhược điểm"];
const MAX_CHARS = 20000;
const MODES: ReadonlyArray<readonly [SendMode, string]> = [
  ["ingest", "Đọc & lưu Kho"],
  ["chat", "Chỉ hỏi chat"],
];

function QuickPrompts({ disabled }: { disabled: boolean }) {
  return (
    <div className="quick" role="group" aria-label="Gợi ý cho bài đang mở">
      {QUICK_PROMPTS.map((prompt) => (
        <button key={prompt} type="button" disabled={disabled} onClick={() => ask(prompt)}>
          {prompt}
        </button>
      ))}
    </div>
  );
}

function OpenArticlePill({ title }: { title: string }) {
  return (
    <span className="open-article">
      <span>Đang mở: {title}</span>
      <button type="button" aria-label="Bỏ bài này khỏi câu hỏi" onClick={dismissArticle}>
        <Close size={13} />
      </button>
    </span>
  );
}

function ModeSwitch({ mode, onPick }: { mode: SendMode; onPick: (mode: SendMode) => void }) {
  return (
    <div className="mode-switch" role="group" aria-label="Cách xử lý nội dung này">
      {MODES.map(([value, label]) => (
        <button key={value} type="button" aria-pressed={mode === value} onClick={() => onPick(value)}>
          {label}
        </button>
      ))}
    </div>
  );
}

function AttachmentStrip({ items, onRemove }: { items: Attachment[]; onRemove: (key: number) => void }) {
  return (
    <div className="attachments">
      {items.map((item, index) => (
        <span key={item.key} className="attachment" aria-busy={!item.image}>
          <img src={item.preview} alt={`Ảnh ${index + 1}`} />
          <button type="button" aria-label={`Bỏ ảnh ${index + 1}`} onClick={() => onRemove(item.key)}>
            <Close size={13} />
          </button>
        </span>
      ))}
    </div>
  );
}

function AttachButton({ onPick }: { onPick: (files: File[]) => void }) {
  const picker = useRef<HTMLInputElement>(null);
  const onChange = (event: ChangeEvent<HTMLInputElement>) => {
    onPick([...(event.target.files ?? [])]);
    event.target.value = "";
  };
  return (
    <>
      <input ref={picker} type="file" accept={IMAGE_TYPES} multiple hidden onChange={onChange} />
      <button type="button" className="attach" aria-label="Thêm ảnh" title="Thêm ảnh" onClick={() => picker.current?.click()}>
        <Picture size={20} />
      </button>
    </>
  );
}

function useDraft(input: RefObject<HTMLTextAreaElement | null>, attachments: Attachments, hasArticle: boolean) {
  const [text, setText] = useState("");
  const [picked, setPicked] = useState<SendMode | null>(null);
  const content = { text, images: attachments.items.length, hasArticle };
  const switchable = canSwitch(content);
  const mode = switchable && picked ? picked : defaultMode(content);
  useLayoutEffect(() => {
    if (!input.current) return;
    input.current.style.height = "auto";
    input.current.style.height = `${input.current.scrollHeight}px`;
  }, [text, input]);
  const change = (value: string) => {
    setText(value);
    if (!canSwitch({ ...content, text: value })) setPicked(null);
  };
  const reset = () => {
    setText("");
    setPicked(null);
    attachments.clear();
  };
  return { text, mode, switchable, change, reset, setPicked };
}

type ComposerProps = { input: RefObject<HTMLTextAreaElement | null>; attachments: Attachments };

export function ChatComposer({ input, attachments }: ComposerProps) {
  const chat = useChat();
  const article = activeArticle(chat);
  const busy = isStreaming(chat);
  const draft = useDraft(input, attachments, article !== null);
  const empty = !draft.text.trim() && !attachments.items.length;

  const submitDraft = () => {
    if (busy || empty || attachments.uploading) return;
    const images = attachments.items.flatMap((item) => (item.image ? [item.image] : []));
    send({ text: draft.text, images, mode: draft.mode });
    draft.reset();
  };
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (busy) stop();
    else submitDraft();
  };
  const onKeyDown = (event: KeyboardEvent) => {
    if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing || event.keyCode === 229) return;
    event.preventDefault();
    submitDraft();
  };
  const placeholder = article ? "Hỏi về bài này" : "Hỏi, dán link hoặc ảnh";

  return (
    <footer className="composer">
      {article ? <QuickPrompts disabled={busy} /> : null}
      {attachments.problem ? <p className="composer-problem" role="alert">{attachments.problem}</p> : null}
      {draft.switchable ? <ModeSwitch mode={draft.mode} onPick={draft.setPicked} /> : null}
      <form onSubmit={submit}>
        {article ? <OpenArticlePill title={article.title} /> : null}
        {attachments.items.length ? <AttachmentStrip items={attachments.items} onRemove={attachments.drop} /> : null}
        <div className="composer-row">
          <AttachButton onPick={attachments.add} />
          <textarea ref={input} rows={1} value={draft.text} maxLength={MAX_CHARS} aria-label="Câu hỏi" enterKeyHint="send" placeholder={placeholder} onChange={(event) => draft.change(event.target.value)} onKeyDown={onKeyDown} onPaste={attachments.onPaste} />
          <button type="submit" className="send" aria-label={busy ? "Dừng" : "Gửi"} disabled={!busy && (empty || attachments.uploading)}>
            {busy ? <span className="stop-mark" /> : <ArrowUp size={19} />}
          </button>
        </div>
      </form>
    </footer>
  );
}
