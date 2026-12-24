"use client";

import { useState } from "react";
import { fallbackCover } from "@/lib/categories";

type Props = { src: string | null; category: string; alt?: string; eager?: boolean };

export function CoverImage({ src, category, alt = "", eager = false }: Props) {
  const fallback = fallbackCover(category);
  const [current, setCurrent] = useState(src ?? fallback);
  return (
    <div className="cover">
      <img
        src={current}
        alt={alt}
        loading={eager ? "eager" : "lazy"}
        decoding="async"
        onError={() => setCurrent((value) => (value === fallback ? value : fallback))}
      />
    </div>
  );
}
