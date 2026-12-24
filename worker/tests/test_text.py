from app.sources.text import canonical_url, classify_kind, clean_text, github_repo, youtube_id
from app.sources.youtube import age_hours


def test_clean_text_strips_html_and_limits():
    assert clean_text("<p>Hello&nbsp;<b>world</b></p>", 8) == "Hello wo"


def test_github_repo_only_matches_repo_root():
    assert github_repo("https://github.com/anthropics/claude-code") == "anthropics/claude-code"
    assert github_repo("https://github.com/anthropics/claude-code/issues/1") == ""


def test_classify_kind():
    assert classify_kind("https://github.com/a/b") == "repo"
    assert classify_kind("https://www.youtube.com/watch?v=EWvNQjAaOHw") == "video"
    assert classify_kind("https://example.com/post") == "article"
    assert youtube_id("https://youtu.be/EWvNQjAaOHw") == "EWvNQjAaOHw"


def test_canonical_url_drops_tracking_and_www():
    assert canonical_url("https://www.Example.com/a/?utm_source=x&id=2") == "https://example.com/a?id=2"


def test_age_hours_ignores_view_counts():
    assert age_hours("3M views 1y ago") == 8760
    assert age_hours("12K views 5 hours ago") == 5
    assert age_hours("3M views 2mo ago") == 1440
    assert age_hours("3M views") is None
