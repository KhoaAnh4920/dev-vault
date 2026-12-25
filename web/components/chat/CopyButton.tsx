"use client";

import { useState } from "react";
import { Check, Copy } from "../Icons";

const FEEDBACK_MS = 1600;

export function CopyButton({ text, label }: { text: string; label: string }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), FEEDBACK_MS);
    } catch {
      setCopied(false);
    }
  };
  return (
    <button type="button" className="copy" aria-label={copied ? "Đã sao chép" : label} title={label} onClick={() => void copy()}>
      {copied ? <Check /> : <Copy />}
    </button>
  );
}
