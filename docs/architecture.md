# Dev Vault — Architecture

```mermaid
flowchart LR
  subgraph Clients
    P[Phone PWA] & L[Laptop PWA]
    TG[Telegram app]
  end
  subgraph N100["Mini PC N100 (Ubuntu, 8GB)"]
    TS["tailscale funnel --https=8443 → 127.0.0.1:3000 (public)"]
    subgraph DV["docker compose project: devvault (own network)"]
      WEB["web: Next.js standalone :3000\nrewrite /api/* + /media/* → worker:8000"]
      subgraph WK["worker: FastAPI + APScheduler (uvicorn --workers 1)"]
        API[REST /api]
        SCH["Scheduler 07:30 / 20:30 ICT + backup 03:15"]
        PIPE["Pipeline: collect → triage → score → select → enrich → summarize → cover"]
        CHAT["Chat agent: DeepSeek tool calling over SQLite, SSE"]
        ING["ingest_service — P2B"]
        BOT["Telegram notifier (P1) + long-polling (P3)"]
        WX[Weather cache 30m]
      end
      VOL[("volume devvault-data\n/data/devvault.db (WAL, FTS5)\n/data/media/covers\n/data/media/ingest (private)\n/data/backups")]
    end
    OLD["Untouched: kvault-* (PG/Redis/MinIO), nextcloud/immich, PM2 :3001/:3002, tailscale / → :3001 + Funnel"]
  end
  subgraph Ext[External APIs]
    DS[DeepSeek deepseek-flash]
    OV[OpenAI Vision — P2B]
    OM[Open-Meteo 10.7769,106.7009]
    SRC["Sources: RSS, HN + Algolia, GitHub API + Trending, DEV.to, Lobste.rs, YouTube"]
    TGA[Telegram Bot API]
  end
  P & L -->|HTTPS *.ts.net:8443| TS --> WEB --> API
  SCH -->|1| PIPE --> SRC
  PIPE -->|1 score + summarize JSON| DS
  PIPE --> VOL
  API -->|2 chat| CHAT --> DS
  CHAT -->|read only| VOL
  CHAT -->|2 link / screenshot| ING --> DS
  BOT -->|3 ping + alert| TGA --> TG
  TG -->|3 link / text / screenshot| TGA -->|getUpdates, P3| BOT --> ING
  ING -->|4 Facebook screenshot| OV
  WX -->|4| OM
  API --> VOL
```

## Data flows
1. **Cron editions** — morning (news) and evening (dev toys). Items already seen in any edition are skipped by canonical URL. Videos whose transcript failed temporarily are held and retried at most twice within 48h. DeepSeek scores in batches with the taste profile and the last 20 votes, a hard floor of 7 picks the edition, then full text is fetched and summarized in Vietnamese. Covers: GitHub card / YouTube thumbnail → og:image or RSS media → Pillow typography cover → static per-category image in the web.
2. **Web feed** — `/api/feed` returns the latest morning and evening editions together. Below them the home page streams every earlier item through `/api/items`, which also backs `/category/[slug]`, `/search` and related items.
3. **Telegram** — own bot token. P1 sends one ping per edition and alerts only when a run fails, DeepSeek errors, or one source fails 3 times in a row. Long-polling ingest is P3 and only calls `worker/app/ingest/service.py`.
4. **External APIs** — Open-Meteo for TP.HCM weather; OpenAI Vision for screenshots and OpenAI speech-to-text for videos without captions.
5. **Chat** — the owner-only "Hỏi AI" drawer posts to `/api/chat`. `worker/app/chat/agent.py` calls DeepSeek (thinking off) at most 4 times, the last one without tools, and streams AG-UI events over SSE.
   - Tools read SQLite only: `search_items`, `search_vault`, `get_item_content`, `get_vault_content`. One article may use 20,000 characters, two or more 8,000 each, all tool results together 32,000.
   - The model marks sources as `[[item:id]]` or `[[vault:id]]`. The worker strips the marks from the stream and sends cards only for ids its tools returned, never for the open article.
   - The server keeps the last 10 questions. No chat is stored in the DB; the web keeps it in `sessionStorage` and clears it on logout.
   - SSE needs `Cache-Control: no-transform`, or Next.js gzips and buffers the stream, and a ping every 10s, because the Next.js proxy drops connections idle for 30s.
   - Selected items store up to `content_limit` (20,000) characters; summaries still read the first `fulltext_limit` (6,000).
