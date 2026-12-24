from app.llm.schemas import ItemScore
from app.pipeline.models import ScoredItem
from app.pipeline.select import select_top
from app.sources.models import RawItem


def scored(item_id: str, score: int, source: str, group: str = "DEV") -> ScoredItem:
    item = RawItem(source=source, group=group, title=item_id, url=f"https://x.dev/{item_id}")
    return ScoredItem(id=item_id, item=item, score=ItemScore(id=item_id, score=score, reason="r"))


def pick(items: list[ScoredItem], top_n: int = 12) -> list[str]:
    return [p.id for p in select_top(items, top_n=top_n, min_score=7, max_per_source=3)]


def test_hard_floor_never_pads_with_lower_scores():
    assert pick([scored("a", 9, "HN"), scored("b", 6, "X"), scored("c", 5, "Y")]) == ["a"]


def test_source_cap():
    assert pick([scored(f"a{i}", 9, "HN") for i in range(5)]) == ["a0", "a1", "a2"]


def test_no_group_reservation_pushes_out_higher_scores():
    dev = [scored(f"d{i}", 8, f"S{i}") for i in range(3)]
    vn = [scored("vn", 7, "GenK AI", "VIETNAM_TECH")]
    assert pick(dev + vn, top_n=3) == ["d0", "d1", "d2"]


def test_unscored_items_are_skipped():
    item = ScoredItem(id="n", item=RawItem(source="s", group="g", title="t", url="https://u"))
    assert pick([item]) == []
