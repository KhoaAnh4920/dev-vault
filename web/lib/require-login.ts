import "server-only";
import { redirect } from "next/navigation";
import { loginPath } from "./routes";
import { fetchSession } from "./server-api";

export async function requireLogin(next: string): Promise<void> {
  const session = await fetchSession();
  if (!session) throw new Error("session service unavailable");
  if (!session.authenticated) redirect(loginPath(next));
}
