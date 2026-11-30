import React from "react";
import {AbsoluteFill, Composition, Img, interpolate, registerRoot, staticFile, useCurrentFrame} from "remotion";

const cream="#f8f3e9", ink="#201e32", plum="#534077", orange="#ffb765";
const face="Segoe UI, Arial, sans-serif";
const clamp={extrapolateLeft:"clamp",extrapolateRight:"clamp"};
function Artwork({icon,frame,dark}){
  const line=dark?"#f6eddb":plum, hot=dark?orange:"#d87642", wash=dark?"#42394e":"#e9e0d9";
  const rise=interpolate(frame,[0,17],[20,0],clamp);
  return <svg width="600" height="395" viewBox="0 0 600 395" style={{position:"absolute",top:605,left:60,transform:"translateY("+rise+"px)"}}>
    <g fill="none" stroke={wash} strokeWidth="2">{[72,125,178].map(r=><circle key={r} cx="300" cy="199" r={r}/>)}
    <path d="M28 199H572M300 12V382" strokeDasharray="3 12"/></g>
    <g fill="none" stroke={line} strokeWidth="8" strokeLinecap="round" strokeLinejoin="round">
    {icon==="pill"&&<g transform="rotate(-33 300 198)"><rect x="183" y="146" width="234" height="103" rx="51"/><path d="M300 148v98" stroke={hot}/><path d="M214 181q9 -13 29 -13" strokeWidth="5"/></g>}
    {icon==="jar"&&<><rect x="248" y="93" width="104" height="33" rx="7"/><path d="M259 128v20q-30 8 -30 38v91q0 18 17 18h108q17 0 17 -18v-91q0 -30 -30 -38v-20"/><path d="M231 194h138v58H231" fill={hot} stroke="none"/><path d="M281 223h38" stroke={ink}/></>}
    {icon==="heart"&&<><path d="M300 289C263 258 198 214 201 162c3-57 74-71 99-19 29-53 98-39 100 14 3 47-53 95-100 132Z"/><path d="M169 204h83l21-33 23 66 29-50 17 17h87" stroke={hot} strokeWidth="6"/></>}
    {icon==="night"&&<><path d="M350 111c-88 5-123 123-37 174-72-5-116-83-84-150 21-43 68-66 121-58-1 12 0 21 0 34Z" fill={line} stroke="none"/><path d="M373 125v44m-22-22h44M403 209v26m-13-13h26" stroke={hot}/><path d="M191 321h218" strokeWidth="3"/></>}
    {icon==="sun"&&<><circle cx="300" cy="186" r="56" stroke={hot}/>{[0,45,90,135,180,225,270,315].map(a=><path key={a} d="M300 93v-24" transform={"rotate("+a+" 300 186)"} strokeWidth="6"/>)}<path d="M176 266q70-36 131-5t119-5M190 290q64-31 117-6t97-3" strokeWidth="5"/></>}
    </g></svg>
}
function Photo({s,frame}){
 const pos={both:[260,500,2.02],red:[203,542,3.0],gold:[266,511,2.8],label:[288,515,3.2]}[s.icon];
 const scale=pos[2]*(1+frame*.00048);
 return <div style={{position:"absolute",left:55,top:556,width:610,height:508,overflow:"hidden",borderRadius:3,background:"#333"}}>
 <Img src={staticFile(s.note)} style={{position:"absolute",width:480*scale,height:640*scale,left:305-pos[0]*scale,top:254-pos[1]*scale}}/></div>
}
function Slides({cards}){
 const n=useCurrentFrame(),s=cards[Math.floor(n/96)],f=n%96,dark=s.type==="photo"||s.icon==="night"||s.icon==="heart";
 const progress=interpolate(f,[0,11],[0,1],clamp);
 const base=dark?ink:cream, fg=dark?cream:ink, accent=dark?orange:plum;
 return <AbsoluteFill style={{fontFamily:face,background:dark?"linear-gradient(140deg,#322d47,#211e31 64%,#191825)":base,color:fg,overflow:"hidden"}}>
 <div style={{position:"absolute",left:57,right:57,top:121,height:2,background:dark?"#63586c":"#cfc3bc"}}/>
 <div style={{position:"absolute",left:58,top:149,fontSize:24,fontWeight:700,letterSpacing:2,color:accent}}>{s.tag}</div>
 <div style={{position:"absolute",left:54,right:42,top:237,fontSize:s.type==="compare"?75:87,fontWeight:800,lineHeight:1.09,letterSpacing:-3.9,transform:"translateY("+((1-progress)*26)+"px)",opacity:0.35+progress*.65}}>
 {s.title.split("|").map((line,i)=><div key={line} style={{color:i&&dark?orange:fg}}>{line}</div>)}</div>
 {s.type==="photo"? <Photo s={s} frame={f}/>:s.type==="compare"?<div style={{position:"absolute",top:560,left:59,right:60}}>
 {["Dạng khử","Dạng oxy hóa"].map((t,i)=><div key={t} style={{display:"flex",alignItems:"center",gap:24,padding:"32px 0",borderBottom:"2px solid #d1c8bd",fontSize:51,fontWeight:650,opacity:interpolate(f,[i*9,i*9+9],[0.35,1],clamp)}}><span style={{width:24,height:24,borderRadius:"50%",background:i?"#a49bb7":"#c36c38"}}/>{t}</div>)}</div>:<Artwork icon={s.icon} frame={f} dark={dark}/>}
 {s.type==="opening"&&<div style={{position:"absolute",left:58,top:1064,fontSize:30,fontWeight:600,color:accent}}>{s.note}</div>}
 {s.type==="point"&&<div style={{position:"absolute",left:60,top:1055,display:"flex",gap:10}}>{[1,2,3].map(i=><span key={i} style={{width:i===s.index?92:35,height:6,background:i===s.index?accent:(dark?"#51495c":"#d3c8c0")}}/>)}</div>}
 </AbsoluteFill>
}
function Root(){return <Composition id="HoaEditCards" component={Slides} fps={30} width={720} height={1280} durationInFrames={960} defaultProps={{cards:[]}}/>}
registerRoot(Root);

