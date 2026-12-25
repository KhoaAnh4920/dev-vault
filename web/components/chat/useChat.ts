"use client";

import { useSyncExternalStore } from "react";
import { getChat, getServerChat, subscribe } from "@/lib/chat/store";

export const useChat = () => useSyncExternalStore(subscribe, getChat, getServerChat);
