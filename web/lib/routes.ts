const BASE = "http://local.invalid";

export const loginPath = (next: string): string => `/login?next=${encodeURIComponent(next)}`;

export function safeNextPath(value: string | string[] | undefined): string {
  if (typeof value !== "string" || !value.startsWith("/") || !URL.canParse(value, BASE)) return "/";
  const url = new URL(value, BASE);
  const path = `${url.pathname}${url.search}`;
  return url.origin !== BASE || path.startsWith("//") || url.pathname === "/login" ? "/" : path;
}
