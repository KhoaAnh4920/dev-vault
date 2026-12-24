"use client";

import { logout, logoutAll } from "@/lib/client-api";
import { LogoutButton } from "./LogoutButton";

export function SessionSection() {
  return (
    <section className="field">
      <small>Mất máy hoặc nghi lộ phiên? Đăng xuất mọi thiết bị, kể cả thiết bị này.</small>
      <div className="row">
        <LogoutButton label="Đăng xuất" action={logout} />
        <LogoutButton label="Đăng xuất mọi thiết bị" action={logoutAll} />
      </div>
    </section>
  );
}
