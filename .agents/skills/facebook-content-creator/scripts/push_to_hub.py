#!/usr/bin/env python3
"""Self-contained Creator CLI to validate and push Facebook content into Google Drive + Sheets."""

from __future__ import annotations

import argparse
import csv
import datetime
import json
import mimetypes
import os
import re
import struct
import unicodedata
from pathlib import Path
from typing import Any, BinaryIO
from urllib.parse import urlparse
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent.parent / "assets" / "hub_config.json"
DEFAULT_CREDENTIALS_PATH = Path(__file__).resolve().parent / "credentials.json"
DEFAULT_TOKEN_PATH = Path(__file__).resolve().parent / "token.json"

VALID_POST_TYPES = ("text", "photo", "video", "reel")
ALLOWED_CREATOR_STATUSES = ("draft", "review", "ready")
SUPPORTED_IMAGE_EXTENSIONS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".gif",
    ".bmp",
    ".webp",
    ".tiff",
    ".tif",
}
SUPPORTED_VIDEO_EXTENSIONS = {".mp4", ".mov"}
SUPPORTED_REEL_EXTENSIONS = {".mp4"}
MAX_RECOMMENDED_VIDEO_BYTES = 1024 * 1024 * 1024  # 1 GB
CANONICAL_HEADERS = [
    "id",
    "post_type",
    "scheduled_time",
    "title",
    "message",
    "media_links",
    "thumbnail_link",
    "target_page",
    "status",
    "post_id",
    "error",
]
RELATIVE_TIME_RE = re.compile(r"^\+(\d+)([mhd])$", re.IGNORECASE)
GOOGLE_SCOPES = [
    "https://www.googleapis.com/auth/drive",
    "https://www.googleapis.com/auth/spreadsheets",
]


def load_hub_config(config_path: Path | None = None) -> dict[str, Any]:
    """Load hub_config.json packaged inside the skill assets directory."""
    path = Path(config_path) if config_path else DEFAULT_CONFIG_PATH
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"Invalid hub_config.json shape in {path}")
    return data


def _get_hub_tz(tz_name: str = "Asia/Ho_Chi_Minh") -> datetime.tzinfo:
    try:
        return ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        return datetime.timezone(datetime.timedelta(hours=7))


def slugify(text: str, max_len: int = 32) -> str:
    """Convert Vietnamese text to lowercase ASCII hyphen-case slug for filenames."""
    cleaned = (text or "").replace("đ", "d").replace("Đ", "D")
    normalized = unicodedata.normalize("NFKD", cleaned)
    ascii_only = normalized.encode("ascii", "ignore").decode("ascii").lower()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_only).strip("-")
    if max_len > 0 and len(slug) > max_len:
        slug = slug[:max_len].rstrip("-")
    return slug or "post"


def is_http_url(value: str) -> bool:
    """Return True if value is a valid HTTP or HTTPS URL."""
    parsed = urlparse((value or "").strip())
    return parsed.scheme.lower() in {"http", "https"} and bool(parsed.netloc)


def _iter_mp4_boxes(handle: BinaryIO, start: int, end: int):
    pos = start
    while pos + 8 <= end:
        handle.seek(pos)
        header = handle.read(8)
        if len(header) < 8:
            break
        size32, box_type_bytes = struct.unpack(">I4s", header)
        header_size = 8
        box_size = size32
        if size32 == 1:
            ext = handle.read(8)
            if len(ext) < 8:
                break
            box_size = struct.unpack(">Q", ext)[0]
            header_size = 16
        elif size32 == 0:
            box_size = end - pos
        if box_size < header_size:
            break
        box_end = min(pos + box_size, end)
        try:
            box_type = box_type_bytes.decode("ascii")
        except UnicodeDecodeError:
            box_type = ""
        yield box_type, pos + header_size, box_end
        if box_end <= pos:
            break
        pos = box_end


def _parse_mvhd(payload: bytes) -> float | None:
    if len(payload) < 4:
        return None
    version = payload[0]
    if version == 0 and len(payload) >= 20:
        timescale, raw_duration = struct.unpack(">II", payload[12:20])
    elif version == 1 and len(payload) >= 32:
        timescale, raw_duration = struct.unpack(">IQ", payload[20:32])
    else:
        return None
    if timescale <= 0:
        return None
    return round(raw_duration / timescale, 3)


