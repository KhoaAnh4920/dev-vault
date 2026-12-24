"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useAuthenticated } from "./SessionProvider";

const LINKS = [
  { href: "/", label: "Trang chủ", ownerOnly: false },
  { href: "/vault", label: "Kho của tôi", ownerOnly: true },
  { href: "/settings", label: "Gu & Cài đặt", ownerOnly: true },
] as const;

const isActive = (pathname: string, href: string) => (href === "/" ? pathname === "/" : pathname.startsWith(href));

export function NavLinks() {
  const pathname = usePathname();
  const authenticated = useAuthenticated();
  const links = LINKS.filter((link) => authenticated || !link.ownerOnly);
  return (
    <nav className={links.length > 1 ? "nav" : "nav nav-single"} aria-label="Chuyên mục">
      {links.map(({ href, label }) => (
        <Link key={href} href={href} aria-current={isActive(pathname, href) ? "page" : undefined}>
          {label}
        </Link>
      ))}
    </nav>
  );
}
