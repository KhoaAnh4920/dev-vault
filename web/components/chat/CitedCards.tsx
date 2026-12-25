import Link from "next/link";
import { setOpen } from "@/lib/chat/store";
import type { CitedCard } from "@/lib/chat/types";
import { CoverImage } from "../CoverImage";
import { SIDE_BY_SIDE } from "./useMediaQuery";

const shortDate = (iso: string) => iso.split("-").reverse().slice(0, 2).join("/");

const whenText = (card: CitedCard) =>
  card.place === "vault" ? `lưu ${shortDate(card.date)}` : `${card.lane === "toys" ? "tối" : "sáng"} ${shortDate(card.date)}`;

const closeWhenCovering = () => {
  if (!window.matchMedia(SIDE_BY_SIDE).matches) setOpen(false);
};

function CardBody({ card }: { card: CitedCard }) {
  return (
    <>
      <CoverImage src={card.coverUrl} category={card.category} />
      <span className="cited-text">
        <span className="cited-title">{card.title}</span>
        <span className="meta">
          <b data-place={card.place}>{card.place === "vault" ? "Kho" : "Bản tin"}</b> · {whenText(card)}
        </span>
      </span>
    </>
  );
}

export function CitedCards({ cards }: { cards: CitedCard[] }) {
  if (!cards.length) return null;
  return (
    <div className="cited">
      {cards.map((card) =>
        card.itemId === null ? (
          <a key={card.ref} className="cited-card" href={card.url} target="_blank" rel="noopener noreferrer">
            <CardBody card={card} />
          </a>
        ) : (
          <Link key={card.ref} className="cited-card" href={`/items/${card.itemId}`} onClick={closeWhenCovering}>
            <CardBody card={card} />
          </Link>
        ),
      )}
    </div>
  );
}
