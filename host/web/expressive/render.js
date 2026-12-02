import './core.js';
const {Synth,gesture,field,rng,modes,mappings}=globalThis.SpatialCapExpressive;
export function makeTrace(kind='dual',opts={}){
  const random=rng(20261202);
  return Array.from({length:480},(_,i)=>field(gesture(i/60,kind),i/60,opts,random));
}
export function renderTake(frames,{mode='field-choir',mapping='vector',shape=.5,fs=24000}={}){
  if(!Array.isArray(frames)||frames.length<2||frames.length>720||!modes.includes(mode)||!mappings.includes(mapping)||![8000,24000,48000].includes(fs)||!Number.isFinite(shape)||shape<0||shape>1)throw Error('invalid take');
  const start=frames[0].t;
  if(!Number.isFinite(start)||frames.some((f,i)=>!Number.isFinite(f.t)||f.t<start||f.t-start>12||(i>0&&f.t<=frames[i-1].t)||!Array.isArray(f.values)||f.values.length!==7||!f.values.every(v=>Number.isFinite(v)&&v>=0&&v<=2)||!Array.isArray(f.valid)||f.valid.length!==7||!f.valid.every(v=>typeof v==='boolean')))throw Error('malformed field take');
  const synth=new Synth(fs,mode,20261202);synth.shape=shape;
  const n=Math.ceil((frames.at(-1).t-start+.55)*fs),left=new Float32Array(n),right=new Float32Array(n);
  let pos=0,i=0;
  while(pos<n){
    while(i<frames.length&&Math.round((frames[i].t-start)*fs)<=pos){
      if(mode==='gesture-loom'&&i===1)synth.memory('record');
      if(mode==='gesture-loom'&&i===Math.floor(frames.length*.4))synth.memory('play');
      synth.control({...frames[i],t:frames[i].t-start},mapping);i++;
    }
    const next=i<frames.length?Math.round((frames[i].t-start)*fs):n;
    const end=Math.min(n,pos+1024,Math.max(pos+1,next));
    synth.process(left.subarray(pos,end),right.subarray(pos,end));pos=end;
  }
  return {left,right,fs};
}
export function pcmWav({left,right,fs}){
  if(left.length!==right.length)throw Error('stereo length');
  const out=new Uint8Array(44+left.length*4),v=new DataView(out.buffer);
  const str=(offset,s)=>{for(let i=0;i<s.length;i++)out[offset+i]=s.charCodeAt(i);};
  str(0,'RIFF');v.setUint32(4,out.length-8,true);str(8,'WAVE');str(12,'fmt ');v.setUint32(16,16,true);v.setUint16(20,1,true);v.setUint16(22,2,true);v.setUint32(24,fs,true);v.setUint32(28,fs*4,true);v.setUint16(32,4,true);v.setUint16(34,16,true);str(36,'data');v.setUint32(40,left.length*4,true);
  for(let i=0;i<left.length;i++){v.setInt16(44+i*4,Math.round(Math.max(-1,Math.min(1,left[i]))*32767),true);v.setInt16(46+i*4,Math.round(Math.max(-1,Math.min(1,right[i]))*32767),true);}
  return out;
}
