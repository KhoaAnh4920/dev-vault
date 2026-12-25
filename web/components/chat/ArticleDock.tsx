"use client";

import type { ItemDetail } from "@/lib/types";
import { ActionBar } from "../ActionBar";
import { useAuthenticated } from "../SessionProvider";
import { ArticleContext } from "./ArticleContext";
import { AskButton } from "./AskButton";

export function ArticleDock({ item }: { item: ItemDetail }) {
  if (!useAuthenticated()) return null;
  return (
    <div className="article-dock">
      <ArticleContext id={item.id} title={item.title} />
      <ActionBar key={item.vault_id ?? "unsaved"} card={item} />
      <AskButton variant="dock" />
    </div>
  );
}
