from pathlib import Path
import subprocess, json, hashlib
import numpy as np
from PIL import Image,ImageDraw
stage=Path(__file__).resolve().parent
root=Path.cwd()
plan=json.loads((stage/"editing_plan.json").read_text(encoding="utf-8-sig"))
a=root/plan["approved_edit"]
b=root/plan["output"]
review=root/"05_REVIEW/project_001/job_0145690aacbb43b7/v2"
def run(*args):
    return subprocess.check_output(list(map(str,args)))
def audio_hash(media):
    return run("ffmpeg","-v","error","-i",media,"-map","0:a:0","-c","copy","-f","streamhash","-hash","sha256","-").decode().strip()
def metadata(path):
    return json.loads(run("ffprobe","-v","error","-show_entries","stream=index,codec_type,codec_name,width,height,sample_rate,start_time,duration,nb_frames,r_frame_rate:format=duration,size","-of","json",path))
def thumbnail(path,frame):
    data=run("ffmpeg","-v","error","-ss",f"{frame/30:.8f}","-i",path,"-map","0:v:0","-frames:v","1","-vf","scale=144:256","-f","rawvideo","-pix_fmt","rgb24","-")
    return np.frombuffer(data,dtype=np.uint8).reshape(256,144,3)
meta=metadata(b)
video=next(i for i in meta["streams"] if i["codec_type"]=="video")
assert (int(video["nb_frames"]),video["width"],video["height"],video["r_frame_rate"])==(8094,720,1280,"30/1")
ah=audio_hash(a)
assert ah==audio_hash(b)
def packets(path):
    return run("ffprobe","-v","error","-select_streams","a:0","-show_entries","packet=pts,duration","-of","csv=p=0",path)
assert packets(a)==packets(b)
with (review/"decodage.log").open("w",encoding="utf8") as log:
    subprocess.run(["ffmpeg","-nostdin","-hide_banner","-nostats","-xerror","-i",str(b),"-vf","blackdetect=d=0.1:pix_th=0.07","-af","loudnorm=I=-16:TP=-1.5:print_format=json","-f","null","-"],stderr=log,check=True)
raw=(review/"decodage.log").read_text(encoding="utf8")
meters=json.JSONDecoder().raw_decode(raw[raw.rindex("{"):])[0]
marks=[28,300,990,1470,2170,3300,3900,5370,6495,7550,7960]
errors=[]
for card in plan["graphics"]:
    n=card["frame"]+50
    sample=thumbnail(b,n)
    expected=thumbnail(stage/"cards.mp4",card["index"]*96+50)
    err=float(np.abs(sample.astype(float)-expected).mean())
    assert err<5,(card["title"],err)
    errors.append(round(err,2))
    marks.append(n)
marks.sort()
sheet=Image.new("RGB",(144*7,278*((len(marks)+6)//7)),"#25232b")
draw=ImageDraw.Draw(sheet)
for i,n in enumerate(marks):
    x=(i%7)*144; y=(i//7)*278
    sheet.paste(Image.fromarray(thumbnail(b,n)),(x,y))
    draw.text((x+5,y+257),f"{n//1800:02}:{(n//30)%60:02}",fill="#eeeeee")
sheet.save(review/"planche-v2.jpg",quality=92)
assert not raw.count("black_start:")
report={"version":2,"job_id":plan["job_id"],"format":meta,"source_audio_hash":ah,"audio_payload_and_timestamps_unchanged":True,"full_decode_ok":True,"black_intervals_100ms":0,"graphic_timing_checks_mean_pixel_errors":errors,"sampled_frames":marks,
        "loudness_lufs":float(meters["input_i"]),"true_peak_dbtp":float(meters["input_tp"]),"status":"TECHNICAL_CHECK_COMPLETE"}
with b.open("rb") as file: report["sha256"]=hashlib.file_digest(file,"sha256").hexdigest()
(review/"qc_report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),"utf8")
print(json.dumps(report))

