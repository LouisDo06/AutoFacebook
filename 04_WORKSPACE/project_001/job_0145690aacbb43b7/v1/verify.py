from pathlib import Path
import hashlib, json, math, sqlite3, subprocess,sys
from datetime import datetime, timezone
import numpy as np

root=Path.cwd()
stage=root/"04_WORKSPACE/project_001/job_0145690aacbb43b7/v1"
plan=json.loads((stage/"editing_plan.json").read_text(encoding="utf-8-sig"))
source=root/plan["source"]
movie=root/plan["output"]
review=root/"05_REVIEW/project_001/job_0145690aacbb43b7/v1"
def run(*args):
    return subprocess.check_output(list(map(str,args)))

def samples(path):
    return np.frombuffer(run("ffmpeg","-v","error","-i",path,"-vn","-ac","1","-ar","8000","-f","f32le","-"),dtype="<f4")
def envelope(signal, t):
    i=round(t*8000)
    frames=signal[i:i+24000].reshape(-1,80)
    return np.sqrt((frames**2).mean(axis=1))
metadata=json.loads(run("ffprobe","-v","error","-count_frames","-show_entries","format=duration,size:stream=codec_type,codec_name,width,height,start_time,duration,sample_rate,r_frame_rate,nb_read_frames","-of","json",movie))
video=next(s for s in metadata["streams"] if s["codec_type"]=="video")
audio=next(s for s in metadata["streams"] if s["codec_type"]=="audio")
assert int(video["nb_read_frames"])==plan["expected_frames"]
assert abs(float(audio["duration"])-float(video["duration"]))<0.04
a,b=samples(source),samples(movie)
cursor=0
comparisons=[]
for start,end in plan["keep_frames"]:
    duration=(end-start)/30
    for pos in (0.18,duration-3.18):
        ref=envelope(a,start/30+pos)
        score,offset=max((float(np.corrcoef(ref,envelope(b,cursor/30+pos+offset/100))[0,1]),offset) for offset in range(-7,8))
        comparisons.append({"out_s":round(cursor/30+pos,3),"source_s":round(start/30+pos,3),"lag_ms":offset*10,"correlation":round(score,4)})
        assert abs(offset)<=3 and score>0.92,(score,offset,cursor)
    cursor+=end-start
with (review/"qc-decode.log").open("w",encoding="utf8") as log:
    subprocess.run(["ffmpeg","-hide_banner","-nostats","-xerror","-i",str(movie),"-vf","blackdetect=d=0.1:pix_th=0.07","-af","loudnorm=I=-16:TP=-1.5:print_format=json","-f","null","-"],stderr=log,check=True)
raw=(review/"qc-decode.log").read_text(encoding="utf8")
meters=json.JSONDecoder().raw_decode(raw[raw.rindex('{"input_i"'):] if '{"input_i"' in raw else raw[raw.rindex('{'):])[0]
marks=[0,20,703,4715,4978,5759,6500,8092]
vf="select='"+ "+".join(f"eq(n,{k})" for k in marks) +"',scale=180:320,tile=4x2"
subprocess.run(["ffmpeg","-v","error","-y","-i",str(movie),"-vf",vf,"-frames:v","1","-q:v","2",str(review/"khung-kiem-tra.jpg")],check=True)
report={"schema_version":1,"job_id":"job_0145690aacbb43b7","version":1,"status":"REVIEW_REQUIRED","workflow_status":"REVIEW_REQUIRED","score":None,"reason":"Lần đầu nói dở và lần nói lại chứa số lượng khác nhau. Giữ trọn lần nói sau; người dùng xác nhận đây là lời muốn gửi khách trước khi bàn giao.","review_range_out_s":[round(5759/30,2),round(5759/30+11.5,2)],"output":plan["output"],"format":metadata,"mix":{"lufs":float(meters["input_i"]),"true_peak_dbtp":float(meters["input_tp"])},"full_decode":"PASS","black_intervals_100ms":raw.count("black_start:"),"audio_alignment":comparisons,"cut_list":plan["cuts"],"reference_audio_used":False,"visual_frames":marks}
with movie.open("rb") as f:report["sha256"]=hashlib.file_digest(f,"sha256").hexdigest()
(review/"qc_report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
print(json.dumps({"duration":metadata["format"]["duration"],"audio_match":comparisons,"mix":report["mix"],"black":report["black_intervals_100ms"]}))

