import {SyntheticField, GEOMETRIES, features, Motion, clamp, strictJSON, validateReplay, sha256} from './field.js';

const $ = id => document.getElementById(id);
const specs = [
  {id:'vector-theremin', name:'Vector Theremin', icon:'∿', short:'A continuous spatial voice', subtitle:'Direction, motion, colour.', text:'A continuously voiced instrument. The centroid is a relative control axis; the field distribution changes its harmonic character.', map:[['Centroid X','Continuous pitch'],['Direction','Stereo position'],['Spread / entropy','Harmonic colour'],['Low quality','A diffuse breath']], note:'Centroid coordinates are not a hand position.'},
  {id:'field-resonator', name:'Field Resonator', icon:'≋', short:'A resonant object in the air', subtitle:'Excite a coupled object.', text:'Rising electrode signals strike a bank of damped, weakly coupled resonators. A slow gesture becomes a change in the shape of a ringing object.', map:[['Positive field change','Excitation'],['Electrode vector','Modal balance'],['Adjacent channels','Weak coupling'],['Hand exit','Decaying resonance']], note:'Direct vector excitation; no XYZ is required.'},
  {id:'orbital-hand', name:'Orbital Hand', icon:'◎', short:'Motion becomes persistent rhythm', subtitle:'Leave rhythm in orbit.', text:'Movement creates up to eight virtual orbiters. Each crossing of a meridian triggers a note, while orbit energy slowly decays.', map:[['Movement','Create an orbiter'],['Velocity / spread','Orbital rate'],['Dominant electrode','Pentatonic pitch'],['Orbital angle','Stereo motion']], note:'Bounded to eight orbiters; Panic clears all of them.'},
  {id:'spatial-swarm', name:'Spatial Swarm', icon:'⁙', short:'A collective moving chord', subtitle:'Attract a cloud of voices.', text:'Eight particles balance field attraction and mutual separation. Their changing positions become a detuned, slowly evolving chord.', map:[['Field centroid','Attractor'],['Field strength','Attraction / level'],['Particle Y','Pitch deviation'],['Particle X','Stereo position']], note:'The particles are virtual musical state.'},
  {id:'gesture-memory', name:'Gesture Memory', icon:'↻', short:'Record, mutate, layer, return', subtitle:'Let a gesture remember itself.', text:'Record a bounded control trajectory, then loop it with gentle pitch mutation. Live movement pulls the loop toward the present field.', map:[['Record','Up to 512 controls'],['Loop','Replay the trajectory'],['Layer','Live + remembered control'],['Hand exit','Start memory playback']], note:'Browser memory resamples the control path; raw replay stays intact.'},
  {id:'direct-electrode', name:'Direct Electrode', icon:'⋮⋮', short:'The vector is the instrument', subtitle:'The vector is the instrument.', text:'Each electrode controls one voice in a coupled oscillator bank. The whole distribution is the sound; no position estimate stands between them.', map:[['Electrode proportion','Voice amplitude'],['Channel identity','Pentatonic pitch'],['Neighbouring channels','Phase interaction'],['Total field strength','Overall intensity']], note:'No XYZ reconstruction. This is the control experiment.'},
];
let mode = 'direct-electrode', geometry = 'FIELD-7', positions = GEOMETRIES[geometry].map(p=>p.slice());
let baseline = positions.map(()=>10000), channelConfig = [], simulation = new SyntheticField(17), motion = new Motion();
let hand = [20, 20, 65], handPresent = true, secondHand = false, autopilot = true, dragging = false;
let sequence = 0, raw = null, control = null, trails = [], recording = false, capture = [], captureTruth = [], captureGeometry = null, captureStarted = 0;
let replay = null, audioContext = null, audioNode = null, masterGain = null, audioOn = false, audioBusy = false;
let start = performance.now(), lastFrame = -1, lastUI = 0, canvasWidth = 0, canvasHeight = 0;
const canvas = $('field'), context = canvas.getContext('2d');
const condition = {noise:1.5, coupling:.08, drift:.15};
const status = text => { $('sessionStatus').textContent = text; };

