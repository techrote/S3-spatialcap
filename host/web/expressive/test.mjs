import assert from 'node:assert/strict';
import './core.js';
import {makeTrace,renderTake,pcmWav} from './render.js';
const {Controls,Synth,field,modes,mappings,rng}=globalThis.SpatialCapExpressive;
const controls=new Controls();
assert.equal(controls.update(field([],0)).active,false);
assert.equal(controls.update({t:1,values:[NaN],valid:[]}),null);
const valid=field([{x:.4,y:.3,z:.2}],.1,{missing:3});
for(const m of mappings){const c=new Controls().update(valid,m);assert(c.active);assert.equal(c.w[3],0);assert(c.w.every(Number.isFinite));}
const c1=controls.update(valid),c2=controls.update({...valid,t:.15,valid:[true,true,true,true,true,true,true]});
assert(!c1.continuous&&!c2.continuous);assert(c2.dp.every(x=>x===0));
assert.deepEqual(makeTrace('dual',{noise:.04,drift:.01,mismatch:.3,missing:2}),makeTrace('dual',{noise:.04,drift:.01,mismatch:.3,missing:2}));
const trace=makeTrace('dual'),sounds=[];
function distance(a,b){let n=0;for(let i=0;i<a.length;i++)n+=(a[i]-b[i])**2;return Math.sqrt(n/a.length);}
for(const mode of modes){
  const a=renderTake(trace,{mode,fs:8000}),b=renderTake(trace,{mode,fs:8000}),d=renderTake(trace,{mode,mapping:'centroid',fs:8000});
  assert.deepEqual(a.left,b.left);assert.deepEqual(a.right,b.right);
  let peak=0;for(let i=0;i<a.left.length;i++){assert(Number.isFinite(a.left[i])&&Number.isFinite(a.right[i]));peak=Math.max(peak,Math.abs(a.left[i]),Math.abs(a.right[i]));}
  assert(peak>.001&&peak<=.32,mode+' headroom');assert(a.left.slice(-1000).every(x=>x===0));assert(distance(a.left,d.left)>1e-4,mode+' direct-v-centroid');sounds.push(a.left);
  const wav=pcmWav(a);assert.equal(new DataView(wav.buffer).getUint32(40,true),a.left.length*4);
  const synth=new Synth(8000,mode);synth.control(valid);const l=new Float32Array(800),r=new Float32Array(800);synth.process(l,r);synth.panic();synth.process(l,r);assert(l.every(x=>x===0)&&r.every(x=>x===0));
}
for(let i=0;i<sounds.length;i++)for(let j=0;j<i;j++)assert(distance(sounds[i],sounds[j])>.001);
const loom=new Synth(8000,'gesture-loom');loom.control(valid);loom.memory('record');
for(let i=1;i<40;i++)assert(loom.control({...valid,t:.1+i*.021}));
loom.memory('play');assert(loom.loop);assert(Math.abs(loom.times[39-1]-.021*38)<1e-8);assert(!loom.control({...valid,t:2}));assert.equal(loom.count,0);assert.equal(loom.sample()[0],0);
const a=new Synth(8000,'phase-field'),b=new Synth(8000,'phase-field');a.control(valid);b.control(valid);const l=new Float32Array(600),r=new Float32Array(600),ll=new Float32Array(600),rr=new Float32Array(600);a.process(l,r);for(let i=0;i<600;i+=100)b.process(ll.subarray(i,i+100),rr.subarray(i,i+100));assert.deepEqual(l,ll);assert.deepEqual(r,rr);
assert.throws(()=>renderTake([{...valid,t:1},{...valid,t:0}]));
console.log('Expressive instruments: six modes, five mappings, deterministic PCM, valid-mask exclusion, gesture timestamps, stale/panic, partition and WAV checks PASS.');
