ALTER TABLE vault_entries ADD COLUMN canonical_url TEXT NOT NULL DEFAULT '';
ALTER TABLE vault_entries ADD COLUMN details TEXT;

UPDATE vault_entries SET canonical_url = coalesce(
    (SELECT items.canonical_url FROM items WHERE items.id = vault_entries.item_id), url
);
CREATE INDEX vault_entries_canonical ON vault_entries (canonical_url) WHERE canonical_url <> '';

CREATE TABLE ingest_drafts (
    id TEXT PRIMARY KEY,
    status TEXT NOT NULL CHECK (status IN ('running', 'ready', 'failed')),
    item_id INTEGER REFERENCES items (id) ON DELETE SET NULL,
    vault_id INTEGER REFERENCES vault_entries (id) ON DELETE SET NULL,
    payload TEXT NOT NULL DEFAULT '{}',
    error TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX ingest_drafts_created ON ingest_drafts (created_at);
