"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { memo, useState } from "react";
import { markNoteSaved, retry } from "@/lib/chat/store";
import type { AssistantMessage } from "@/lib/chat/types";
import { addVaultNote } from "@/lib/client-api";
import { rememberOwnerState } from "@/lib/client-cache";
import { loginPath } from "@/lib/routes";
import { Bookmark, Check } from "../Icons";
import { CitedCards } from "./CitedCards";
import { CopyButton } from "./CopyButton";
import { IngestResult } from "./IngestPreview";
import { RichText } from "./RichText";

const NOTICES: Partial<Record<AssistantMessage["state"], string>> = {
  stopped: "Đã dừng.",
  interrupted: "Bị ngắt giữa chừng.",
};

export const ChatAnswer = memo(function ChatAnswer({ answer }: { answer: AssistantMessage }) {
  const streaming = answer.state === "streaming";
  const status = answer.status || (streaming && !answer.content ? "Đang trả lời…" : "");
  return (
    <div className="answer" aria-busy={streaming}>
      {status ? (
        <span className="meta" role="status">
          {status}
        </span>
      ) : null}
      {answer.content ? <RichText text={answer.content} /> : null}
      <CitedCards cards={answer.cards} />
      {answer.ingest ? <IngestResult answerId={answer.id} ingest={answer.ingest} /> : null}
      <Notice answer={answer} />
      {answer.state === "done" && !answer.ingest ? <AnswerActions answer={answer} /> : null}
    </div>
  );
});

function Notice({ answer }: { answer: AssistantMessage }) {
  const pathname = usePathname();
  if (answer.state === "streaming" || answer.state === "done") return null;
  return (
    <div className="answer-notice" role="alert">
      <span>{answer.error || NOTICES[answer.state]}</span>
      {answer.state === "expired" ? (
        <Link href={loginPath(pathname)}>Đăng nhập lại</Link>
      ) : (
        <button type="button" onClick={() => retry(answer)}>
          {answer.ingest ? "Đọc lại" : "Hỏi lại"}
        </button>
      )}
    </div>
  );
}

function AnswerActions({ answer }: { answer: AssistantMessage }) {
  return (
    <div className="answer-actions">
      {answer.itemId !== null ? <SaveNoteButton answer={answer} itemId={answer.itemId} /> : null}
      <CopyButton text={answer.content} label="Sao chép câu trả lời" />
    </div>
  );
}

function SaveNoteButton({ answer, itemId }: { answer: AssistantMessage; itemId: number }) {
  const router = useRouter();
  const [phase, setPhase] = useState<"idle" | "saving" | "failed">("idle");
  const save = async () => {
    setPhase("saving");
    try {
      const entry = await addVaultNote(itemId, answer.question, answer.content);
      rememberOwnerState(itemId, { vault_id: entry.id, has_note: true });
      markNoteSaved(answer.id);
      setPhase("idle");
      router.refresh();
    } catch {
      setPhase("failed");
    }
  };
  const label = answer.noteSaved ? "Đã lưu vào ghi chú" : phase === "failed" ? "Chưa lưu được, thử lại" : "Lưu vào ghi chú";
  return (
    <button type="button" className="save-note" data-saved={answer.noteSaved} disabled={answer.noteSaved || phase === "saving"} onClick={() => void save()}>
      {answer.noteSaved ? <Check /> : <Bookmark />}
      {phase === "saving" ? "Đang lưu…" : label}
    </button>
  );
}