def _parse_tkhd_dimensions(payload: bytes) -> tuple[int, int] | None:
    if len(payload) < 4:
        return None
    version = payload[0]
    if version == 0 and len(payload) >= 84:
        matrix_offset, dim_offset = 40, 76
    elif version == 1 and len(payload) >= 96:
        matrix_offset, dim_offset = 52, 88
    else:
        return None

    matrix = struct.unpack(">9i", payload[matrix_offset : matrix_offset + 36])
    raw_w, raw_h = struct.unpack(">II", payload[dim_offset : dim_offset + 8])
    width = raw_w >> 16
    height = raw_h >> 16
    if width <= 0 or height <= 0:
        return None

    a, b, c, d = matrix[0], matrix[1], matrix[3], matrix[4]
    if a == 0 and d == 0 and b != 0 and c != 0:
        width, height = height, width
    return width, height


def inspect_mp4_metadata(video_path: Path) -> dict[str, Any]:
    """Read duration (seconds) and oriented display width/height from an MP4 file."""
    result: dict[str, Any] = {"duration": None, "width": None, "height": None}
    path = Path(video_path)
    if not path.is_file():
        return result
    try:
        file_size = path.stat().st_size
        if file_size < 16:
            return result
        with path.open("rb") as handle:
            for box_type, moov_start, moov_end in _iter_mp4_boxes(handle, 0, file_size):
                if box_type != "moov":
                    continue
                for sub_type, sub_start, sub_end in _iter_mp4_boxes(handle, moov_start, moov_end):
                    if sub_type == "mvhd" and result["duration"] is None:
                        handle.seek(sub_start)
                        result["duration"] = _parse_mvhd(handle.read(min(sub_end - sub_start, 64)))
                    elif sub_type == "trak" and result["width"] is None:
                        for t_type, t_start, t_end in _iter_mp4_boxes(handle, sub_start, sub_end):
                            if t_type == "tkhd":
                                handle.seek(t_start)
                                dims = _parse_tkhd_dimensions(handle.read(min(t_end - t_start, 128)))
                                if dims:
                                    result["width"], result["height"] = dims
                                    break
                break
    except OSError:
        return result
    return result


def parse_scheduled_time(
    raw: str,
    now: datetime.datetime,
    min_minutes: int = 15,
    max_days: int = 75,
) -> datetime.datetime:
    """Parse YYYY-MM-DD HH:MM, ISO 8601, or +Nm/+Nh/+Nd and enforce lead-time + max-day limits."""
    text = (raw or "").strip()
    if not text:
        raise ValueError("Missing scheduled_time.")

    base_now = now if now.tzinfo is not None else now.replace(tzinfo=_get_hub_tz())
    hub_tz = base_now.tzinfo

    match = RELATIVE_TIME_RE.match(text)
    if match:
        amount = int(match.group(1))
        unit = match.group(2).lower()
        if amount <= 0:
            raise ValueError(f"Relative scheduled_time must be > 0: '{text}'.")
        if unit == "m":
            dt = base_now + datetime.timedelta(minutes=amount)
        elif unit == "h":
            dt = base_now + datetime.timedelta(hours=amount)
        else:
            dt = base_now + datetime.timedelta(days=amount)
    else:
        dt = None
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
            try:
                dt = datetime.datetime.strptime(text, fmt).replace(tzinfo=hub_tz)
                break
            except ValueError:
                continue
        if dt is None:
            if ":" not in text:
                raise ValueError(
                    f"Invalid scheduled_time format '{text}'. Use YYYY-MM-DD HH:MM or +30m/+2h/+1d."
                )
            try:
                dt = datetime.datetime.fromisoformat(text)
            except ValueError as exc:
                raise ValueError(
                    f"Invalid scheduled_time format '{text}'. Use YYYY-MM-DD HH:MM or ISO 8601."
                ) from exc
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=hub_tz)

    delta_seconds = dt.timestamp() - base_now.timestamp()
    min_seconds = min_minutes * 60
    max_seconds = max_days * 86400

    if delta_seconds < min_seconds:
        raise ValueError(
            f"scheduled_time '{text}' ({dt.strftime('%Y-%m-%d %H:%M')}) is too soon "
            f"({int(delta_seconds)}s ahead); must be at least {min_minutes} minutes ahead."
        )
    if delta_seconds > max_seconds:
        raise ValueError(
            f"scheduled_time '{text}' ({dt.strftime('%Y-%m-%d %H:%M')}) exceeds the {max_days}-day limit."
        )
    return dt


