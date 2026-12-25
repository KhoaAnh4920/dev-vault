"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { forgetSavedNotes } from "@/lib/chat/store";
import { removeFromVault, saveToVault, sendFeedback } from "@/lib/client-api";
import { type OwnerState, ownerStateOf, rememberOwnerState } from "@/lib/client-cache";
import { confirmNoteLoss } from "@/lib/vault-note";
import type { Card, FeedbackReason, Vote } from "@/lib/types";

type Initial = Pick<Card, "id" | "vote" | "vote_reason" | "vault_id" | "has_note">;

export function useItemActions(card: Initial) {
  const router = useRouter();
  const [initial] = useState<Initial>(() => ({ ...card, ...ownerStateOf(card.id) }));
  const [vote, setVote] = useState<Vote | null>(initial.vote ?? null);
  const [reason, setReason] = useState<FeedbackReason | null>(initial.vote_reason ?? null);
  const [vaultId, setVaultId] = useState<number | null>(initial.vault_id ?? null);
  const [hasNote, setHasNote] = useState(initial.has_note ?? false);
  const [askingReason, setAskingReason] = useState(false);

  const remember = (change: Partial<OwnerState>) =>
    rememberOwnerState(initial.id, { vote, vote_reason: reason, vault_id: vaultId, has_note: hasNote, ...change });

  const applyVote = async (next: Vote | null, nextReason: FeedbackReason | null) => {
    const previous = { vote, reason };
    setVote(next);
    setReason(nextReason);
    try {
      await sendFeedback(initial.id, next, nextReason);
      remember({ vote: next, vote_reason: nextReason });
    } catch {
      setVote(previous.vote);
      setReason(previous.reason);
    }
  };

  const toggleLike = () => {
    setAskingReason(false);
    void applyVote(vote === "like" ? null : "like", null);
  };

  const toggleSkip = () => {
    const skipping = vote !== "skip";
    setAskingReason(skipping);
    void applyVote(skipping ? "skip" : null, null);
  };

  const pickReason = (picked: FeedbackReason) => {
    setAskingReason(false);
    void applyVote("skip", picked);
  };

  const toggleSave = async () => {
    if (vaultId !== null && hasNote && !confirmNoteLoss()) return;
    try {
      const entry = vaultId === null ? await saveToVault(initial.id) : (await removeFromVault(vaultId), null);
      const next = { vault_id: entry?.id ?? null, has_note: Boolean(entry?.note) };
      setVaultId(next.vault_id);
      setHasNote(next.has_note);
      remember(next);
      if (entry) return;
      forgetSavedNotes(initial.id);
      if (hasNote) router.refresh();
    } catch {
      setVaultId(vaultId);
    }
  };

  return { vote, reason, vaultId, askingReason, toggleLike, toggleSkip, pickReason, toggleSave, setAskingReason };
}
