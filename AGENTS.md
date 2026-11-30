# Creator Workspace Instructions (OpenAI Codex)

This workspace creates Facebook Page content (copy, images, videos, Reels) and delivers it to the shared **Facebook Content Hub** (`Facebook_Content_Hub` on Google Drive + `00_Content_Calendar` on Google Sheets).

## Required Skill
Whenever asked to create, format, validate, or submit Facebook posts/content to the shared calendar, load and follow the `facebook-content-creator` skill at `.agents/skills/facebook-content-creator/SKILL.md`.

## Non-Negotiable Rules
1. **Shared Coordinates:** Configured in `.agents/skills/facebook-content-creator/assets/hub_config.json` (`Facebook_Content_Hub` ID `1rU45HtyRn4cV1sj-yLpNNgHnCfHzKxpt`, `00_Content_Calendar` ID `1Wnx2hUlbREcTLI3xtk-gCf4iFJnGGzbhhrTWmEpsQb8`, tab `Content_Calendar`).
2. **Append-Only:** Never edit, overwrite, or delete existing rows in `00_Content_Calendar`. Always append new rows only.
3. **Validate Before `ready`:** Always validate via `.agents/skills/facebook-content-creator/scripts/push_to_hub.py` before pushing. Default status for validated deliveries is `ready`.
4. **Reels Strict Rules:** `post_type=reel` MUST be `.mp4`, vertical `9:16` (`height > width`), duration `3-90` seconds, scheduled `<= 29` days ahead.
5. **Protected Columns:** Never write into `post_id` (col J) or `error` (col K), and never set `status` to `scheduled` or `failed`.
