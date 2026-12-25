import type { ItemDetail } from "@/lib/types";
import { InlineText } from "./InlineText";

type Body = Pick<ItemDetail, "bullets" | "why_it_matters" | "tags">;

export function ArticleBody({ item }: { item: Body }) {
  return (
    <>
      {item.bullets.length ? (
        <ul className="article-points">
          {item.bullets.map((point) => (
            <li key={point}>
              <InlineText text={point} />
            </li>
          ))}
        </ul>
      ) : null}
      {item.why_it_matters ? (
        <div className="why">
          <b>Vì sao đáng đọc</b>
          <InlineText text={item.why_it_matters} />
        </div>
      ) : null}
      {item.tags.length ? (
        <div className="row">
          {item.tags.map((tag) => (
            <span key={tag} className="tag">
              {tag}
            </span>
          ))}
        </div>
      ) : null}
    </>
  );
}