function makeInstruments() {
  const list = $('instruments');
  for (const [index,spec] of specs.entries()) {
    const button = document.createElement('button'); button.className = 'instrument'; button.dataset.mode = spec.id;
    const icon = document.createElement('span'); icon.className = 'instrument-icon'; icon.textContent = spec.icon;
    const copy = document.createElement('span'); copy.className = 'instrument-copy';
    const name = document.createElement('span'); name.className = 'instrument-name'; name.textContent = spec.name;
    const description = document.createElement('span'); description.className = 'instrument-description'; description.textContent = spec.short;
    const number = document.createElement('span'); number.className = 'instrument-no'; number.textContent = String(index + 1).padStart(2,'0');
    copy.append(name,description); button.append(icon,copy,number); button.onclick = ()=>setMode(spec.id); list.append(button);
  }
}
function setMode(value) {
  const spec = specs.find(s=>s.id===value); if (!spec) return;
  mode = value;
  document.querySelectorAll('[data-mode]').forEach(b=>{b.classList.toggle('selected', b.dataset.mode===mode); b.setAttribute('aria-pressed',String(b.dataset.mode===mode));});
  $('stageInstrument').textContent = spec.name; $('stageDescription').textContent = spec.subtitle;
  $('instrumentIndex').textContent = 'INSTRUMENT '+String(specs.indexOf(spec)+1).padStart(2,'0');
  $('mappingTitle').textContent = spec.name; $('mappingText').textContent = spec.text; $('mappingNote').textContent = spec.note;
  $('mappingList').replaceChildren();
  for (const [from,to] of spec.map) { const dt=document.createElement('dt'),dd=document.createElement('dd'); dt.textContent=from;dd.textContent=to;$('mappingList').append(dt,dd); }
  $('memoryControls').hidden=mode!=='gesture-memory';
  audioNode?.port.postMessage({type:'mode',mode});
}
function makeChannels() {
  $('channels').replaceChildren(); $('channels').style.gridTemplateColumns=`repeat(${positions.length},minmax(0,1fr))`;
  $('channels').classList.toggle('dense',positions.length>8);
  for(let i=0;i<positions.length;i++) {
    const div=document.createElement('div');div.className='channel';
    div.innerHTML='<div class="channel-header"><b></b><span></span></div><div class="bar-track"><div class="bar-fill"></div></div><span class="bar-raw"></span><span class="bar-baseline"></span>';
    div.querySelector('b').textContent=channelConfig[i]?.id??`E${i}`;$('channels').append(div);
  }
  $('channelSummary').textContent=`${positions.length} CHANNELS / ${baseline?(replay?'RECORDED BASELINE':'MODEL BASELINE 10000'):'BASELINE MISSING'}`;
}
function setGeometry(value) {
  if(!GEOMETRIES[value]||replay)return;
  if(recording)finishRecording('Geometry change ended the take.');
  geometry=value;positions=GEOMETRIES[value].map(p=>p.slice());baseline=positions.map(()=>10000);channelConfig=[];
  motion=new Motion();trails=[];audioNode?.port.postMessage({type:'panic'});makeChannels();
}
function project(p) {
  const extent=Math.max(110,...positions.map(v=>Math.abs(v[0])+25));
  const scale=Math.min(canvasWidth/(extent*2.75),canvasHeight/310);
  return [canvasWidth*.53+p[0]*scale+p[2]*scale*.2,canvasHeight*.53-p[1]*scale-p[2]*scale*.25,scale];
}
function draw(now) {
  if(!control)return;
  const ctx=context,w=canvasWidth,h=canvasHeight;ctx.clearRect(0,0,w,h);
  ctx.fillStyle='#111c1e';ctx.fillRect(0,0,w,h);
  const [ox,oy,scale]=project([0,0,0]);
  ctx.strokeStyle='#29403c';ctx.lineWidth=.5;
  for(let x=ox%25;x<w;x+=25){ctx.beginPath();ctx.moveTo(x,0);ctx.lineTo(x,h);ctx.stroke();}
  for(let y=oy%25;y<h;y+=25){ctx.beginPath();ctx.moveTo(0,y);ctx.lineTo(w,y);ctx.stroke();}
  for(let i=0;i<positions.length;i++) {
    const [x,y]=project(positions[i]),amount=clamp(control.signal[i]/600),radius=45+amount*80;
    const gradient=ctx.createRadialGradient(x,y,0,x,y,radius);
    gradient.addColorStop(0,`rgba(103,171,133,${.055+amount*.17})`);gradient.addColorStop(.45,`rgba(77,143,118,${amount*.08})`);gradient.addColorStop(1,'rgba(20,40,35,0)');
    ctx.fillStyle=gradient;ctx.fillRect(x-radius,y-radius,radius*2,radius*2);
  }
  if(trails.length>1){ctx.beginPath();trails.forEach((p,i)=>{const [x,y]=project(p);if(!i)ctx.moveTo(x,y);else ctx.lineTo(x,y);});ctx.strokeStyle='#88bb8f55';ctx.lineWidth=1.4;ctx.stroke();}
  if(positions.length===7&&geometry==='FIELD-7') {
    ctx.beginPath();for(let i=1;i<=7;i++){const [x,y]=project(positions[i===7?1:i]);if(i===1)ctx.moveTo(x,y);else ctx.lineTo(x,y);}ctx.strokeStyle='#4d766044';ctx.lineWidth=.7;ctx.stroke();
    for(let i=1;i<7;i++){const [x,y]=project(positions[i]);ctx.beginPath();ctx.moveTo(ox,oy);ctx.lineTo(x,y);ctx.stroke();}
  }
  for(let i=0;i<positions.length;i++) {
    const [x,y]=project(positions[i]),amount=clamp(control.signal[i]/600),r=10+4*amount;
    if(positions[i][2]){const base=project([positions[i][0],positions[i][1],0]);ctx.beginPath();ctx.moveTo(base[0],base[1]);ctx.lineTo(x,y);ctx.strokeStyle='#69918277';ctx.setLineDash([3,4]);ctx.stroke();ctx.setLineDash([]);}
    ctx.beginPath();ctx.arc(x,y,r+10+amount*10,0,Math.PI*2);ctx.strokeStyle=`rgba(126,202,166,${.15+amount*.4})`;ctx.lineWidth=.6;ctx.stroke();
    ctx.beginPath();ctx.arc(x,y,r,0,Math.PI*2);ctx.fillStyle=`rgba(149,212,166,${.08+amount*.45})`;ctx.fill();ctx.strokeStyle=raw?.valid[i]?'#86beae':'#eea094';ctx.lineWidth=1;ctx.stroke();
    ctx.beginPath();ctx.arc(x,y,2,0,Math.PI*2);ctx.fillStyle='#b9e9bb';ctx.fill();
    ctx.font='8px ui-monospace,monospace';ctx.fillStyle='#86a99b';ctx.textAlign='center';ctx.fillText(channelConfig[i]?.id??`E${i}`,x,y+r+23);
  }
  if(control.centroid){const [x,y]=project(control.centroid);ctx.save();ctx.translate(x,y);ctx.rotate(Math.PI/4);ctx.fillStyle='#dabd86';ctx.fillRect(-3,-3,6,6);ctx.restore();}
  if(!replay&&handPresent) {
    const hands=[hand];if(secondHand)hands.push([-hand[0]-25,hand[1]+20,hand[2]+15]);
    hands.forEach((p,index)=>{const [x,y]=project(p),r=20+p[2]*.11;
      const halo=ctx.createRadialGradient(x,y,0,x,y,r*2.3);halo.addColorStop(0,'#b8f2cb0b');halo.addColorStop(1,'#b8f2cb00');ctx.fillStyle=halo;ctx.fillRect(x-r*2.3,y-r*2.3,r*4.6,r*4.6);
      ctx.beginPath();ctx.arc(x,y,r,0,Math.PI*2);ctx.strokeStyle=index?'#d9b58199':'#c7e9b5cc';ctx.lineWidth=.9;ctx.setLineDash([4,7]);ctx.lineDashOffset=-now/150;ctx.stroke();ctx.setLineDash([]);
      ctx.beginPath();ctx.arc(x,y,3,0,Math.PI*2);ctx.fillStyle=index?'#d9b581':'#d5f4b9';ctx.fill();ctx.font='7px ui-monospace,monospace';ctx.fillStyle='#c4d8b2';ctx.textAlign='left';ctx.fillText(index?'PROXY B':'PROXY A',x+r+7,y-4);ctx.fillStyle='#7f9c89';ctx.fillText(`${Math.round(p[2])} mm model Z`,x+r+7,y+8);
    });
  }
  ctx.font='7px ui-monospace,monospace';ctx.fillStyle='#4e7265';ctx.textAlign='right';ctx.fillText('X →  /  Y ↑   ·   MODEL SPACE',w-20,h-18);
}
function updateUI() {
  if(!control||!raw)return;
  $('strength').textContent=Math.round(control.strength).toLocaleString();$('entropy').textContent=control.entropy.toFixed(2);$('spread').textContent=control.spread.toFixed(1);$('confidence').textContent=(control.confidence*100).toFixed(0)+'%';
  $('gesture').textContent=control.gesture.toUpperCase();$('motionDetail').textContent=`${Math.hypot(...control.velocity).toFixed(0)} model mm/s`;
  $('presence').replaceChildren();const dot=document.createElement('i');$('presence').append(dot,document.createTextNode(control.stale?'STALE FRAME':!control.calibrated?'RAW ONLY':control.active?'FIELD ACTIVE':'FIELD IDLE'));
  dot.style.background=control.active&&!control.stale?'var(--mint)':'var(--muted)';
  $('frameStatus').textContent=`FRAME ${String(raw.seq).padStart(5,'0')} · ${raw.dropped_total} REPORTED DROPS`;
  [...$('channels').children].forEach((node,i)=>{node.querySelector('.channel-header span').textContent=(control.proportions[i]*100).toFixed(0)+'%';node.querySelector('.bar-fill').style.height=clamp(control.signal[i]/700)*100+'%';node.querySelector('.bar-raw').textContent=String(raw.raw[i])+(raw.valid[i]?'':' !');node.querySelector('.bar-baseline').textContent=baseline?`b ${Math.round(baseline[i])}`:'b unknown';node.style.opacity=raw.valid[i]?'1':'.4';node.setAttribute('aria-label',`${channelConfig[i]?.id??'E'+i}: raw ${raw.raw[i]}, ${raw.valid[i]?'valid':'invalid'}`);});
}
function resize() {
  const rect=$('stage').getBoundingClientRect(),dpr=Math.min(2,devicePixelRatio||1);canvasWidth=rect.width;canvasHeight=rect.height;
  canvas.width=Math.round(rect.width*dpr);canvas.height=Math.round(rect.height*dpr);context.setTransform(dpr,0,0,dpr,0,0);
}
new ResizeObserver(resize).observe($('stage'));

