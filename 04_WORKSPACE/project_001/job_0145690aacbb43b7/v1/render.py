from pathlib import Path
import json
import subprocess
import sys
import tempfile

stage = Path(__file__).resolve().parent
root = stage.parents[3]
plan = json.loads((stage / "editing_plan.json").read_text(encoding="utf-8-sig"))
out = root / plan["output"]
out.parent.mkdir(parents=True, exist_ok=True)
if out.exists():
    raise FileExistsError(out)

with (stage / "render.log").open("w", encoding="utf-8") as log:
    def ff(args):
        cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-v", "warning", "-xerror", *map(str,args)]
        print(subprocess.list2cmdline(cmd), file=log, flush=True)
        subprocess.run(cmd, check=True, stderr=log, stdout=log)

    with tempfile.TemporaryDirectory(dir=stage) as folder:
        scratch = Path(folder)
        parts = []
        for i, (start, end) in enumerate(plan["keep_frames"]):
            length = (end-start)/30
            # Keep the entire original portrait inside the vertical canvas.
            # The enlarged duplicate provides only the upper and lower margins.
            graph = (
                f"[0:v]fps=30,trim=end_frame={end-start},hflip,split=2[fg][bg];"
                "[bg]scale=144:256:force_original_aspect_ratio=increase,crop=144:256,"
                "boxblur=10:2,eq=brightness=-0.06:saturation=0.76,scale=720:1280[wall];"
                "[fg]scale=720:960:flags=lanczos,setsar=1[person];"
                "[wall][person]overlay=(W-w)/2:(H-h)/2:shortest=1,setsar=1,format=yuv420p[v];"
                f"[0:a]aresample=48000,atrim=end_sample={(end-start)*1600},"
                f"afade=t=in:d=0.005,afade=t=out:st={length-.005:.8f}:d=0.005[a]"
            )
            part = scratch / f"part-{i:02}.mkv"
            ff(["-ss", f"{start/30:.9f}", "-t", f"{length+.12:.9f}", "-i",root / plan["source"],
                "-filter_complex_threads","2","-filter_complex", graph, "-map","[v]","-map","[a]",
                "-c:v","libx264","-preset","veryfast","-crf","18","-threads","4",
                "-colorspace","bt709","-color_trc","bt709","-color_primaries","bt709","-c:a","pcm_s16le", part])
            parts.append(part)
        lst=scratch/"parts.txt"
        lst.write_text("".join(f"file '{p.name}'\nduration {(b-a)/30:.9f}\n" for p,(a,b) in zip(parts,plan["keep_frames"])),encoding="ascii")
        final=scratch/"final.mp4"
        ff(["-f","concat","-safe","1","-i",lst,"-c:v","copy","-af","loudnorm=I=-16:TP=-1.8:LRA=8,aresample=48000",
            "-c:a","aac","-b:a","192k","-video_track_timescale","90000","-movflags","+faststart",final])
        final.rename(out)
print(out)

