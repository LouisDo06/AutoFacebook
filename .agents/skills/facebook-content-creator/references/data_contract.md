# Facebook Content Hub — Data Contract (11-Column Protocol)

This document defines the exact machine-readable contract between the **Creator (OpenAI Codex)** and the **Publisher (Antigravity + Meta Graph API)**.

## 1. Shared Hub Coordinates (Google Drive & Sheets)

* **Google Drive Root Folder:** `Facebook_Content_Hub`
  * **Folder ID:** `1rU45HtyRn4cV1sj-yLpNNgHnCfHzKxpt`
  * **URL:** `https://drive.google.com/drive/folders/1rU45HtyRn4cV1sj-yLpNNgHnCfHzKxpt`
  * **Monthly Media Subfolder:** `YYYY-MM` (matching each post's `scheduled_time` month, e.g., `2026-11`).
  * **Media Filename Pattern:** `{id}_{ascii-slug}_{stt}.{ext}` (no accents, no spaces, e.g., `20261129_01_tom-nuong-bo-toi_01.jpg`).
* **Google Sheets Calendar:** `00_Content_Calendar`
  * **Spreadsheet ID:** `1Wnx2hUlbREcTLI3xtk-gCf4iFJnGGzbhhrTWmEpsQb8`
  * **URL:** `https://docs.google.com/spreadsheets/d/1Wnx2hUlbREcTLI3xtk-gCf4iFJnGGzbhhrTWmEpsQb8/edit`
  * **Tab Name:** `Content_Calendar`
  * **Timezone:** `Asia/Ho_Chi_Minh` (`+07:00`)

---

## 2. Canonical 11-Column Schema (`Content_Calendar!A:K`)

| Col | Name | Owner | Allowed Format & Rules |
| :-: | :--- | :--- | :--- |
| **A** | `id` | **Creator** | **Required, unique.** Format `YYYYMMDD_NN` (e.g., `20261129_01`). Never reuse an existing ID in `A2:A`. |
| **B** | `post_type` | **Creator** | **Required lowercase enum:** `text`, `photo`, `video`, `reel`. Never capitalize or combine types. |
| **C** | `scheduled_time` | **Creator** | **Required:** `YYYY-MM-DD HH:MM` in `Asia/Ho_Chi_Minh` (`+07:00`). Must be `>= 15 minutes` in the future. Max window: `75 days` (`text`/`photo`) or `29 days` (`video`/`reel`). |
| **D** | `title` | **Creator** | Optional short title for `video` / `reel`; leave empty for `text` / `photo`. |
| **E** | `message` | **Creator** | Post caption / video description + hashtags. Required for `text` posts. |
| **F** | `media_links` | **Creator** | Empty for `text`. For `photo`, 1 or more Google Drive file URLs (or HTTP URLs) joined by `\|` in display order. For `video`/`reel`, exactly **1** Drive video URL. |
| **G** | `thumbnail_link` | **Creator** | Optional local/Drive image URL for `video` cover thumbnail; leave empty for `text`, `photo`, `reel`. |
| **H** | `target_page` | **Creator** | Target Page name or numeric Page ID. Default: `Auto Bot Test`. |
| **I** | `status` | **Creator → Bot** | Creator may ONLY write `ready` (default), `review`, or `draft`. **NEVER write `scheduled` or `failed`.** |
| **J** | `post_id` | **Publisher Only** | **MUST remain empty (`""`)** when Creator appends rows. |
| **K** | `error` | **Publisher Only** | **MUST remain empty (`""`)** when Creator appends rows. |

---

## 3. Media Export Specifications (Meta Graph API Limits)

| `post_type` | Format | Resolution / Aspect | Duration & Size | Rate Limit & Notes |
| :--- | :--- | :--- | :--- | :--- |
| `photo` | `.jpg`, `.jpeg`, `.png`, `.webp`, `.gif` | `1:1` (`1080x1080`) or `4:5` (`1080x1350`) recommended | `< 8 MB` per image, non-empty | Multiple photos supported via `\|` |
| `video` | `.mp4` (H.264 + AAC) or `.mov` | Horizontal `16:9` or square `1:1` recommended | `< 1 GB`, non-empty | Max `29 days` ahead; supports `thumbnail_link` |
| `reel` | **Strict `.mp4` only** (H.264 + AAC) | **Strict vertical `9:16`** (`height > width`; `1080x1920` ideal, `>= 540x960`) | **Strict `3–90 seconds`**, `<= 30fps`, `< 1 GB` | Max **30 Reels / 24h / Page**; max `29 days` ahead |

---

## 4. Non-Negotiable Guardrails for Creator AI

1. **Append-Only:** ONLY append new rows to `Content_Calendar!A:K`. NEVER edit, overwrite, clear, or delete existing rows.
2. **Respect Publisher Columns:** ALWAYS leave columns `J` (`post_id`) and `K` (`error`) empty on new rows.
3. **Validate Before Ready:** ALWAYS run `scripts/push_to_hub.py --validate-only` first. Because `default_status` is `ready`, the Publisher will pick up new `ready` rows automatically — broken Reels (>90s or horizontal), missing images, duplicate IDs, or `<15m` timestamps MUST be caught and fixed before pushing.
4. **No Meta Secrets:** Creator environment never receives or stores Facebook App Secrets or Page Access Tokens.
