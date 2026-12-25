"use client";

import { type FormEvent, type KeyboardEvent, type RefObject, useLayoutEffect, useState } from "react";
import { activeArticle, ask, dismissArticle, isStreaming, stop } from "@/lib/chat/store";
import { ArrowUp, Close } from "../Icons";
import { useChat } from "./useChat";

const QUICK_PROMPTS = ["Phân tích sâu", "Cách cài & chạy thử", "Ưu/nhược điểm"];
const MAX_CHARS = 4000;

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

export function ChatComposer({ input }: { input: RefObject<HTMLTextAreaElement | null> }) {
  const chat = useChat();
  const [draft, setDraft] = useState("");
  const article = activeArticle(chat);
  const busy = isStreaming(chat);

  useLayoutEffect(() => {
    if (!input.current) return;
    input.current.style.height = "auto";
    input.current.style.height = `${input.current.scrollHeight}px`;
  }, [draft, input]);

  const send = () => {
    if (busy || !draft.trim()) return;
    ask(draft);
    setDraft("");
  };
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (busy) stop();
    else send();
  };
  const onKeyDown = (event: KeyboardEvent) => {
    if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing || event.keyCode === 229) return;
    event.preventDefault();
    send();
  };

  return (
    <footer className="composer">
      {article ? <QuickPrompts disabled={busy} /> : null}
      <form onSubmit={submit}>
        {article ? <OpenArticlePill title={article.title} /> : null}
        <div className="composer-row">
          <textarea ref={input} rows={1} value={draft} maxLength={MAX_CHARS} aria-label="Câu hỏi" enterKeyHint="send" placeholder={article ? "Hỏi về bài này" : "Hỏi tin cũ hoặc Kho"} onChange={(event) => setDraft(event.target.value)} onKeyDown={onKeyDown} />
          <button type="submit" className="send" aria-label={busy ? "Dừng" : "Gửi"} disabled={!busy && !draft.trim()}>
            {busy ? <span className="stop-mark" /> : <ArrowUp size={19} />}
          </button>
        </div>
      </form>
    </footer>
  );
}