def generate_next_id(scheduled_dt: datetime.datetime, existing_ids: set[str]) -> str:
    """Generate unique YYYYMMDD_NN ID and register it in existing_ids."""
    prefix = scheduled_dt.strftime("%Y%m%d")
    seq = 1
    while True:
        candidate = f"{prefix}_{seq:02d}"
        if candidate not in existing_ids:
            existing_ids.add(candidate)
            return candidate
        seq += 1


def _normalize_media_list(raw_media: Any) -> list[str]:
    if raw_media is None:
        return []
    if isinstance(raw_media, str):
        return [item.strip() for item in raw_media.split("|") if item.strip()]
    if isinstance(raw_media, list):
        return [str(item).strip() for item in raw_media if str(item).strip()]
    raise ValueError(f"media field must be list or pipe-delimited string, got {type(raw_media).__name__}")


def _resolve_local_path(ref: str, base_dir: Path) -> Path:
    path = Path(ref)
    if path.is_absolute():
        return path
    rel = base_dir / path
    if rel.exists():
        return rel
    if path.exists():
        return path
    return rel


def validate_post_spec(
    spec: dict[str, Any],
    now: datetime.datetime,
    existing_ids: set[str],
    config: dict[str, Any],
    base_dir: Path,
) -> tuple[dict[str, Any], list[str], list[str]]:
    """Validate one Creator post specification against the 11-column Data Contract."""
    errors: list[str] = []
    warnings: list[str] = []

    raw_type = str(spec.get("post_type") or "").strip().lower()
    if raw_type not in VALID_POST_TYPES:
        errors.append(
            f"Invalid post_type='{raw_type}'. Allowed values: {', '.join(VALID_POST_TYPES)}."
        )
    post_type = raw_type if raw_type in VALID_POST_TYPES else "text"

    default_status = str(config.get("default_status") or "ready").strip().lower()
    raw_status = str(spec.get("status") or default_status).strip().lower()
    if raw_status not in ALLOWED_CREATOR_STATUSES:
        errors.append(
            f"Invalid Creator status='{raw_status}'. Creator may only set: {', '.join(ALLOWED_CREATOR_STATUSES)} "
            "(never 'scheduled' or 'failed')."
        )

    title = str(spec.get("title") or "").strip()
    message = str(spec.get("message") or "").strip()
    target_page = str(spec.get("target_page") or config.get("default_target_page") or "Auto Bot Test").strip()
    thumbnail_raw = str(spec.get("thumbnail") or spec.get("thumbnail_link") or "").strip()

    try:
        media_items = _normalize_media_list(
            spec.get("media") if spec.get("media") is not None else spec.get("media_links")
        )
    except ValueError as exc:
        errors.append(str(exc))
        media_items = []

    min_minutes = int(config.get("min_lead_minutes", 15))
    max_days = int(
        config.get("max_days_video_reel", 29)
        if post_type in {"video", "reel"}
        else config.get("max_days_text_photo", 75)
    )

    scheduled_dt: datetime.datetime | None = None
    try:
        scheduled_dt = parse_scheduled_time(
            str(spec.get("scheduled_time") or ""),
            now=now,
            min_minutes=min_minutes,
            max_days=max_days,
        )
    except ValueError as exc:
        errors.append(str(exc))

    raw_id = str(spec.get("id") or "").strip()
    if raw_id:
        if raw_id in existing_ids:
            errors.append(f"Duplicate id '{raw_id}': already exists in Content_Calendar or current batch.")
        else:
            existing_ids.add(raw_id)
        post_id = raw_id
    elif scheduled_dt is not None:
        post_id = generate_next_id(scheduled_dt, existing_ids)
    else:
        post_id = ""

    if not message and not media_items:
        errors.append("Post must contain message text or media.")

    if post_type == "text":
        if not message:
            errors.append("post_type='text' requires a non-empty message.")
        if media_items:
            errors.append("post_type='text' must not include media.")
    elif post_type == "photo":
        if not media_items:
            errors.append("post_type='photo' requires at least 1 image.")
        for item in media_items:
            if is_http_url(item):
                continue
            resolved = _resolve_local_path(item, base_dir)
            if not resolved.is_file():
                errors.append(f"Image file not found: {resolved}")
            elif resolved.stat().st_size <= 0:
                errors.append(f"Image file is empty (0 bytes): {resolved}")
            elif resolved.suffix.lower() not in SUPPORTED_IMAGE_EXTENSIONS:
                errors.append(f"Unsupported image extension '{resolved.suffix}' for {resolved.name}.")
    elif post_type in {"video", "reel"}:
        if len(media_items) != 1:
            errors.append(f"post_type='{post_type}' requires exactly 1 video file/URL (got {len(media_items)}).")
        else:
            item = media_items[0]
            if is_http_url(item):
                if post_type == "reel" and not item.lower().split("?", 1)[0].endswith(".mp4"):
                    warnings.append("Reel URL should point directly to an .mp4 file.")
            else:
                resolved = _resolve_local_path(item, base_dir)
                allowed_exts = SUPPORTED_REEL_EXTENSIONS if post_type == "reel" else SUPPORTED_VIDEO_EXTENSIONS
                if not resolved.is_file():
                    errors.append(f"Video file not found: {resolved}")
                else:
                    size_bytes = resolved.stat().st_size
                    if size_bytes <= 0:
                        errors.append(f"Video file is empty (0 bytes): {resolved}")
                    if resolved.suffix.lower() not in allowed_exts:
                        errors.append(
                            f"Unsupported extension '{resolved.suffix}' for {post_type}; allowed: {', '.join(sorted(allowed_exts))}."
                        )
                    if size_bytes > MAX_RECOMMENDED_VIDEO_BYTES:
                        warnings.append(
                            f"Video size ({size_bytes / (1024 ** 3):.2f} GB) exceeds recommended 1 GB limit."
                        )
                    if post_type == "reel" and resolved.suffix.lower() == ".mp4" and size_bytes > 0:
                        meta = inspect_mp4_metadata(resolved)
                        duration = meta.get("duration")
                        width = meta.get("width")
                        height = meta.get("height")
                        min_s = float(config.get("reel_min_seconds", 3))
                        max_s = float(config.get("reel_max_seconds", 90))
                        if duration is not None and (duration < min_s or duration > max_s):
                            errors.append(
                                f"Reel duration {duration:.1f}s is outside Meta Reels API limit ({int(min_s)}-{int(max_s)}s)."
                            )
                        if width is not None and height is not None:
                            if height <= width:
                                errors.append(
                                    f"Reel must be vertical 9:16 (got {width}x{height})."
                                )
                            else:
                                ratio = width / height
                                target = 9.0 / 16.0
                                if abs(ratio - target) / target > 0.10:
                                    warnings.append(
                                        f"Reel aspect ratio ({width}x{height}) deviates >10% from 9:16."
                                    )
                                if width < 540 or height < 960:
                                    warnings.append(
                                        f"Reel resolution ({width}x{height}) is below recommended 540x960 minimum."
                                    )

    if thumbnail_raw:
        if post_type != "video":
            warnings.append("thumbnail is only used for post_type='video' and will be ignored for other types.")
        elif not is_http_url(thumbnail_raw):
            t_path = _resolve_local_path(thumbnail_raw, base_dir)
            if not t_path.is_file():
                errors.append(f"Thumbnail file not found: {t_path}")
            elif t_path.stat().st_size <= 0:
                errors.append(f"Thumbnail file is empty (0 bytes): {t_path}")
            elif t_path.suffix.lower() not in SUPPORTED_IMAGE_EXTENSIONS:
                errors.append(f"Unsupported thumbnail extension '{t_path.suffix}'.")

    scheduled_str = ""
    if scheduled_dt is not None:
        scheduled_str = (
            scheduled_dt.strftime("%Y-%m-%d %H:%M")
            if scheduled_dt.second == 0
            else scheduled_dt.strftime("%Y-%m-%d %H:%M:%S")
        )

    normalized = {
        "id": post_id,
        "post_type": post_type,
        "scheduled_dt": scheduled_dt,
        "scheduled_time": scheduled_str,
        "title": title,
        "message": message,
        "media_items": media_items,
        "thumbnail": thumbnail_raw,
        "target_page": target_page,
        "status": raw_status,
    }
    return normalized, warnings, errors


