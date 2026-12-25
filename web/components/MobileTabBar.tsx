"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { setOpen } from "@/lib/chat/store";
import { Archive, Chat, Newspaper, Sliders } from "./Icons";

const ARTICLE_PATH = /^\/items\/[^/]+$/;

export function MobileTabBar() {
  const pathname = usePathname();
  if (ARTICLE_PATH.test(pathname)) return null;
  const current = (href: string) => (pathname === href ? "page" : undefined);
  return (
    <nav className="tab-bar" aria-label="Điều hướng nhanh">
      <Link href="/" aria-current={current("/")}>
        <Newspaper size={22} />
        Trang chủ
      </Link>
      <Link href="/vault" aria-current={pathname.startsWith("/vault/") ? "page" : current("/vault")}>
        <Archive size={22} />
        Kho
      </Link>
      <button type="button" aria-haspopup="dialog" onClick={() => setOpen(true)}>
        <Chat size={22} />
        Hỏi AI
      </button>
      <Link href="/settings" aria-current={current("/settings")}>
        <Sliders size={22} />
        Cài đặt
      </Link>
    </nav>
  );
}
