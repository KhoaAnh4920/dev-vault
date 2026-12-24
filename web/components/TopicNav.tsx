import Link from "next/link";
import { TOPICS } from "@/lib/topics";

export function TopicNav({ active }: { active?: string }) {
  return (
    <nav className="chips" aria-label="Chuyên mục tin">
      <Link href="/" className="chip" aria-current={active ? undefined : "page"}>
        Tất cả
      </Link>
      {TOPICS.map(({ slug, label }) => (
        <Link key={slug} href={`/category/${slug}`} className="chip" aria-current={active === slug ? "page" : undefined}>
          {label}
        </Link>
      ))}
    </nav>
  );
}