async function audioDeadline(promise,message) {
  let timer;
  try{return await Promise.race([promise,new Promise((_,reject)=>{timer=setTimeout(()=>reject(new Error(message)),5000);})]);}
  finally{clearTimeout(timer);}
}
async function toggleAudio() {
  if(audioBusy)return;audioBusy=true;
  try {
    if(!audioContext){const Constructor=window.AudioContext||window.webkitAudioContext;if(!Constructor)throw new Error('Web Audio is unavailable');
      audioContext=new Constructor();await audioDeadline(audioContext.resume(),'Audio output did not start; check your browser output device and retry.');if(!audioContext.audioWorklet)throw new Error('AudioWorklet needs a supported browser on localhost or HTTPS');
      await audioDeadline(audioContext.audioWorklet.addModule('worklet.js'),'Audio processor could not be loaded.');audioNode=new AudioWorkletNode(audioContext,'spatialcap',{numberOfInputs:0,numberOfOutputs:1,outputChannelCount:[2]});
      masterGain=audioContext.createGain();masterGain.gain.value=0;audioNode.connect(masterGain).connect(audioContext.destination);audioNode.port.postMessage({type:'mode',mode});
      audioNode.onprocessorerror=()=>{audioOn=false;masterGain.gain.value=0;status('Audio processor stopped. Reload the page to restart the local instrument.');};
    }
    audioOn=!audioOn;if(audioOn){await audioDeadline(audioContext.resume(),'Audio output did not resume; check the browser output device.');masterGain.gain.setTargetAtTime(Number($('master').value)/100,audioContext.currentTime,.03);}else{audioNode.port.postMessage({type:'panic'});masterGain.gain.setTargetAtTime(0,audioContext.currentTime,.01);}
    $('audioStart').textContent=audioOn?'◖ Mute sound':'◖ Enable sound';
  }catch(error){audioOn=false;status('Audio: '+error.message);$('audioStart').textContent='Retry sound';if(audioContext&&!audioNode){await audioContext.close();audioContext=null;}}
  finally{audioBusy=false;}
}
function panic() {
  audioNode?.port.postMessage({type:'panic'});handPresent=false;autopilot=false;
  audioOn=false;if(masterGain)masterGain.gain.setTargetAtTime(0,audioContext.currentTime,.01);$('audioStart').textContent='◖ Enable sound';
  if(replay){replay.play=false;$('replayPlay').textContent='Play replay';}
  updateButtons();status('Panic cleared persistent voices and stopped field presence. Sound can be restarted by adding a hand or playing replay.');
}
function updateButtons() {
  for(const [id,on] of [['demo',autopilot],['handToggle',handPresent],['secondHand',secondHand]]){$(id).classList.toggle('selected',on);$(id).setAttribute('aria-pressed',String(on));}
  $('handToggle').textContent=handPresent?'Hand present':'Add hand';$('secondHand').textContent=secondHand?'− Second proxy':'+ Second proxy';
}

