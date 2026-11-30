---
name: facebook-content-creator
description: Create and deliver Facebook Page content (text, photos, videos, Reels) into the shared Google Drive (Facebook_Content_Hub) and Google Sheets (00_Content_Calendar) handoff hub with strict pre-flight validation before marking posts ready for automated publishing.
---

# Facebook Content Creator (Handoff to Publisher Hub)

Use this skill whenever creating Facebook posts, captions, images, videos, or Reels for the shared Facebook Page workflow (`Auto Bot Test`).

All hub coordinates (`drive_hub_folder_id`, `spreadsheet_id`, `sheet_tab`, `default_status: "ready"`, timing & Reel limits) live in [assets/hub_config.json](assets/hub_config.json). Full column and media rules live in [references/data_contract.md](references/data_contract.md).

---

## Workflow

### Step 1: Prepare Content & Local Media
1. Read [references/data_contract.md](references/data_contract.md) if you have not loaded it yet in this session.
2. Draft the post copy (Vietnamese/target language, clean hashtags, natural line breaks) and prepare any local media files:
   - `photo`: `.jpg`/`.png` images (`1:1` or `4:5` recommended).
   - `video`: `.mp4`/`.mov` (H.264 + AAC, `< 1 GB`).
   - `reel`: **strict vertical `9:16` `.mp4` (`height > width`), duration strictly `3–90 seconds`**. If a vertical clip exceeds 90s, trim it to `<= 90s` or switch `post_type` to `video`.
3. Choose `scheduled_time` in `YYYY-MM-DD HH:MM` (`Asia/Ho_Chi_Minh`), at least **15 minutes** in the future and within **29 days** (`video`/`reel`) or **75 days** (`text`/`photo`).

### Step 2: Pre-Flight Validation (Mandatory Before Live Push)
Build a JSON payload file (or pass single-post flags) and run `push_to_hub.py --validate-only` **first**:

```bash
python scripts/push_to_hub.py --validate-only --input-json posts_batch.json
```

Or for a single post:
```bash
python scripts/push_to_hub.py --validate-only \
  --post-type photo \
  --scheduled-time "2026-12-01 09:00" \
  --message "Caption bai viet..." \
  --media ./image_01.jpg ./image_02.jpg
```

- Fix EVERY reported `[ERROR]` (for example: Reel duration >90s, horizontal dimensions, duplicate ID, `<15m` schedule time, invalid `post_type`) before pushing live.

### Step 3: Push Media to Google Drive & Append Ready Rows to Google Sheets
Once `--validate-only` exits `0`, push to the shared Hub:

```bash
python scripts/push_to_hub.py --input-json posts_batch.json
```

`push_to_hub.py` automatically:
1. Reads `Content_Calendar!A2:A` to guarantee unique `YYYYMMDD_NN` IDs.
2. Finds/creates the `YYYY-MM` subfolder inside `Facebook_Content_Hub` (`1rU45HtyRn4cV1sj-yLpNNgHnCfHzKxpt`).
3. Uploads each media file with standardized naming `{id}_{slug}_{stt}.{ext}` and collects Drive links.
4. Appends exact 11-column rows to `Content_Calendar!A:K` with `status = ready` (from `hub_config.json`) and empty `post_id` / `error`.

### Fallback (If Google API Credentials Are Not Yet Configured)
If `credentials.json` / service account is not yet set up, run `--export-tsv` to validate and produce a clean 11-column TSV file (`--export-tsv ready_rows.tsv`), or use connected Drive/Sheets MCP tools while obeying all rules in [references/data_contract.md](references/data_contract.md) (always append-only; upload to `YYYY-MM`; leave columns `J` and `K` blank).

### Step 4: Report Handoff Result
After pushing, report clearly:
- Created `id`(s), `post_type`, `scheduled_time`, `status` (`ready`), and Google Drive URLs.
- Any `[WARN]` notices (e.g., aspect ratio or resolution advisories).

---

## Guardrails (Never Violate)
- **Never** modify, overwrite, or delete existing rows in `00_Content_Calendar`.
- **Never** set `status` to `scheduled` or `failed`, and **never** write anything into `post_id` (`J`) or `error` (`K`).
- **Never** push `status = ready` without running `--validate-only` (or full `push_to_hub.py` validation) first.
- **Never** ask for or store Facebook/Meta App Secrets or Page Access Tokens in the Creator environment.
