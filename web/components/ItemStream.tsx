"use client";

import { groupByDay } from "@/lib/feed";
import { dayLabel } from "@/lib/format";
import type { ItemQuery } from "@/lib/item-query";
import type { ItemsPage } from "@/lib/types";
import { StreamRow } from "./Stories";
import { useItemStream } from "./useItemStream";

export function ItemStream({ query, initial }: { query: ItemQuery; initial: ItemsPage }) {
  const { items, hasMore, status, loadMore } = useItemStream(query, initial);
  return (
    <div className="stream">
      {groupByDay(items).map(({ day, cards }) => (
        <section key={day}>
          <h3 className="stream-day">
            <time dateTime={day}>{dayLabel(day)}</time>
          </h3>
          {cards.map((card) => (
            <StreamRow key={card.id} card={card} />
          ))}
        </section>
      ))}
      {status === "error" ? <p className="meta" role="alert">Không tải thêm được, thử lại nhé.</p> : null}
      {hasMore ? (
        <button type="button" className="button button-ghost stream-more" disabled={status === "loading"} onClick={() => void loadMore()}>
          {status === "loading" ? "Đang tải…" : "Xem thêm"}
        </button>
      ) : null}
    </div>
  );
}