def build_sheet_row(
    normalized: dict[str, Any],
    media_links_str: str,
    thumb_link_str: str,
) -> list[str]:
    """Build exact 11-column row with post_id (J) and error (K) kept empty."""
    return [
        str(normalized["id"]),
        str(normalized["post_type"]),
        str(normalized["scheduled_time"]),
        str(normalized["title"]),
        str(normalized["message"]),
        media_links_str,
        thumb_link_str,
        str(normalized["target_page"]),
        str(normalized["status"]),
        "",
        "",
    ]


def _get_google_credentials(
    service_account_file: str | None = None,
    oauth_client_file: str | None = None,
    token_file: str | None = None,
    force_oauth_login: bool = False,
):
    sa_path = (service_account_file or os.environ.get("GOOGLE_SERVICE_ACCOUNT_FILE") or "").strip()
    if sa_path and not force_oauth_login:
        from google.oauth2 import service_account

        return service_account.Credentials.from_service_account_file(sa_path, scopes=GOOGLE_SCOPES)

    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow

    tok_path = Path(token_file or DEFAULT_TOKEN_PATH)
    cred_path = Path(oauth_client_file or DEFAULT_CREDENTIALS_PATH)

    creds = None
    if tok_path.is_file() and not force_oauth_login:
        creds = Credentials.from_authorized_user_file(str(tok_path), GOOGLE_SCOPES)

    if not creds or not creds.valid or force_oauth_login:
        if creds and creds.expired and creds.refresh_token and not force_oauth_login:
            creds.refresh(Request())
        else:
            if not cred_path.is_file():
                raise FileNotFoundError(
                    f"Missing Google credentials. Provide --service-account <sa.json> or OAuth client file at {cred_path}."
                )
            flow = InstalledAppFlow.from_client_secrets_file(str(cred_path), GOOGLE_SCOPES)
            creds = flow.run_local_server(port=0)
        tok_path.parent.mkdir(parents=True, exist_ok=True)
        tok_path.write_text(creds.to_json(), encoding="utf-8")
        os.chmod(tok_path, 0o600)

    return creds


