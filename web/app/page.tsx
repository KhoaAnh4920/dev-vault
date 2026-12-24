import { HomeFeed } from "@/components/HomeFeed";
import { ItemStream } from "@/components/ItemStream";
import { TopicNav } from "@/components/TopicNav";
import { feedCards } from "@/lib/feed";
import type { ItemQuery } from "@/lib/item-query";
import { fetchFeed, fetchItems } from "@/lib/server-api";
import type { Feed } from "@/lib/types";

export default async function HomePage() {
  const feed = await fetchFeed();
  if (!feed) return <p className="empty">Không tải được bản tin. Thử tải lại trang sau ít phút.</p>;
  if (!feed.morning && !feed.evening) return <p className="empty">Chưa có bản tin nào.</p>;
  return (
    <>
      <TopicNav />
      <HomeFeed feed={feed} />
      <EarlierNews feed={feed} />
    </>
  );
}

async function EarlierNews({ feed }: { feed: Feed }) {
  const query: ItemQuery = { exclude_ids: feedCards(feed).map((card) => card.id).join(",") };
  const page = await fetchItems(query);
  if (!page?.items.length) return null;
  return (
    <section className="section">
      <div className="section-head">
        <h2>Tin trước đó</h2>
      </div>
      <ItemStream key={query.exclude_ids} query={query} initial={page} />
    </section>
  );
}
