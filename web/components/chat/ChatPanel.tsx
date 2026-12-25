"use client";

import { useEffect, useLayoutEffect, useRef } from "react";
import { activeArticle, ask, newConversation, setOpen } from "@/lib/chat/store";
import type { ChatMessage, UserMessage } from "@/lib/chat/types";
import { Close, Compose } from "../Icons";
import { ChatAnswer } from "./ChatAnswer";
import { ChatComposer } from "./ChatComposer";
import { useChat } from "./useChat";
import { MOBILE, useMediaQuery } from "./useMediaQuery";
import { useAttachments } from "./useAttachments";
import { useMobileSheet } from "./useMobileSheet";

const STARTERS = ["Đã lưu gì để quản lý Docker trên mini PC?", "Tuần này có gì mới về AI coding?", "Đồ chơi dev nào điểm cao nhất tuần này?"];
const STICK_DISTANCE = 80;

export function ChatPanel() {
  const chat = useChat();
  const mobile = useMediaQuery(MOBILE);
  const panel = useRef<HTMLElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const attachments = useAttachments();
  useMobileSheet(panel, mobile);
  useEffect(() => {
    const previous = document.activeElement;
    if (!window.matchMedia(MOBILE).matches) input.current?.focus();
    return () => {
      requestAnimationFrame(() => {
        if (previous instanceof HTMLElement && previous.isConnected) previous.focus({ preventScroll: true });
      });
    };
  }, []);
  return (
    <>
      {mobile ? <div className="chat-scrim" onClick={() => setOpen(false)} /> : null}
      <section ref={panel} className="chat" role="dialog" aria-modal={mobile} aria-label="Hỏi AI" data-sheet={activeArticle(chat) ? "partial" : "full"} data-dropping={attachments.dropping} {...attachments.dropZone}>
        <ChatHeader />
        <Thread messages={chat.messages} />
        <ChatComposer input={input} attachments={attachments} />
        {attachments.dropping ? <div className="drop-hint">Thả ảnh vào đây</div> : null}
      </section>
    </>
  );
}

function ChatHeader() {
  return (
    <header className="chat-head">
      <h2>Hỏi AI</h2>
      <button type="button" aria-label="Cuộc trò chuyện mới" title="Cuộc trò chuyện mới" onClick={newConversation}>
        <Compose size={19} />
      </button>
      <button type="button" aria-label="Đóng" title="Đóng (Esc)" onClick={() => setOpen(false)}>
        <Close size={20} />
      </button>
    </header>
  );
}

function Thread({ messages }: { messages: ChatMessage[] }) {
  const thread = useRef<HTMLDivElement>(null);
  const stick = useRef(true);
  const count = useRef(messages.length);
  useLayoutEffect(() => {
    if (messages.length > count.current) stick.current = true;
    count.current = messages.length;
    if (stick.current && thread.current) thread.current.scrollTop = thread.current.scrollHeight;
  }, [messages]);
  const onScroll = () => {
    const element = thread.current;
    if (element) stick.current = element.scrollHeight - element.scrollTop - element.clientHeight < STICK_DISTANCE;
  };
  return (
    <div className="thread" ref={thread} onScroll={onScroll}>
      {messages.length ? null : <Starters />}
      {messages.map((message) =>
        message.role === "user" ? (
          <Question key={message.id} message={message} />
        ) : (
          <ChatAnswer key={message.id} answer={message} />
        ),
      )}
    </div>
  );
}

function Question({ message }: { message: UserMessage }) {
  return (
    <div className="asked">
      {message.images?.length ? (
        <div className="asked-images">
          {message.images.map((image, index) => (
            <img key={image.id} src={image.url} alt={`Ảnh ${index + 1} đã gửi`} loading="lazy" />
          ))}
        </div>
      ) : null}
      {message.content ? <p className="question">{message.content}</p> : null}
    </div>
  );
}

function Starters() {
  return (
    <div className="starters">
      <h3>Thử hỏi</h3>
      {STARTERS.map((starter) => (
        <button key={starter} type="button" onClick={() => ask(starter, null)}>
          {starter}
        </button>
      ))}
    </div>
  );
}
