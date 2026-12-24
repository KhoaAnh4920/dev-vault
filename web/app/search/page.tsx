import type { Metadata } from "next";
import { ItemStream } from "@/components/ItemStream";
import { SearchBox } from "@/components/SearchBox";
import { fetchItems } from "@/lib/server-api";

export const metadata: Metadata = { title: "Tìm kiếm" };

const MAX_QUERY = 200;

type Props = { searchParams: Promise<{ q?: string | string[] }> };

export default async function SearchPage({ searchParams }: Props) {
  const { q } = await searchParams;
  const query = (typeof q === "string" ? q : "").trim().slice(0, MAX_QUERY);
  return (
    <section className="section">
      <div className="section-head">
        <h1>Tìm kiếm</h1>
      </div>
      <SearchBox key={query} id="search-q" query={query} autoFocus={!query} />
      {query ? <SearchResults query={query} /> : <p className="empty">Nhập từ khoá để tìm trong toàn bộ tin đã đăng.</p>}
    </section>
  );
}

async function SearchResults({ query }: { query: string }) {
  const page = await fetchItems({ q: query });
  if (!page) return <p className="empty">Không tìm được lúc này. Thử lại sau ít phút.</p>;
  if (!page.items.length) return <p className="empty">Không có bài nào khớp với “{query}”.</p>;
  return <ItemStream key={query} query={{ q: query }} initial={page} />;
}
