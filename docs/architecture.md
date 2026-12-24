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
        JOBS["Job runner (jobs table) — P2"]
        BOT["Telegram notifier (P1) + long-polling (P2)"]
        WX[Weather cache 30m]
      end
      VOL[("volume devvault-data\n/data/devvault.db (WAL, FTS5)\n/data/media/covers\n/data/backups")]
    end
    OLD["Untouched: kvault-* (PG/Redis/MinIO), nextcloud/immich, PM2 :3001/:3002, tailscale / → :3001 + Funnel"]
  end
  subgraph Ext[External APIs]
    DS[DeepSeek deepseek-flash]
    OV[OpenAI Vision — P2]
    OM[Open-Meteo 10.7769,106.7009]
    SRC["Sources: RSS, HN + Algolia, GitHub API + Trending, DEV.to, Lobste.rs, YouTube"]
    TGA[Telegram Bot API]
  end
  P & L -->|HTTPS *.ts.net:8443| TS --> WEB --> API
  SCH -->|1| PIPE --> SRC
  PIPE -->|1 score + summarize JSON| DS
  PIPE --> VOL
  API -->|2 deep dive / ingest → jobs| JOBS --> DS
  BOT -->|3 ping + alert| TGA --> TG
  TG -->|3 link / text / screenshot| TGA -->|getUpdates| BOT --> JOBS
  JOBS -->|4 Facebook screenshot| OV
  WX -->|4| OM
  API --> VOL
```

## Data flows
1. **Cron editions** — morning (news) and evening (dev toys). Items already seen in any edition are skipped by canonical URL. Videos whose transcript failed temporarily are held and retried at most twice within 48h. DeepSeek scores in batches with the taste profile and the last 20 votes, a hard floor of 7 picks the edition, then full text is fetched and summarized in Vietnamese. Covers: GitHub card / YouTube thumbnail → og:image or RSS media → Pillow typography cover → static per-category image in the web.
2. **Web feed** — `/api/feed` returns the latest morning and evening editions together. Below them the home page streams every earlier item through `/api/items`, which also backs `/category/[slug]`, `/search` and related items. Deep dive through the `jobs` table is P2.
3. **Telegram** — own bot token. P1 sends one ping per edition and alerts only when a run fails, DeepSeek errors, or one source fails 3 times in a row. Long-polling ingest is P2.
4. **External APIs** — Open-Meteo for TP.HCM weather; OpenAI Vision for Facebook screenshots (P2).

## API (prefix `/api`)
- `GET /feed?morning=&evening=` → `{morning, evening}` editions `{id, slot, date, hero, rail[], grid[]}`
- `GET /items?cursor=&limit=&category=&lane=news|toys&q=&exclude_ids=` → `{items[], next_cursor}`, published items newest first; `q` searches `items_fts`
- `GET /items/{id}`, `POST /items/{id}/feedback {vote, reason?}`
- `GET /vault?q=&tag=&cursor=`, `POST /vault {item_id, note?}`, `DELETE /vault/{id}`
- `GET|PUT /settings/taste`, `GET /weather`, `GET /health`, `POST /runs/trigger {slot}`
- `GET /media/covers/{item_id}.webp`
- `POST /auth/login {username, password}`, `GET /auth/me`, `POST /auth/logout`, `POST /auth/logout-all`

## Access control
- `worker/app/api/guard.py` denies by default. Guests may only read `/feed`, `/items`, `/items/{id}`, `/weather`, `/health`, `/auth/me` and `/media/covers/*`; everything else needs a session, including `/media/ingest/*` and any new route.
- Guest responses omit `vote`, `vote_reason`, `saved` and `vault_id`.
- One account, Argon2id hash in `auth_credentials`. Set it with `docker compose exec worker python -m app.set_password <username>`; this revokes every session.
- Sessions last 180 days in `auth_sessions` (token stored as SHA-256). `GET /auth/me` refreshes the cookie on each page load and extends the row at most once every 24h.
- Login limits per 15 minutes: 5 failures per client IP, 30 overall. Tailnet clients skip the overall limit.
- Client IP is the rightmost `X-Forwarded-For` hop outside the private proxy networks.
- Server Components forward the session cookie to the worker.

