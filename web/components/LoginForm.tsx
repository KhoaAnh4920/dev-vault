"use client";

import { type FormEvent, useState } from "react";
import { ApiError, login } from "@/lib/client-api";

const errorText = (error: unknown): string => {
  const status = error instanceof ApiError ? error.status : 0;
  if (status === 401) return "Sai tên đăng nhập hoặc mật khẩu.";
  if (status === 429) return "Nhập sai quá nhiều lần. Thử lại sau 15 phút.";
  return "Không đăng nhập được, thử lại sau.";
};

export function LoginForm({ next }: { next: string }) {
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setPending(true);
    setError("");
    try {
      await login(String(data.get("username")), String(data.get("password")));
      window.location.assign(next);
    } catch (cause) {
      setError(errorText(cause));
      setPending(false);
    }
  };

  return <LoginFields error={error} pending={pending} onSubmit={submit} />;
}

type FieldsProps = {
  error: string;
  pending: boolean;
  onSubmit: (event: FormEvent<HTMLFormElement>) => Promise<void>;
};

function LoginFields({ error, pending, onSubmit }: FieldsProps) {
  return (
    <form className="login" method="post" onSubmit={(event) => void onSubmit(event)}>
      <h1>Đăng nhập</h1>
      <div className="field">
        <label htmlFor="username">Tên đăng nhập</label>
        <input id="username" name="username" className="input" autoComplete="username" autoCapitalize="none" spellCheck={false} maxLength={64} required />
      </div>
      <div className="field">
        <label htmlFor="password">Mật khẩu</label>
        <input id="password" name="password" type="password" className="input" autoComplete="current-password" maxLength={256} required />
      </div>
      <button type="submit" className="button" disabled={pending}>
        {pending ? "Đang đăng nhập…" : "Đăng nhập"}
      </button>
      <p className="login-error" role="alert">
        {error}
      </p>
    </form>
  );
}
