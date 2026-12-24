CREATE TABLE sources (
    key TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    slot TEXT NOT NULL CHECK (slot IN ('morning', 'evening')),
    enabled INTEGER NOT NULL DEFAULT 1,
    consecutive_failures INTEGER NOT NULL DEFAULT 0,
    last_error TEXT,
    last_ok_at TEXT,
    last_failed_at TEXT,
    last_item_count INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE runs (
    id INTEGER PRIMARY KEY,
    slot TEXT NOT NULL CHECK (slot IN ('morning', 'evening')),
    edition_date TEXT NOT NULL,
    trigger TEXT NOT NULL DEFAULT 'cron',
    status TEXT NOT NULL CHECK (status IN ('running', 'succeeded', 'failed')),
    started_at TEXT NOT NULL,
    finished_at TEXT,
    collected INTEGER NOT NULL DEFAULT 0,
    scored INTEGER NOT NULL DEFAULT 0,
    selected INTEGER NOT NULL DEFAULT 0,
    errors TEXT NOT NULL DEFAULT '[]',
    usage TEXT,
    cost_usd REAL
);
CREATE INDEX runs_slot_status ON runs (slot, status, id DESC);

CREATE TABLE items (
    id INTEGER PRIMARY KEY,
    canonical_url TEXT NOT NULL UNIQUE,
    url TEXT NOT NULL,
    source TEXT NOT NULL,
    source_group TEXT NOT NULL,
    kind TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    signals TEXT NOT NULL DEFAULT '',
    discussion_url TEXT NOT NULL DEFAULT '',
    image_url TEXT NOT NULL DEFAULT '',
    published_at TEXT,
    meta TEXT NOT NULL DEFAULT '{}',
    raw TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('held', 'scored', 'selected', 'dropped')),
    first_seen_at TEXT NOT NULL,
    first_run_id INTEGER REFERENCES runs (id),
    run_id INTEGER REFERENCES runs (id),
    rank INTEGER,
    score INTEGER,
    score_reason TEXT,
    flags TEXT NOT NULL DEFAULT '[]',
    category TEXT,
    title_vi TEXT,
    hook TEXT,
    bullets TEXT NOT NULL DEFAULT '[]',
    why_it_matters TEXT,
    tags TEXT NOT NULL DEFAULT '[]',
    cover_file TEXT,
    cover_tier INTEGER,
    updated_at TEXT NOT NULL
);
CREATE INDEX items_run_rank ON items (run_id, rank);
CREATE INDEX items_status ON items (status);

CREATE TABLE item_contents (
    item_id INTEGER PRIMARY KEY REFERENCES items (id) ON DELETE CASCADE,
    text TEXT NOT NULL DEFAULT '',
    method TEXT NOT NULL DEFAULT '',
    comments TEXT NOT NULL DEFAULT '[]',
    transcript_status TEXT,
    transcript_attempts INTEGER NOT NULL DEFAULT 0,
    fetched_at TEXT NOT NULL
);

CREATE TABLE deep_dives (
    item_id INTEGER PRIMARY KEY REFERENCES items (id) ON DELETE CASCADE,
    content TEXT NOT NULL,
    model TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE feedback (
    item_id INTEGER PRIMARY KEY REFERENCES items (id) ON DELETE CASCADE,
    vote TEXT NOT NULL CHECK (vote IN ('like', 'skip')),
    reason TEXT CHECK (reason IN ('pr_ad', 'off_topic', 'already_known', 'too_thin')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX feedback_updated ON feedback (updated_at DESC);

CREATE TABLE tags (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE
);

CREATE TABLE vault_entries (
    id INTEGER PRIMARY KEY,
    item_id INTEGER UNIQUE REFERENCES items (id) ON DELETE SET NULL,
    url TEXT NOT NULL,
    title TEXT NOT NULL,
    hook TEXT NOT NULL DEFAULT '',
    body TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL DEFAULT 'article',
    category TEXT,
    cover_file TEXT,
    note TEXT NOT NULL DEFAULT '',
    tags_text TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE vault_tags (
    entry_id INTEGER NOT NULL REFERENCES vault_entries (id) ON DELETE CASCADE,
    tag_id INTEGER NOT NULL REFERENCES tags (id) ON DELETE CASCADE,
    PRIMARY KEY (entry_id, tag_id)
);

CREATE VIRTUAL TABLE vault_fts USING fts5 (
    title, hook, body, note, tags,
    tokenize = 'unicode61 remove_diacritics 2'
);

CREATE TRIGGER vault_fts_insert AFTER INSERT ON vault_entries BEGIN
    INSERT INTO vault_fts (rowid, title, hook, body, note, tags) VALUES (
        new.id,
        replace(replace(new.title, 'đ', 'd'), 'Đ', 'D'),
        replace(replace(new.hook, 'đ', 'd'), 'Đ', 'D'),
        replace(replace(new.body, 'đ', 'd'), 'Đ', 'D'),
        replace(replace(new.note, 'đ', 'd'), 'Đ', 'D'),
        replace(replace(new.tags_text, 'đ', 'd'), 'Đ', 'D')
    );
END;

CREATE TRIGGER vault_fts_delete AFTER DELETE ON vault_entries BEGIN
    DELETE FROM vault_fts WHERE rowid = old.id;
END;

CREATE TRIGGER vault_fts_update AFTER UPDATE ON vault_entries BEGIN
    DELETE FROM vault_fts WHERE rowid = old.id;
    INSERT INTO vault_fts (rowid, title, hook, body, note, tags) VALUES (
        new.id,
        replace(replace(new.title, 'đ', 'd'), 'Đ', 'D'),
        replace(replace(new.hook, 'đ', 'd'), 'Đ', 'D'),
        replace(replace(new.body, 'đ', 'd'), 'Đ', 'D'),
        replace(replace(new.note, 'đ', 'd'), 'Đ', 'D'),
        replace(replace(new.tags_text, 'đ', 'd'), 'Đ', 'D')
    );
END;

CREATE TABLE jobs (
    id INTEGER PRIMARY KEY,
    kind TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('queued', 'running', 'succeeded', 'failed')),
    payload TEXT NOT NULL DEFAULT '{}',
    result TEXT,
    error TEXT,
    attempts INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX jobs_status ON jobs (status, id);

CREATE TABLE settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
