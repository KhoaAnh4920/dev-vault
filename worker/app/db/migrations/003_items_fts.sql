CREATE VIEW items_search_text AS
SELECT
    id,
    replace(replace(coalesce(title_vi, '') || ' ' || title, 'đ', 'd'), 'Đ', 'D') AS title,
    replace(replace(coalesce(hook, ''), 'đ', 'd'), 'Đ', 'D') AS hook,
    replace(replace(
        coalesce((SELECT group_concat(value, ' ') FROM json_each(items.bullets)), '')
        || ' ' || coalesce(why_it_matters, ''), 'đ', 'd'), 'Đ', 'D') AS body,
    replace(replace(
        coalesce((SELECT group_concat(value, ' ') FROM json_each(items.tags)), ''), 'đ', 'd'), 'Đ', 'D') AS tags,
    replace(replace(source, 'đ', 'd'), 'Đ', 'D') AS source
FROM items
WHERE status = 'selected';

CREATE VIRTUAL TABLE items_fts USING fts5 (
    title, hook, body, tags, source,
    tokenize = 'unicode61 remove_diacritics 2'
);

CREATE TRIGGER items_fts_insert AFTER INSERT ON items WHEN new.status = 'selected' BEGIN
    INSERT INTO items_fts (rowid, title, hook, body, tags, source)
    SELECT id, title, hook, body, tags, source FROM items_search_text WHERE id = new.id;
END;

CREATE TRIGGER items_fts_update
AFTER UPDATE OF status, title, title_vi, hook, bullets, why_it_matters, tags, source ON items BEGIN
    DELETE FROM items_fts WHERE rowid = old.id;
    INSERT INTO items_fts (rowid, title, hook, body, tags, source)
    SELECT id, title, hook, body, tags, source FROM items_search_text WHERE id = new.id;
END;

CREATE TRIGGER items_fts_delete AFTER DELETE ON items BEGIN
    DELETE FROM items_fts WHERE rowid = old.id;
END;

INSERT INTO items_fts (rowid, title, hook, body, tags, source)
SELECT id, title, hook, body, tags, source FROM items_search_text;