def _build_google_services(creds):
    from googleapiclient.discovery import build

    drive = build("drive", "v3", credentials=creds, cache_discovery=False)
    sheets = build("sheets", "v4", credentials=creds, cache_discovery=False)
    return drive, sheets


def ensure_month_subfolder(drive_service: Any, hub_folder_id: str, month_name: str) -> str:
    """Find or create YYYY-MM subfolder inside Facebook_Content_Hub."""
    escaped = month_name.replace("'", "\\'")
    query = (
        f"name = '{escaped}' and '{hub_folder_id}' in parents "
        "and mimeType = 'application/vnd.google-apps.folder' and trashed = false"
    )
    resp = (
        drive_service.files()
        .list(q=query, fields="files(id, name)", pageSize=5, supportsAllDrives=True, includeItemsFromAllDrives=True)
        .execute()
    )
    files = resp.get("files") or []
    if files:
        return str(files[0]["id"])

    created = (
        drive_service.files()
        .create(
            body={
                "name": month_name,
                "mimeType": "application/vnd.google-apps.folder",
                "parents": [hub_folder_id],
            },
            fields="id",
            supportsAllDrives=True,
        )
        .execute()
    )
    return str(created["id"])


def upload_media_file(
    drive_service: Any,
    local_path: Path,
    folder_id: str,
    remote_name: str,
) -> str:
    """Upload a local media file into Drive folder_id and return its view URL."""
    from googleapiclient.http import MediaFileUpload

    mime_type, _ = mimetypes.guess_type(local_path.name)
    mime_type = mime_type or "application/octet-stream"
    media = MediaFileUpload(str(local_path), mimetype=mime_type, resumable=True)
    created = (
        drive_service.files()
        .create(
            body={"name": remote_name, "parents": [folder_id]},
            media_body=media,
            fields="id",
            supportsAllDrives=True,
        )
        .execute()
    )
    file_id = str(created["id"])
    return f"https://drive.google.com/file/d/{file_id}/view"


def fetch_existing_ids(sheets_service: Any, spreadsheet_id: str, tab_name: str) -> set[str]:
    """Read existing IDs from column A (A2:A) to prevent duplicates."""
    resp = (
        sheets_service.spreadsheets()
        .values()
        .get(spreadsheetId=spreadsheet_id, range=f"{tab_name}!A2:A")
        .execute()
    )
    values = resp.get("values") or []
    return {str(row[0]).strip() for row in values if row and str(row[0]).strip()}


