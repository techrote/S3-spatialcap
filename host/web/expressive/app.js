import './core.js';
import {makeTrace,renderTake,pcmWav} from './render.js';
const {modes,mappings,pads,field,rng,Controls}=globalThis.SpatialCapExpressive,$=id=>document.getElementById(id),num=id=>Number($(id).value);
const names=['Field Choir','Spatial Resonator','Phase Field','Gesture Loom','Electrode Organism','Field Granular'];
const descriptions=['Neighboring electrodes shape interacting formant-like harmonic voices.','Field changes strike a coupled bank of damped resonant bodies.','Electrode-weighted oscillators pull each other toward phase synchrony.','Recorded field trajectories become a transformed cyclic countervoice.','A resource-limited acoustic ecology consumes and recovers energy.','Field motion and concentration trigger a bounded population of windowed grains.'];
const shapes=['Formant brightness','Damping / decay','Phase coupling','Remembered-field mix','Resource recovery','Grain duration'];
modes.forEach((v,i)=>$('mode').add(new Option(names[i],v)));
['Normalized electrode vector','Absolute model response','Relative electrode contrast','Centroid proxy','Hybrid vector + centroid'].forEach((v,i)=>$('mapping').add(new Option(v,mappings[i])));
pads.forEach((_,i)=>$('missing').add(new Option('E'+i,i)));
const stage=$('stage'),draw=stage.getContext('2d'),controls=new Controls(),random=rng(20261202);
let audio=null,node=null,master=null,analyser=null,peak=0,starting=false,recording=false,take=[],replay=null,last=null,trail=[],origin=performance.now();
let sources=[{x:.45,y:0,z:.26},{x:-.55,y:.3,z:.34}];
const clamp=(x,a=-1,b=1)=>Math.max(a,Math.min(b,x));
const configure=()=>{const i=modes.indexOf($('mode').value);$('desc').textContent=descriptions[i];$('shapeLabel').textContent=shapes[i];$('loom').hidden=i!==3;node?.port.postMessage({type:'configure',mode:modes[i],mapping:$('mapping').value,shape:num('shape')});};
configure();for(const id of ['mode','mapping','shape'])$(id).addEventListener('input',configure);
$('gain').addEventListener('input',()=>{if(master)master.gain.setTargetAtTime(num('gain'),audio.currentTime,.02);});
async function enable(){
  if(audio||starting)return;starting=true;$('enable').disabled=true;
  let ctx;
  try{ctx=new AudioContext();await ctx.audioWorklet.addModule('./worklet.js');await ctx.resume();
    const n=new AudioWorkletNode(ctx,'spatialcap-expressive',{numberOfInputs:0,numberOfOutputs:1,outputChannelCount:[2]});
    const a=ctx.createAnalyser(),g=ctx.createGain();a.fftSize=512;g.gain.value=num('gain');n.connect(g).connect(a).connect(ctx.destination);
    audio=ctx;node=n;analyser=a;master=g;n.port.onmessage=e=>{if(e.data.type==='meter')peak=e.data.peak;};configure();$('audioStatus').textContent='AudioWorklet running · synthetic field input.';
  }catch(e){await ctx?.close().catch(()=>{});$('audioStatus').textContent='Audio unavailable: '+e.message;$('enable').disabled=false;}finally{starting=false;}
}
function panic(){
  node?.port.postMessage({type:'panic'});node?.disconnect();if(audio)audio.close().catch(()=>{});audio=node=master=analyser=null;peak=0;replay=null;recording=false;$('record').textContent='Record take';$('enable').disabled=false;$('audioStatus').textContent='Audio stopped. Enable audio to resume.';
}
$('enable').onclick=enable;$('panic').onclick=panic;
document.addEventListener('keydown',e=>{if(e.key==='Escape')panic();});
document.addEventListener('visibilitychange',()=>{if(document.hidden&&audio)panic();});
document.querySelectorAll('[data-memory]').forEach(b=>b.onclick=()=>node?.port.postMessage({type:'memory',action:b.dataset.memory}));
function move(e){
  const r=stage.getBoundingClientRect(),s=sources[num('selected')];$('preset').value='manual';
  s.x=clamp((e.clientX-r.left-r.width/2)/(r.width*.43));s.y=clamp((e.clientY-r.top-r.height/2)/(r.height*.43));
}
stage.addEventListener('pointerdown',e=>{stage.setPointerCapture(e.pointerId);move(e);stage.focus();});
stage.addEventListener('pointermove',e=>{if(stage.hasPointerCapture(e.pointerId))move(e);});
stage.addEventListener('keydown',e=>{if(!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown',' '].includes(e.key))return;e.preventDefault();$('preset').value='manual';const s=sources[num('selected')];if(e.key===' '){const c=$(num('selected')?'second':'present');c.checked=!c.checked;}else{s.x=clamp(s.x+(e.key==='ArrowRight'?.05:e.key==='ArrowLeft'?-.05:0));s.y=clamp(s.y+(e.key==='ArrowDown'?.05:e.key==='ArrowUp'?-.05:0));}});
for(const id of ['height','height2','present','second'])$(id).addEventListener('input',()=>{$('preset').value='manual';});
function getSources(t){
  const p=$('preset').value;
  if(p!=='manual'){
    sources[0].x=.64*Math.cos(t*1.6);sources[0].y=.64*Math.sin(t*1.6);
    sources[1].x=.56*Math.cos(t*1.6+2.8);sources[1].y=.42*Math.sin(t*1.6+2.8);
    $('present').checked=true;$('second').checked=p==='dual';
  }
  sources[0].z=num('height');sources[1].z=num('height2');
  return sources.filter((_,i)=>$(i?'second':'present').checked);
}
function point(x,y){return [stage.width/2+x*stage.width*.43,stage.height/2+y*stage.height*.43];}
function paint(c,activeSources){
  draw.fillStyle='#0d1518';draw.fillRect(0,0,stage.width,stage.height);
  draw.strokeStyle='#213339';draw.lineWidth=1;for(let i=0;i<stage.width;i+=35){draw.beginPath();draw.moveTo(i,0);draw.lineTo(i,stage.height);draw.stroke();}for(let i=0;i<stage.height;i+=35){draw.beginPath();draw.moveTo(0,i);draw.lineTo(stage.width,i);draw.stroke();}
  if(c?.active){trail.push(point(c.x,c.y));if(trail.length>96)trail.shift();}else trail=[];
  draw.strokeStyle='#70d9b1';draw.lineWidth=2;draw.beginPath();trail.forEach(([x,y],i)=>i?draw.lineTo(x,y):draw.moveTo(x,y));draw.stroke();
  pads.forEach(([a,b],i)=>{const [x,y]=point(a,b),v=c?.raw[i]??0;draw.beginPath();draw.arc(x,y,19+30*Math.min(1,v),0,Math.PI*2);draw.fillStyle=c?.valid[i]===false?'#5e3034':'rgba(93,207,178,'+(.12+.65*Math.min(1,v))+')';draw.fill();draw.strokeStyle='#88bdba';draw.stroke();draw.fillStyle='#e4f4ef';draw.font='13px monospace';draw.fillText('E'+i,x-8,y+5);});
  activeSources.forEach((s,i)=>{const [x,y]=point(s.x,s.y);draw.beginPath();draw.arc(x,y,10,0,Math.PI*2);draw.strokeStyle='#e8b774';draw.lineWidth=3;draw.stroke();draw.fillStyle='#e8b774';draw.fillText(s===sources[0]?'A':'B',x+14,y);});
}
function display(c){
  last=c;for(const [id,v] of [['strength',c.raw.reduce((a,b)=>a+b,0)],['conc',c.conc],['motion',c.motion],['quality',c.conf]])$(id).textContent=v.toFixed(3);
  $('channels').replaceChildren(...c.raw.map((v,i)=>{const row=document.createElement('div');row.className='channel';const label=document.createElement('span');label.textContent='E'+i+(c.valid[i]?'':' ×');row.append(label);for(const [amount,cls] of [[v/2,'rawfill'],[c.p[i],'']]){const t=document.createElement('div'),f=document.createElement('div'),n=document.createElement('span');t.className='track';f.className='fill '+cls;f.style.width=(100*clamp(amount,0,1))+'%';n.textContent=(cls?v:amount).toFixed(2);t.append(f);row.append(t,n);}return row;}));
}
const buttons=()=>{$('replay').disabled=take.length<2||recording;$('save').disabled=take.length<2||recording;};
$('record').onclick=()=>{if(replay)return;recording=!recording;if(recording)take=[];$('record').textContent=recording?'Stop recording':'Record take';buttons();};
$('replay').onclick=()=>{if(take.length<2||recording)return;node?.port.postMessage({type:'panic'});controls.last=null;replay={index:0,start:performance.now(),base:take[0].t};trail=[];$('takeStatus').textContent='Replaying original synthetic field timestamps.';};
const download=(name,bytes,type)=>{const url=URL.createObjectURL(new Blob([bytes],{type})),a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),3000);};
$('save').onclick=()=>download('spatialcap-expressive-take.json',JSON.stringify({version:1,evidence_class:'synthetic',geometry:'FIELD-7 proxy',units:'dimensionless model response',frames:take,mode:$('mode').value,mapping:$('mapping').value},null,2),'application/json');
$('wav').onclick=()=>{
  try{const frames=take.length>1?take:makeTrace('dual'),wav=pcmWav(renderTake(frames,{mode:$('mode').value,mapping:$('mapping').value,shape:num('shape')}));download($('mode').value+'.wav',wav,'audio/wav');$('takeStatus').textContent='Generated stereo WAV from '+frames.length+' synthetic frames.';}catch(e){$('takeStatus').textContent='Export failed: '+e.message;}
};
function tick(){
  const t=(performance.now()-origin)/1000;let f,activeSources=[];
  if(replay){
    const elapsed=(performance.now()-replay.start)/1000;
    while(replay.index<take.length&&take[replay.index].t-replay.base<=elapsed){f=take[replay.index++];node?.port.postMessage({type:'frame',frame:f});}
    if(f){const c=controls.update(f,$('mapping').value);if(c){display(c);paint(c,[]);}}
    if(replay.index>=take.length){replay=null;controls.last=null;node?.port.postMessage({type:'panic'});$('takeStatus').textContent='Replay finished; live field restored.';}return;
  }
  activeSources=getSources(t);f=field(activeSources,t,{noise:num('noise'),drift:num('drift'),mismatch:num('mismatch'),missing:num('missing')},random);
  const c=controls.update(f,$('mapping').value);if(c){display(c);paint(c,activeSources);}node?.port.postMessage({type:'frame',frame:f});
  if(recording){if(take.length<720&&(!take.length||t-take[0].t<=12)){take.push(f);$('takeStatus').textContent='Recording '+take.length+' observed synthetic frames.';}else{$('record').click();}}
}
setInterval(tick,1000/60);
const osc=$('wave').getContext('2d'),spec=$('spectrum').getContext('2d'),wave=new Uint8Array(512),bins=new Uint8Array(256);
function scopes(){
  if(analyser){analyser.getByteTimeDomainData(wave);analyser.getByteFrequencyData(bins);}else{wave.fill(128);bins.fill(0);}
  osc.fillStyle='#0d1518';osc.fillRect(0,0,420,115);osc.strokeStyle='#79dcb4';osc.beginPath();wave.forEach((v,i)=>{const x=i*420/511,y=v*115/255;i?osc.lineTo(x,y):osc.moveTo(x,y);});osc.stroke();
  spec.fillStyle='#0d1518';spec.fillRect(0,0,420,115);spec.fillStyle='#78a9ed';for(let i=0;i<bins.length;i++)spec.fillRect(i*420/256,115-bins[i]*115/255,1.5,bins[i]*115/255);
  requestAnimationFrame(scopes);
}
scopes();window.spatialcapExpressive={snapshot:()=>({audioOn:!!audio,peak,mode:$('mode').value,mapping:$('mapping').value,active:last?.active??false,captured:take.length,replaying:!!replay})};
