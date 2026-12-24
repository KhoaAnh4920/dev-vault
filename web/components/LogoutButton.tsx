"use client";

import { useState } from "react";

type LogoutProps = { label: string; action: () => Promise<void> };

export function LogoutButton({ label, action }: LogoutProps) {
  const [failed, setFailed] = useState(false);
  const submit = async () => {
    try {
      await action();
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
