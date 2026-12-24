"use client";

import { useState } from "react";
import { removeFromVault, saveToVault, sendFeedback } from "@/lib/client-api";
import { type OwnerState, ownerStateOf, rememberOwnerState } from "@/lib/client-cache";
import type { Card, FeedbackReason, Vote } from "@/lib/types";

type Initial = Pick<Card, "id" | "vote" | "vote_reason" | "vault_id">;

export function useItemActions(card: Initial) {
  const [initial] = useState<Initial>(() => ({ ...card, ...ownerStateOf(card.id) }));
  const [vote, setVote] = useState<Vote | null>(initial.vote ?? null);
  const [reason, setReason] = useState<FeedbackReason | null>(initial.vote_reason ?? null);
  const [vaultId, setVaultId] = useState<number | null>(initial.vault_id ?? null);
  const [askingReason, setAskingReason] = useState(false);

  const remember = (change: Partial<OwnerState>) =>
    rememberOwnerState(initial.id, { vote, vote_reason: reason, vault_id: vaultId, ...change });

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
    try {
      const next = vaultId === null ? (await saveToVault(initial.id)).id : (await removeFromVault(vaultId), null);
      setVaultId(next);
      remember({ vault_id: next });
    } catch {
      setVaultId(vaultId);
    }
  };

  return { vote, reason, vaultId, askingReason, toggleLike, toggleSkip, pickReason, toggleSave, setAskingReason };
}