6. **Ingest in chat** — a message with an image, a URL, or 500+ characters goes to `/api/ingest`; the composer chip switches it to plain chat. Pasted long text stays chat while an article is attached.
   - `worker/app/ingest/service.py` reads the images, the main link and the links inside the post, then DeepSeek (`INGEST_MODEL`, `INGEST_THINKING`) writes the preview. One message makes one entry.
   - The result is stored in `ingest_drafts`, so a dropped connection or page reload picks it up through `GET /ingest/drafts/{id}`. Drafts still running when the worker restarts are marked failed.
   - Images become WebP in `media/ingest/tmp`. Tall screenshots are cut into pieces of at most 2000px with 140px overlap, at most 12 pieces per run. Saving copies them to `media/ingest/<folder>/`; the 03:30 job deletes tmp files and drafts older than 24h.
   - YouTube: captions first, then yt-dlp audio (no ffmpeg, no JS runtime, under 25MB) sent to `OPENAI_STT_MODEL`. Longer videos without captions are summarized from description and chapters.
   - Links are fetched through `worker/app/sources/public_http.py`, which refuses private addresses on every connection, redirects included. Facebook links are never fetched.
   - Next.js cuts proxied bodies at 10MB by default, so `proxyClientMaxBodySize` is 13mb for 12MB images.

## API (prefix `/api`)
- `GET /feed?morning=&evening=` → `{morning, evening}` editions `{id, slot, date, hero, rail[], grid[]}`
- `GET /items?cursor=&limit=&category=&lane=news|toys&q=&exclude_ids=` → `{items[], next_cursor}`, published items newest first; `q` searches `items_fts`
- `GET /items/{id}`, `POST /items/{id}/feedback {vote, reason?}`
- `GET /vault?q=&tag=&cursor=`, `POST /vault {item_id, note?}`, `GET /vault/{id}`, `DELETE /vault/{id}` (also deletes its images); saving again without a note keeps the old one
- `POST /vault/notes {item_id, heading, text}` saves the item if needed and appends to its note, skipping text already there
- `POST /chat {threadId, runId, messages[], forwardedProps: {itemId, imageIds[], cited[]}}` → `text/event-stream`
- `POST /ingest/images` raw JPEG/PNG/WebP, 12MB max → `{id, url, width, height}`
- `POST /ingest {threadId, runId, text, imageIds[]}` → `text/event-stream` with `ingest_draft`, `status`, then `ingest_preview` or `ingest_duplicate`
- `GET /ingest/drafts/{id}`, `POST /ingest/drafts/{id}/save {title, tags[], note}`; 410 when expired, 409 when the URL is already in the Vault
- `GET|PUT /settings/taste`, `GET /weather`, `GET /health`, `POST /runs/trigger {slot}`
- `GET /media/covers/{item_id}.webp`
- `POST /auth/login {username, password}`, `GET /auth/me`, `POST /auth/logout`, `POST /auth/logout-all`

## Access control
- `worker/app/api/guard.py` denies by default. Guests may only read `/feed`, `/items`, `/items/{id}`, `/weather`, `/health`, `/auth/me` and `/media/covers/*`; everything else needs a session, including `/media/ingest/*` and any new route.
- Guest responses omit `vote`, `vote_reason`, `saved`, `vault_id`, `has_note` and `vault_note`.
- One account, Argon2id hash in `auth_credentials`. Set it with `docker compose exec worker python -m app.set_password <username>`; this revokes every session.
- Sessions last 180 days in `auth_sessions` (token stored as SHA-256). `GET /auth/me` refreshes the cookie on each page load and extends the row at most once every 24h.
- Login limits per 15 minutes: 5 failures per client IP, 30 overall. Tailnet clients skip the overall limit.
- Client IP is the rightmost `X-Forwarded-For` hop outside the private proxy networks.
- Server Components forward the session cookie to the worker.

