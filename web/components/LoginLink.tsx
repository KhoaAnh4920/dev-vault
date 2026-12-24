"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { loginPath } from "@/lib/routes";
import { useAuthenticated } from "./SessionProvider";

export function LoginLink() {
  const pathname = usePathname();
  const authenticated = useAuthenticated();
  if (authenticated || pathname === "/login") return null;
  return (
    <Link href={loginPath(pathname)} className="button button-ghost">
      Đăng nhập
    </Link>
  );
}
