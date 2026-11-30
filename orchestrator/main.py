"""Register one explicit analysis request in the local project workspace."""
import argparse
import hashlib
import json
import re
import sqlite3
import subprocess
import uuid
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path


def asset(path, allowed_folder):
    file = Path(path).resolve(strict=True)
    if not file.is_relative_to(allowed_folder.resolve()) or not file.is_file():
        raise ValueError(f"File outside the permitted input folder: {file}")
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=codec_type", "-of", "csv=p=0", str(file)],
        capture_output=True, text=True, check=True, timeout=60,
    )
    if probe.stdout.strip() != "video":
        raise ValueError(f"Missing video stream: {file}")
    with file.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return {"path": str(file), "sha256": digest}


def register(root, project, sources, references, brief, request_key):
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", project) or not request_key.strip() or not brief.strip():
        raise ValueError("Invalid project, empty brief or request key")
    if not sources or not references:
        raise ValueError("Select at least one source and one reference")
    selected = [asset(p, root / "01_SOURCE" / project / "raw_videos") for p in sources]
    refs = [asset(p, root / "02_REFERENCES") for p in references]
    request = json.dumps([project, selected, refs, brief], ensure_ascii=False, sort_keys=True)
    workspace = root / "04_WORKSPACE"
    workspace.mkdir(exist_ok=True)
    with closing(sqlite3.connect(workspace / "jobs.sqlite3", timeout=30)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS jobs (
            job_id TEXT PRIMARY KEY, request_key TEXT UNIQUE NOT NULL, request_json TEXT NOT NULL,
            project_id TEXT NOT NULL, source_files TEXT NOT NULL, reference_ids TEXT NOT NULL,
            current_agent TEXT NOT NULL, workflow_status TEXT NOT NULL, retry_count INTEGER NOT NULL,
            created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        )""")
        db.execute("BEGIN IMMEDIATE")
        prior = db.execute("SELECT job_id, request_json FROM jobs WHERE request_key=?", (request_key,)).fetchone()
        if prior:
            if prior[1] != request:
                raise ValueError("The request key already belongs to a different input or brief")
            return prior[0]
        job = "job_" + uuid.uuid4().hex[:16]
        now = datetime.now(timezone.utc).isoformat()
        db.execute("INSERT INTO jobs VALUES (?,?,?,?,?,?,?,?,?,?,?)", (
            job, request_key, request, project, json.dumps(selected, ensure_ascii=False),
            json.dumps(refs, ensure_ascii=False), "agent_1_source_analyst", "ANALYZING_SOURCE",
            0, now, now,
        ))
    return job


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    parser.add_argument("--source", required=True, action="append")
    parser.add_argument("--reference", required=True, action="append")
    parser.add_argument("--brief", required=True)
    parser.add_argument("--request-key", required=True, help="Reuse for retries; choose a new key for a new edit.")
    args = parser.parse_args()
    try:
        print(register(Path(__file__).resolve().parents[1], args.project, args.source,
                       args.reference, args.brief, args.request_key))
    except (OSError, ValueError, sqlite3.Error, subprocess.SubprocessError) as exc:
        parser.exit(1, f"{exc}\n")
