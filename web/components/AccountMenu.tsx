"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import { logout } from "@/lib/client-api";
import { User } from "./Icons";
import { LogoutButton } from "./LogoutButton";
import { useAuthenticated } from "./SessionProvider";
import { useDismiss } from "./useDismiss";

export function AccountMenu() {
  const pathname = usePathname();
  if (!useAuthenticated()) return null;
  return <OwnerMenu key={pathname} />;
}

function OwnerMenu() {
  const [open, setOpen] = useState(false);
  const container = useDismiss(open, () => setOpen(false));
  return (
    <div className="account" ref={container}>
      <button type="button" className="icon-button account-button" aria-label="Tài khoản" aria-expanded={open} aria-controls="account-menu" onClick={() => setOpen(!open)}>
        <User />
      </button>
      {open ? (
        <div id="account-menu" className="account-menu">
          <span className="meta">Đã đăng nhập</span>
          <Link href="/vault" onClick={() => setOpen(false)}>
            Kho của tôi
          </Link>
          <Link href="/settings" onClick={() => setOpen(false)}>
            Gu &amp; Cài đặt
          </Link>
          <LogoutButton label="Đăng xuất" action={logout} />
        </div>
      ) : null}
    </div>
  );
}
