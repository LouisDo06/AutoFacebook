import hashlib, json, sqlite3, subprocess, sys
from pathlib import Path
from datetime import datetime, timezone

plan_path = Path(sys.argv[1]).resolve()
plan = json.loads(plan_path.read_text(encoding="utf-8-sig"))["plan"]
root = next(p.parent for p in plan_path.parents if p.name == "04_WORKSPACE")
job = plan["job_id"]
with sqlite3.connect(root / "04_WORKSPACE/jobs.sqlite3") as db:
    project, sources, refs = db.execute("SELECT project_id, source_files, reference_ids FROM jobs WHERE job_id=?", (job,)).fetchone()
    source = (root / plan["source"]).resolve()
    for path, entries in ((source, sources), ((root / plan["reference"]).resolve(), refs)):
        allowed = {Path(e["path"]).resolve(): e["sha256"] for e in json.loads(entries)}
        with path.open("rb") as f:
            if allowed.get(path) != hashlib.file_digest(f, "sha256").hexdigest():
                raise ValueError(f"Media changed or outside request: {path}")
    db.execute("UPDATE jobs SET workflow_status='RENDERING',current_agent='agent_3_video_editor',updated_at=? WHERE job_id=?", (datetime.now(timezone.utc).isoformat(),job))

stage = plan_path.parent
assets = stage / "assets"
frames = assets / plan["frame_dir"]
frames.mkdir(parents=True, exist_ok=True)
fps = plan["fps"]
def ff(*args):
    subprocess.run(["ffmpeg","-nostdin","-hide_banner","-loglevel","error","-y",*map(str,args)],check=True)
cursor = 0
for shot in plan["shots"]:
    if shot["start"] != cursor:
        raise ValueError("Non-contiguous timeline")
    filters = (f"fps={fps},hflip,crop={shot['cropWidth']}:{shot['cropHeight']}:{shot['x']}:{shot['y']},"
               f"scale={plan['width']}:{plan['height']}:flags=lanczos:out_color_matrix=bt709,setsar=1")
    ff("-ss",shot["sourceIn"],"-i",source,"-an","-vf",filters,"-frames:v",shot["frames"],
       "-q:v",2,"-threads",2,"-start_number",cursor,frames/"%05d.jpg")
    cursor += shot["frames"]
if cursor != plan["durationInFrames"] or len(list(frames.glob("*.jpg"))) != cursor:
    raise ValueError("Incorrect frame count")
from audio_mix import mix_audio
mix_audio(plan, source, stage, ff)
if plan.get("packshot"):
    insert = plan["packshot"]
    box = insert["afterHorizontalFlip"]
    crop = f"hflip,crop={box['width']}:{box['height']}:{box['x']}:{box['y']},scale=650:-2:flags=lanczos"
    ff("-ss", insert["sourceTime"], "-i", source, "-vf", crop, "-frames:v", 1,
       "-q:v", 2, assets / insert["file"])