function finishRecording(message='Synthetic take complete.') {
  recording=false;$('record').classList.remove('recording');$('record').textContent='● Record simulation';
  $('downloadRaw').disabled=$('downloadManifest').disabled=$('downloadTruth').disabled=!capture.length;
  status(`${message} ${capture.length} raw frames. Download both raw NDJSON and manifest to preserve provenance.`);
}
function toggleRecording() {
  if(replay)return;
  if(recording){finishRecording();return;}
  recording=true;capture=[];captureTruth=[];captureStarted=performance.now();captureGeometry={geometry,positions:positions.map(p=>p.slice()),baseline:baseline.slice(),model:structuredClone(condition),rng_state:simulation.state};
  $('record').classList.add('recording');$('record').textContent='■ Stop recording';$('downloadRaw').disabled=$('downloadManifest').disabled=$('downloadTruth').disabled=true;
  status('Recording synthetic raw frames. Maximum 60 seconds or 6,000 frames; sample cadence follows the browser animation clock.');
}
const rawText=()=>capture.map(frame=>JSON.stringify(frame)).join('\n')+'\n';
const truthText=()=>captureTruth.map(row=>JSON.stringify(row)).join('\n')+'\n';
function download(name,body,type='application/octet-stream') {const url=URL.createObjectURL(new Blob([body],{type})),a=document.createElement('a');a.href=url;a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);}
async function manifestForCapture() {
  if(!capture.length)throw new Error('Record a synthetic take first');
  const geom=captureGeometry;
  const sourceHashes={};for(const file of ['field.js','dsp.js','app.js']){const response=await fetch(file);if(!response.ok)throw new Error('Cannot read model source identity');sourceHashes[file]=await sha256(await response.arrayBuffer());}
  return {version:'0.2',session_id:'browser-synthetic-'+capture[0].t_us,evidence_class:'synthetic',
    firmware:{git_sha:'not-applicable-browser-simulation',sdk:'Web Audio / browser ES modules',source_sha256:sourceHashes},
    acquisition:{raw_units:'counts',timebase:'device_monotonic_us',clock_origin:'browser monotonic clock represented in wire units',sampling:'animation frames, bounded display cadence',simultaneous_model:true,scan_span_us:0},
    geometry:{geometry_id:geom.geometry,units:'mm',status:'synthetic_model_only',electrodes:geom.positions.map((p,i)=>({id:`E${i}`,gpio:null,position_mm:p,electrode_radius_mm:20}))},
    channels:geom.positions.map((_,i)=>({id:`E${i}`,gpio:null,polarity:1,gain:1})),calibration:{baseline:geom.baseline,method:'known synthetic model baseline; frozen',noise_mad:geom.positions.map(()=>0)},
    model:{id:'browser-illustrative-001',formula:'900 / (1 + squared_distance_mm / 2500)^1.25 per proxy',baseline_counts:10000,conditions:geom.model,rng:'xorshift32',initial_rng_state:geom.rng_state,comparison:'distinct illustrative model, not the Python quantitative forward model',no_physical_claims:true},
    truth_file:'truth.ndjson',truth_sha256:await sha256(truthText()),raw_file:'raw.ndjson',raw_sha256:await sha256(rawText()),frame_count:capture.length};
}
async function loadReplay() {
  $('importError').textContent='';$('loadReplay').disabled=true;
  try {
    const mf=$('manifestFile').files[0],rf=$('rawFile').files[0];if(!mf||!rf)throw new Error('Choose both a manifest and its raw file');
    if(mf.size>262144||rf.size>20*1024*1024)throw new Error('File size exceeds the replay bound');
    const manifest=strictJSON(await mf.text(),262144),buffer=await rf.arrayBuffer();
    if(await sha256(buffer)!==manifest.raw_sha256)throw new Error('SHA256 mismatch: these raw bytes do not belong to this manifest');
    if(rf.name!==manifest.raw_file)throw new Error('Raw filename differs from manifest');
    const text=new TextDecoder('utf-8',{fatal:true}).decode(buffer),validated=validateReplay(manifest,text);
    if(recording)finishRecording('Replay ended the synthetic take.');
    audioNode?.port.postMessage({type:'panic'});motion=new Motion();trails=[];
    positions=validated.positions;baseline=validated.baseline;channelConfig=manifest.channels;
    validated.frames.forEach(frame=>{Object.freeze(frame.raw);Object.freeze(frame.valid);Object.freeze(frame);});
    replay={...validated,manifest,index:0,play:true,wallStart:performance.now(),positionUs:0,bytes:buffer};
    geometry=manifest.geometry.geometry_id??'RECORDED';makeChannels();
    $('geometry').disabled=$('height').disabled=$('demo').disabled=$('handToggle').disabled=$('secondHand').disabled=$('record').disabled=true;
    $('downloadRaw').disabled=$('downloadManifest').disabled=$('downloadTruth').disabled=true;$('live').hidden=false;$('replayControls').hidden=false;$('replayPlay').textContent='Pause replay';
    $('evidenceTag').textContent=`REPLAY · ${manifest.evidence_class.toUpperCase()}`;$('stageMode').textContent='RECORDED RAW / DERIVED CONTROLS';
    $('stageHint').textContent='Original raw bytes remain unchanged. Playback timing is a host simulation.';
    status(`${manifest.session_id}: ${validated.frames.length} verified frames, ${validated.gaps} sequence gaps. ${baseline?'Baseline from manifest.':'No baseline: raw visualization only; synthesis is inactive.'}`);
    $('importDialog').close();
  }catch(error){$('importError').textContent=error.message;}
  finally{$('loadReplay').disabled=false;}
}
function returnToLive() {
  replay=null;motion=new Motion();trails=[];geometry=$('geometry').value;positions=GEOMETRIES[geometry].map(p=>p.slice());baseline=positions.map(()=>10000);channelConfig=[];
  $('geometry').disabled=$('height').disabled=$('demo').disabled=$('handToggle').disabled=$('secondHand').disabled=$('record').disabled=false;
  $('live').hidden=true;$('replayControls').hidden=true;$('downloadRaw').disabled=$('downloadManifest').disabled=$('downloadTruth').disabled=!capture.length;
  $('evidenceTag').textContent='SYNTHETIC LAB';$('stageMode').textContent='SIMULATED SELF-CAPACITANCE';$('stageHint').textContent='Drag to disturb the field · arrow keys to move · Space for presence';
  audioNode?.port.postMessage({type:'panic'});makeChannels();status('Returned to the illustrative model. No physical sensing measurements are being made.');
}
const timeLabel=us=>`${Math.floor(us/60000000)}:${String(Math.floor(us/1000000)%60).padStart(2,'0')}`;
function seekReplay(fraction) {
  if(!replay)return;
  const first=replay.frames[0].t_us,last=replay.frames.at(-1).t_us;
  replay.positionUs=clamp(fraction)*(last-first);replay.wallStart=performance.now()-replay.positionUs/1000;
  let low=0,high=replay.frames.length-1;while(low<high){const mid=Math.ceil((low+high)/2);if(replay.frames[mid].t_us<=first+replay.positionUs)low=mid;else high=mid-1;}replay.index=low;
  motion=new Motion();trails=[];audioNode?.port.postMessage({type:'panic'});
}
function tick(now) {
  if(now-lastFrame>=14){lastFrame=now;
    if(replay){
      const frames=replay.frames,first=frames[0].t_us,last=frames.at(-1).t_us;
      if(replay.play)replay.positionUs=Math.min(last-first,(now-replay.wallStart)*1000);
      const moment=first+replay.positionUs;
      while(replay.index+1<frames.length&&frames[replay.index+1].t_us<=moment)replay.index++;
      raw=frames[replay.index];control=features(raw,positions,baseline,channelConfig);control.stale=moment-raw.t_us>250000;
      if(control.stale)control.active=false;
      control=motion.update(control);
      if(replay.play&&replay.positionUs>=last-first){replay.play=false;$('replayPlay').textContent='Replay again';audioNode?.port.postMessage({type:'panic'});}
      if(!replay.play)control={...control,active:false,stale:true};
      $('replaySeek').value=last>first?String(replay.positionUs/(last-first)*1000):'0';$('replayTime').textContent=`${timeLabel(replay.positionUs)} / ${timeLabel(last-first)}`;
    }else{
      const time=(now-start)/1000;
      if(autopilot&&!dragging){hand[0]=65*Math.cos(time*.64);hand[1]=46*Math.sin(time*.64);hand[2]=Number($('height').value)+8*Math.sin(time*.32);}
      const hands=handPresent?[hand]:[];if(secondHand&&handPresent)hands.push([-hand[0]-25,hand[1]+20,hand[2]+15]);
      raw=simulation.frame(positions,hands,Math.round((now-start)*1000),sequence++,condition);control=motion.update(features(raw,positions,baseline));
      if(recording){capture.push(structuredClone(raw));captureTruth.push({seq:raw.seq,t_us:raw.t_us,hands_mm:hands.map(p=>p.slice())});if(capture.length>=6000||now-captureStarted>=60000)finishRecording('Recording bound reached.');}
    }
    if(control.centroid){trails.push(control.centroid.slice());if(trails.length>120)trails.shift();}else if(trails.length)trails.shift();
    if(audioNode&&audioOn)audioNode.port.postMessage({type:'control',control});
  }
  draw(now);if(now-lastUI>100){updateUI();lastUI=now;}
  requestAnimationFrame(tick);
}
function pointer(event) {
  const rect=$('stage').getBoundingClientRect(),[ox,oy,scale]=project([0,0,0]);
  hand[0]=clamp((event.clientX-rect.left-ox)/scale-hand[2]*.2,-220,220);hand[1]=clamp(-(event.clientY-rect.top-oy)/scale-hand[2]*.25,-150,150);
  handPresent=true;autopilot=false;updateButtons();
}
$('stage').addEventListener('pointerdown',event=>{if(replay)return;dragging=true;$('stage').setPointerCapture(event.pointerId);$('stage').focus();pointer(event);});
$('stage').addEventListener('pointermove',event=>{if(dragging&&!replay)pointer(event);});
$('stage').addEventListener('pointerup',()=>{dragging=false;});$('stage').addEventListener('pointercancel',()=>{dragging=false;});
$('stage').addEventListener('keydown',event=>{if(replay)return;let handled=true;switch(event.code){case'ArrowLeft':hand[0]-=5;break;case'ArrowRight':hand[0]+=5;break;case'ArrowUp':hand[1]+=5;break;case'ArrowDown':hand[1]-=5;break;case'Space':handPresent=!handPresent;break;default:handled=false;}if(handled){event.preventDefault();autopilot=false;hand[0]=clamp(hand[0],-220,220);hand[1]=clamp(hand[1],-150,150);updateButtons();}});
document.addEventListener('keydown',event=>{if(event.code==='Escape')panic();});
$('audioStart').onclick=toggleAudio;$('panic').onclick=panic;$('geometry').onchange=()=>setGeometry($('geometry').value);
$('height').oninput=()=>{hand[2]=Number($('height').value);$('heightValue').textContent=$('height').value+' mm';};
$('master').oninput=()=>{$('masterValue').textContent=$('master').value+'%';if(masterGain&&audioOn)masterGain.gain.setTargetAtTime(Number($('master').value)/100,audioContext.currentTime,.03);};
$('demo').onclick=()=>{autopilot=!autopilot;handPresent=true;updateButtons();};$('handToggle').onclick=()=>{handPresent=!handPresent;updateButtons();};$('secondHand').onclick=()=>{secondHand=!secondHand;updateButtons();};
$('record').onclick=toggleRecording;$('downloadRaw').onclick=()=>download('raw.ndjson',rawText(),'application/x-ndjson');
$('downloadTruth').onclick=()=>download('truth.ndjson',truthText(),'application/x-ndjson');
$('downloadManifest').onclick=async()=>{try{download('manifest.json',JSON.stringify(await manifestForCapture(),null,2)+'\n','application/json');}catch(error){status(error.message);}};
$('import').onclick=()=>{$('importError').textContent='';$('importDialog').showModal();};$('loadReplay').onclick=loadReplay;$('live').onclick=returnToLive;
$('replayPlay').onclick=()=>{if(!replay)return;if(replay.positionUs>=replay.frames.at(-1).t_us-replay.frames[0].t_us)seekReplay(0);replay.play=!replay.play;replay.wallStart=performance.now()-replay.positionUs/1000;$('replayPlay').textContent=replay.play?'Pause replay':'Play replay';if(!replay.play)audioNode?.port.postMessage({type:'panic'});};
$('replaySeek').oninput=()=>seekReplay(Number($('replaySeek').value)/1000);
document.querySelectorAll('[data-memory]').forEach(button=>{button.onclick=()=>{audioNode?.port.postMessage({type:'memory',action:button.dataset.memory});status(`Gesture memory: ${button.dataset.memory}. Its 512-control buffer is independent of raw capture.`);};});
document.addEventListener('visibilitychange',()=>{if(document.hidden){audioNode?.port.postMessage({type:'panic'});if(masterGain)masterGain.gain.value=0;audioOn=false;$('audioStart').textContent='◖ Enable sound';if(replay){replay.play=false;$('replayPlay').textContent='Play replay';}if(recording)finishRecording('Hidden tab ended the take.');}});
makeInstruments();makeChannels();setMode(mode);resize();requestAnimationFrame(tick);
// Read-only research inspection. No device/session authority is implied.
window.spatialcap={snapshot:()=>structuredClone({mode,geometry,raw,control,audioOn,audioState:audioContext?.state??'not-created',replay:replay?{index:replay.index,count:replay.frames.length,play:replay.play,evidence:replay.manifest.evidence_class}:null,recording,captured: capture.length}),setMode};
