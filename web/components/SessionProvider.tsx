"use client";

import { createContext, type ReactNode, useContext, useEffect } from "react";
import { getSession } from "@/lib/client-api";

const SessionContext = createContext(false);

export const useAuthenticated = () => useContext(SessionContext);

type Props = { authenticated: boolean; children: ReactNode };

export function SessionProvider({ authenticated, children }: Props) {
  useEffect(() => {
    if (authenticated) void getSession().catch(() => undefined);
  }, [authenticated]);
  return <SessionContext value={authenticated}>{children}</SessionContext>;
}
