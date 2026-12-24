"use client";

import { type FormEvent, useEffect, useState } from "react";
import { getTaste, putTaste } from "@/lib/client-api";

type Status = "loading" | "idle" | "saving" | "saved" | "error";

const toList = (value: string) => value.split(",").map((item) => item.trim()).filter(Boolean);

export function TasteForm() {
  const [profile, setProfile] = useState("");
  const [boost, setBoost] = useState("");
  const [mute, setMute] = useState("");
  const [status, setStatus] = useState<Status>("loading");

  useEffect(() => {
    getTaste()
      .then((taste) => {
        setProfile(taste.profile_text);
        setBoost((taste.boost_topics ?? []).join(", "));
        setMute((taste.mute_topics ?? []).join(", "));
        setStatus("idle");
      })
      .catch(() => setStatus("error"));
  }, []);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setStatus("saving");
    try {
      await putTaste({ profile_text: profile, boost_topics: toList(boost), mute_topics: toList(mute) });
      setStatus("saved");
    } catch {
      setStatus("error");
    }
  };

  return <TasteFields {...{ profile, setProfile, boost, setBoost, mute, setMute, status, submit }} />;
}

type FieldsProps = {
  profile: string;
  setProfile: (value: string) => void;
  boost: string;
  setBoost: (value: string) => void;
  mute: string;
  setMute: (value: string) => void;
  status: Status;
  submit: (event: FormEvent) => Promise<void>;
};

const STATUS_TEXT: Partial<Record<Status, string>> = {
  saving: "Đang lưu…",
  saved: "Đã lưu. Áp dụng từ bản tin kế tiếp.",
  error: "Không lưu được, thử lại.",
};

function TasteFields(props: FieldsProps) {
  return (
    <form className="section" onSubmit={(event) => void props.submit(event)}>
      <div className="field">
        <label htmlFor="profile">Gu đọc của bạn</label>
        <small>Mô tả bạn là ai, thích đọc gì, không muốn thấy gì. Dùng khi chấm điểm và tóm tắt.</small>
        <textarea id="profile" className="textarea" value={props.profile} onChange={(e) => props.setProfile(e.target.value)} disabled={props.status === "loading"} />
      </div>
      <div className="field">
        <label htmlFor="boost">Muốn thấy nhiều hơn</label>
        <input id="boost" className="input" placeholder="Rust, self-hosted, MCP" value={props.boost} onChange={(e) => props.setBoost(e.target.value)} />
      </div>
      <div className="field">
        <label htmlFor="mute">Tắt hẳn</label>
        <input id="mute" className="input" placeholder="crypto, drama công ty" value={props.mute} onChange={(e) => props.setMute(e.target.value)} />
      </div>
      <div className="row">
        <button type="submit" className="button" disabled={props.status === "saving" || props.status === "loading"}>
          Lưu gu đọc
        </button>
        <span className="meta" role="status">
          {STATUS_TEXT[props.status] ?? ""}
        </span>
      </div>
    </form>
  );
}
