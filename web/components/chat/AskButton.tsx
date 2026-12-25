"use client";

import { setOpen } from "@/lib/chat/store";
import { Chat } from "../Icons";
import { useAuthenticated } from "../SessionProvider";
import { useChat } from "./useChat";

export function AskButton({ variant }: { variant: "masthead" | "dock" }) {
  const authenticated = useAuthenticated();
  const { open } = useChat();
  if (!authenticated) return null;
  return (
    <button type="button" className={`ask ask-${variant}`} aria-expanded={open} aria-keyshortcuts="Meta+K Control+K" onClick={() => setOpen(!open)}>
      <Chat size={17} />
      Hỏi AI
      {variant === "masthead" ? <kbd>⌘K</kbd> : null}
    </button>
  );
}