def append_sheet_rows(
    sheets_service: Any,
    spreadsheet_id: str,
    tab_name: str,
    rows_11col: list[list[str]],
) -> dict[str, Any]:
    """Append validated 11-column rows to Content_Calendar!A:K without touching existing rows."""
    return (
        sheets_service.spreadsheets()
        .values()
        .append(
            spreadsheetId=spreadsheet_id,
            range=f"{tab_name}!A:K",
            valueInputOption="USER_ENTERED",
            insertDataOption="INSERT_ROWS",
            body={"values": rows_11col},
        )
        .execute()
    )


def _load_specs_from_args(args: argparse.Namespace) -> tuple[list[dict[str, Any]], Path]:
    if args.input_json:
        json_path = Path(args.input_json)
        data = json.loads(json_path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            specs = [data]
        elif isinstance(data, list):
            specs = data
        else:
            raise ValueError("--input-json must contain a JSON object or array of post objects.")
        return specs, json_path.resolve().parent

    message = args.message or ""
    if args.message_file:
        message = Path(args.message_file).read_text(encoding="utf-8")

    spec: dict[str, Any] = {
        "id": args.id or "",
        "post_type": args.post_type or "",
        "scheduled_time": args.scheduled_time or "",
        "title": args.title or "",
        "message": message,
        "media": args.media or [],
        "thumbnail": args.thumbnail or "",
        "target_page": args.target_page or "",
        "status": args.status or "",
    }
    return [spec], Path.cwd()


def _export_tsv(out_path: Path, rows: list[list[str]]) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t")
        writer.writerow(CANONICAL_HEADERS)
        writer.writerows(rows)


def run_cli(
    args: argparse.Namespace,
    services_factory=None,
) -> int:
    """Validate specs and either report (--validate-only/--export-tsv) or push to Drive + Sheets."""
    config = load_hub_config(Path(args.config) if args.config else None)

    if args.auth:
        _get_google_credentials(
            service_account_file=args.service_account,
            oauth_client_file=args.credentials,
            token_file=args.token_file,
            force_oauth_login=True,
        )
        print(f"Google OAuth token saved to {args.token_file or DEFAULT_TOKEN_PATH}")
        return 0

    specs, base_dir = _load_specs_from_args(args)
    tz = _get_hub_tz(str(config.get("timezone") or "Asia/Ho_Chi_Minh"))
    now = datetime.datetime.now(tz)

    drive_service = None
    sheets_service = None
    existing_ids: set[str] = set()

    is_live_push = not args.validate_only and not args.export_tsv
    if is_live_push:
        if services_factory is not None:
            drive_service, sheets_service = services_factory(args)
        else:
            creds = _get_google_credentials(
                service_account_file=args.service_account,
                oauth_client_file=args.credentials,
                token_file=args.token_file,
            )
            drive_service, sheets_service = _build_google_services(creds)

        existing_ids = fetch_existing_ids(
            sheets_service,
            spreadsheet_id=str(config["spreadsheet_id"]),
            tab_name=str(config["sheet_tab"]),
        )

    validated: list[dict[str, Any]] = []
    all_errors: list[str] = []

    for idx, spec in enumerate(specs, start=1):
        norm, warns, errs = validate_post_spec(
            spec,
            now=now,
            existing_ids=existing_ids,
            config=config,
            base_dir=base_dir,
        )
        label = norm["id"] or f"item_{idx}"
        for w in warns:
            print(f"[WARN] {label}: {w}")
        for e in errs:
            all_errors.append(f"[{label}] {e}")
        validated.append(norm)

    if all_errors:
        print("Validation failed (aborting before upload/append):")
        for err in all_errors:
            print(f"  - {err}")
        return 1

    if args.export_tsv:
        tsv_rows = [
            build_sheet_row(
                item,
                media_links_str="|".join(item["media_items"]),
                thumb_link_str=item["thumbnail"],
            )
            for item in validated
        ]
        _export_tsv(Path(args.export_tsv), tsv_rows)
        print(f"Validated {len(tsv_rows)} post(s) and exported TSV to {args.export_tsv}")
        return 0

    if args.validate_only:
        for item in validated:
            print(
                f"OK [{item['id']}] type={item['post_type']} time={item['scheduled_time']} "
                f"status={item['status']} media={len(item['media_items'])}"
            )
        return 0

    # Live upload to Drive + append to Google Sheets
    assert drive_service is not None and sheets_service is not None
    hub_folder_id = str(config["drive_hub_folder_id"])
    month_cache: dict[str, str] = {}
    rows_to_append: list[list[str]] = []

    for item in validated:
        assert item["scheduled_dt"] is not None
        month_name = item["scheduled_dt"].strftime("%Y-%m")
        if month_name not in month_cache:
            month_cache[month_name] = ensure_month_subfolder(drive_service, hub_folder_id, month_name)
        month_folder_id = month_cache[month_name]

        slug = slugify(item["title"] or item["message"])
        uploaded_links: list[str] = []
        for idx, media_ref in enumerate(item["media_items"], start=1):
            if is_http_url(media_ref):
                uploaded_links.append(media_ref)
                continue
            local_path = _resolve_local_path(media_ref, base_dir)
            remote_name = f"{item['id']}_{slug}_{idx:02d}{local_path.suffix.lower()}"
            print(f"Uploading {local_path.name} -> Drive {month_name}/{remote_name}...")
            uploaded_links.append(upload_media_file(drive_service, local_path, month_folder_id, remote_name))

        thumb_link = ""
        if item["thumbnail"]:
            if is_http_url(item["thumbnail"]):
                thumb_link = item["thumbnail"]
            else:
                t_path = _resolve_local_path(item["thumbnail"], base_dir)
                t_remote = f"{item['id']}_{slug}_thumb{t_path.suffix.lower()}"
                print(f"Uploading thumbnail {t_path.name} -> Drive {month_name}/{t_remote}...")
                thumb_link = upload_media_file(drive_service, t_path, month_folder_id, t_remote)

        rows_to_append.append(
            build_sheet_row(
                item,
                media_links_str="|".join(uploaded_links),
                thumb_link_str=thumb_link,
            )
        )

    append_sheet_rows(
        sheets_service,
        spreadsheet_id=str(config["spreadsheet_id"]),
        tab_name=str(config["sheet_tab"]),
        rows_11col=rows_to_append,
    )
    print(f"Successfully pushed {len(rows_to_append)} post(s) to {config['spreadsheet_name']} ({config['sheet_tab']}):")
    for row in rows_to_append:
        print(f"  - id={row[0]} | type={row[1]} | time={row[2]} | status={row[8]} | media={row[5]}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Validate Facebook content and push media + rows to Google Drive and Google Sheets.",
    )
    parser.add_argument("--input-json", help="Path to a JSON file containing one post object or a list of posts.")
    parser.add_argument("--post-type", choices=VALID_POST_TYPES, help="Post type: text, photo, video, reel.")
    parser.add_argument("--scheduled-time", help="Scheduled time (YYYY-MM-DD HH:MM, ISO 8601, or +30m/+2h/+1d).")
    parser.add_argument("--title", help="Short title (for video or reel).")
    parser.add_argument("--message", help="Post caption/description text.")
    parser.add_argument("--message-file", help="Read caption/description text from a UTF-8 file.")
    parser.add_argument("--media", nargs="*", help="Local file path(s) or Drive/HTTP URL(s).")
    parser.add_argument("--thumbnail", help="Optional local image or URL thumbnail for video posts.")
    parser.add_argument("--id", help="Optional explicit YYYYMMDD_NN id (auto-generated if omitted).")
    parser.add_argument("--target-page", help="Target Facebook Page name or ID.")
    parser.add_argument("--status", help="Initial status: draft, review, or ready (defaults to config default_status).")
    parser.add_argument("--validate-only", action="store_true", help="Run all validations without calling Google APIs.")
    parser.add_argument("--export-tsv", help="Validate and export 11-column TSV rows instead of calling Google APIs.")
    parser.add_argument("--auth", action="store_true", help="Run interactive OAuth browser login to save token.json.")
    parser.add_argument("--config", help=f"Path to hub_config.json (default: {DEFAULT_CONFIG_PATH}).")
    parser.add_argument("--service-account", help="Path to Google Service Account JSON key.")
    parser.add_argument("--credentials", help=f"Path to OAuth client credentials.json (default: {DEFAULT_CREDENTIALS_PATH}).")
    parser.add_argument("--token-file", help=f"Path to cached OAuth token.json (default: {DEFAULT_TOKEN_PATH}).")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return run_cli(args)


if __name__ == "__main__":
    raise SystemExit(main())
