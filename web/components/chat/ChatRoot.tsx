"use client";

import dynamic from "next/dynamic";
import { useEffect } from "react";
import { clearChat, getChat, hydrateChat, persistNow, setOpen } from "@/lib/chat/store";
import { MobileTabBar } from "../MobileTabBar";
import { useAuthenticated } from "../SessionProvider";
import { useChat } from "./useChat";

const ChatPanel = dynamic(() => import("./ChatPanel").then((module) => module.ChatPanel), { ssr: false });

export function ChatRoot() {
  const authenticated = useAuthenticated();
  useEffect(() => {
    if (!authenticated) clearChat();
  }, [authenticated]);
  return authenticated ? <OwnerChat /> : null;
}

function onKeyDown(event: KeyboardEvent) {
  if ((event.metaKey || event.ctrlKey) && !event.shiftKey && !event.altKey && event.key.toLowerCase() === "k") {
    event.preventDefault();
    setOpen(!getChat().open);
  } else if (event.key === "Escape" && getChat().open && !event.defaultPrevented && !event.isComposing) setOpen(false);
}

function OwnerChat() {
  const { open } = useChat();
  useEffect(() => {
    hydrateChat();
    window.addEventListener("keydown", onKeyDown);
    window.addEventListener("pagehide", persistNow);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("pagehide", persistNow);
    };
  }, []);
  useEffect(() => {
    document.documentElement.toggleAttribute("data-chat-open", open);
  }, [open]);
  return (
    <>
      <MobileTabBar />
      {open ? <ChatPanel /> : null}
    </>
  );
}
