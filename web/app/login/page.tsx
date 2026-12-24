import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { LoginForm } from "@/components/LoginForm";
import { safeNextPath } from "@/lib/routes";
import { fetchSession } from "@/lib/server-api";

export const metadata: Metadata = { title: "Đăng nhập" };

type Props = { searchParams: Promise<{ next?: string | string[] }> };

export default async function LoginPage({ searchParams }: Props) {
  const next = safeNextPath((await searchParams).next);
  if ((await fetchSession())?.authenticated) redirect(next);
  return <LoginForm next={next} />;
}
