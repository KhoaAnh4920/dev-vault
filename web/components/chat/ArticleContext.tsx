"use client";

import { useEffect } from "react";
import { setArticle } from "@/lib/chat/store";
import type { OpenArticle } from "@/lib/chat/types";

export function ArticleContext({ id, title }: OpenArticle) {
  useEffect(() => {
    setArticle({ id, title });
    return () => setArticle(null);
  }, [id, title]);
  return null;
}
