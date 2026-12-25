"use client";

import { FEEDBACK_REASONS } from "@/lib/categories";
import type { Card } from "@/lib/types";
import { Bookmark, ThumbDown, ThumbUp } from "./Icons";
import { useAuthenticated } from "./SessionProvider";
import { useItemActions } from "./useItemActions";

type Props = { card: Pick<Card, "id" | "vote" | "vote_reason" | "vault_id" | "has_note">; label?: string };

export function ActionBar(props: Props) {
  if (useAuthenticated()) return <OwnerActions {...props} />;
  if (!props.label) return null;
  return (
    <div className="actions">
      <span className="meta">{props.label}</span>
    </div>
  );
}

function OwnerActions({ card, label }: Props) {
  const actions = useItemActions(card);
  return (
    <div className="actions" data-vote={actions.vote ?? ""}>
      {label ? <span className="meta" style={{ flex: 1, minWidth: 0 }}>{label}</span> : null}
      <button type="button" className="action" data-kind="like" aria-pressed={actions.vote === "like"} aria-label="Thích" onClick={actions.toggleLike}>
        <ThumbUp />
      </button>
      <button type="button" className="action" data-kind="skip" aria-pressed={actions.vote === "skip"} aria-label="Bỏ qua" onClick={actions.toggleSkip}>
        <ThumbDown />
      </button>
      <button
        type="button"
        className="action"
        data-kind="save"
        aria-pressed={actions.vaultId !== null}
        aria-label={actions.vaultId !== null ? "Bỏ khỏi Kho" : "Lưu vào Kho"}
        onClick={() => void actions.toggleSave()}
      >
        <Bookmark />
      </button>
      {actions.askingReason ? <ReasonPicker onPick={actions.pickReason} onClose={() => actions.setAskingReason(false)} /> : null}
    </div>
  );
}

type PickerProps = {
  onPick: (reason: (typeof FEEDBACK_REASONS)[number][0]) => void;
  onClose: () => void;
};

function ReasonPicker({ onPick, onClose }: PickerProps) {
  return (
    <div className="reasons" role="group" aria-label="Lý do bỏ qua">
      <p>Vì sao bỏ qua? Dùng để chấm điểm lần sau.</p>
      <div className="row">
        {FEEDBACK_REASONS.map(([value, text]) => (
          <button key={value} type="button" className="reason" onClick={() => onPick(value)}>
            {text}
          </button>
        ))}
        <button type="button" className="reason" onClick={onClose}>
          Không cần
        </button>
      </div>
    </div>
  );
}
