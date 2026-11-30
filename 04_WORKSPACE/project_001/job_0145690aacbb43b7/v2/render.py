import json, subprocess
from pathlib import Path
root=Path.cwd()
stage=Path(__file__).resolve().parent
plan=json.loads((stage/"editing_plan.json").read_text(encoding="utf-8-sig"))
cards=plan["graphics"]
frames=plan["expected_frames"]
# Map the contiguous Remotion reel into the timestamps of the approved talk.
offset=str(cards[-1]["frame"]-96*(len(cards)-1))
for card in reversed(cards[:-1]):
    i=card["index"]
    offset=f"if(lt(N,{96*(i+1)}),{card['frame']-i*96},{offset})"
def between_frames(ranges):
    return "+".join(f"between(n,{a},{b-1})" for a,b in ranges)
card_ranges=[(s["frame"],s["frame"]+s["duration"]) for s in cards]
close_ranges=[(round(a*30),round(b*30)) for a,b in [(0,2.37),(8,17.9),(29.1,38.2),(46.1,52.8),(62.4,72.1),(87,94),(110.8,118.2),(145,152.7),(179,185.5),(210,217),(241.0,250.5),(263,269.8)]]
def path_for_filter(path):
    return path.relative_to(root).as_posix()
subs=path_for_filter(stage/"tu-khoa.ass")
graph=(
    "[0:v]settb=1/30,setpts=N,split=2[medium][close];"
    "[medium]crop=540:960:98:160,scale=720:1280:flags=lanczos,setsar=1[m];"
    "[close]crop=492:876:112:202,scale=720:1280:flags=lanczos,setsar=1[c];"
    f"[m][c]overlay=enable='{between_frames(close_ranges)}',ass=filename='{subs}'[talk];"
    f"[1:v]settb=1/30,setpts='N+{offset}'[slides];"
    f"[talk][slides]overlay=enable='{between_frames(card_ranges)}':eof_action=pass,format=yuv420p,settb=1/90000,setpts=(N+1)*3000[out]"
)
out=root/plan["output"]
out.parent.mkdir(parents=True,exist_ok=True)
if out.exists(): raise FileExistsError(out)
temp=out.with_suffix(".partial.mp4")
cmd=["ffmpeg","-y","-nostdin","-hide_banner","-nostats","-xerror","-i",str(root/plan["approved_edit"]),"-i",str(stage/"cards.mp4"),
     "-filter_complex_threads","3","-filter_complex",graph,"-map","[out]","-map","0:a:0","-c:a","copy","-c:v","libx264",
     "-preset","veryfast","-crf","18","-threads","5","-colorspace","bt709","-color_primaries","bt709","-color_trc","bt709",
     "-fps_mode","passthrough","-enc_time_base:v","1:30","-movflags","+faststart",str(temp)]
with (stage/"render.log").open("w",encoding="utf8") as log:
    print(subprocess.list2cmdline(cmd),file=log,flush=True)
    subprocess.run(cmd,stdout=log,stderr=log,check=True)
temp.rename(out)
print(out)

