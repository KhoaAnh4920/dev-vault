"use client";

import { useState } from "react";
import { clearChat } from "@/lib/chat/store";

type LogoutProps = { label: string; action: () => Promise<void> };

export function LogoutButton({ label, action }: LogoutProps) {
  const [failed, setFailed] = useState(false);
  const submit = async () => {
    try {
      await action();
      clearChat();
      window.location.assign("/");
    } catch {
      setFailed(true);
    }
  };
  return (
    <button type="button" className="button button-ghost" onClick={() => void submit()}>
      {failed ? "Lỗi, thử lại" : label}
    </button>
  );
}
