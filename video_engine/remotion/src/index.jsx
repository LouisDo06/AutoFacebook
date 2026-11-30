import React from "react";
import {AbsoluteFill, Composition, Img, interpolate, registerRoot, staticFile, useCurrentFrame} from "remotion";

function Title({layer, frame}) {
  const hook = layer.kind === "hook";
  const age = frame - layer.start;
  const p = interpolate(age, [0, 8], [0, 1], {extrapolateRight: "clamp", extrapolateLeft:"clamp"});
  const fade = interpolate(frame, [layer.end - 6, layer.end - 1], [1, 0], {extrapolateLeft:"clamp",extrapolateRight:"clamp"});
  return <div style={{position:"absolute",top:hook?83:88,left:54,right:45,color:"#fffdf4",opacity:(0.75+0.25*p)*(hook?fade:1),transform:`translateY(${(1-p)*9}px)`}}>
    <div style={{display:"flex",alignItems:"center",gap:14,fontFamily:"Segoe UI, Arial",fontSize:22,fontWeight:700,letterSpacing:3}}>
      <span style={{width:40,height:3,background:"#e8bc6c"}}/>{layer.kicker}
    </div>
    <div style={{marginTop:10,fontFamily:"Georgia, serif",fontWeight:700,fontSize:hook?70:63,lineHeight:1.07,letterSpacing:-1.5}}>
      {layer.text}{layer.accent && <><br/><span style={{fontStyle:"italic",color:"#ffdc9a"}}>{layer.accent}</span></>}
    </div>
  </div>;
}
function Packshot({plan,frame}) {
  const intro = frame < 72;
  const age = intro ? frame : frame - 423;
  const scale = 1 + Math.min(age,72) * 0.00038;
  return <AbsoluteFill style={{background:"linear-gradient(155deg,#102922 0%,#163c32 47%,#102b24 100%)",color:"#fbf5e7",padding:"0 54px"}}>
    <div style={{position:"absolute",top:115,left:55,right:49}}>
      <div style={{fontFamily:"Segoe UI, Arial",fontSize:24,letterSpacing:3,fontWeight:600,color:"#f5ce83"}}>{intro?"CHỊ HOA GIỚI THIỆU":"TRÊN HỘP VÀNG"}</div>
      <div style={{fontFamily:"Georgia,serif",fontSize:intro?85:72,fontWeight:"bold",lineHeight:1.02,marginTop:19}}>{intro?<>Bộ đôi trên tay<br/><i style={{color:"#ffe3a9"}}>chị Hoa</i></>:"DHA·EPA + SQ"}</div>
    </div>
    <div style={{position:"absolute",top:438,left:54,right:54,height:550,overflow:"hidden",borderRadius:9,border:"2px solid #ae9b73",boxShadow:"0 20px 60px rgba(0,0,0,0.16)"}}>
      <Img src={staticFile(plan.packshot.file)} style={{width:"100%",height:"100%",objectFit:"cover",transform:`scale(${scale})`}}/>
    </div>
  </AbsoluteFill>;
}

function Portrait({plan}) {
  const frame = useCurrentFrame();
  if (plan.packshot && plan.packshot.ranges.some(([start,end]) => frame >= start && frame < end)) return <Packshot plan={plan} frame={frame}/>;
  const layer = plan.overlays.find(x => frame >= x.start && frame < x.end);
  return <AbsoluteFill style={{backgroundColor:"#18251f"}}>
    <Img style={{width:"100%",height:"100%"}} src={staticFile(plan.frame_dir+"/"+String(frame).padStart(5,"0")+".jpg")}/>
    {layer && <><AbsoluteFill style={{background:"linear-gradient(180deg,rgba(13,31,25,0.9) 0%, rgba(13,31,25,0.79) 16%, rgba(13,31,25,0.14) 30%, transparent 36%)"}}/><Title layer={layer} frame={frame}/></>}
  </AbsoluteFill>;
}
function Root() {
  return <Composition id="ProductPortrait" component={Portrait} width={720} height={1280} fps={30} durationInFrames={468}
    defaultProps={{plan:{frame_dir:"frames",overlays:[],fps:30,width:720,height:1280,durationInFrames:468}}}
    calculateMetadata={({props:{plan}})=>({fps:plan.fps,width:plan.width,height:plan.height,durationInFrames:plan.durationInFrames})}/>;
}
registerRoot(Root);