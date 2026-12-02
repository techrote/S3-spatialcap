import assert from 'node:assert/strict';
import {SyntheticField,GEOMETRIES,features,Motion,strictJSON,validateReplay,sha256} from './field.js';
import {FieldSynth,MODES} from './dsp.js';

const makeControl=(extra={})=>({t_us:0,active:true,strength:1500,proportions:[.1,.1,.15,.2,.1,.15,.2],centroid:[20,30,0],velocity:[100,50,0],spread:45,confidence:.6,entropy:.8,...extra});
let checks=0;
const test=(name,callback)=>{callback();checks++;console.log('PASS '+name);};
test('Strict JSON rejects duplicate keys, nonfinite and invalid grammar',()=>{
  for(const source of ['{"x":1,"x":2}','{"a":{"x":1,"x":2}}','{"x":1e999}','[1,]','{"a":1,}','true false','[NaN]'])assert.throws(()=>strictJSON(source));
  assert.equal(strictJSON('{"text":"escaped \\\" key", "x":[true, null, 1.2e-5]}').x[2],.000012);
  assert.throws(()=>strictJSON('['.repeat(35)+'0'+']'.repeat(35)));
});
test('Synthetic generation is seeded and no hand produces no position',()=>{
  const a=new SyntheticField(42),b=new SyntheticField(42),geometry=GEOMETRIES['FIELD-7'];
  assert.deepEqual(a.frame(geometry,[[20,30,70]],10000,0),b.frame(geometry,[[20,30,70]],10000,0));
  const idle=a.frame(geometry,[],20000,1),c=features(idle,geometry,geometry.map(()=>10000));
  assert.equal(c.active,false);assert.equal(c.centroid,null);
});
test('All six geometries retain bounded finite vectors',()=>{
  for(const geometry of Object.values(GEOMETRIES)){const frame=new SyntheticField().frame(geometry,[[0,0,65]],0,0),c=features(frame,geometry,geometry.map(()=>10000));assert.equal(c.proportions.length,geometry.length);assert(c.proportions.every(Number.isFinite));assert(c.entropy>=0&&c.entropy<=1);}
});
const frame={version:'0.1',seq:0,t_us:0,raw:[10500],valid:[true],dropped_total:0};
const manifest={version:'0.2',session_id:'test',evidence_class:'synthetic',firmware:{git_sha:'test'},acquisition:{raw_units:'counts',timebase:'device_monotonic_us'},geometry:{units:'mm',electrodes:[{id:'E0',position_mm:[0,0,0]}]},channels:[{id:'E0',polarity:1,gain:1}],calibration:{baseline:[10000]},raw_file:'raw.ndjson',raw_sha256:'a'.repeat(64),frame_count:1};
test('Replay rejects invalid vectors, timestamps, unknown fields and prototype keys',()=>{
  assert.equal(validateReplay(manifest,JSON.stringify(frame)+'\n').frames.length,1);
  for(const changed of [{...frame,raw:[-1]},{...frame,seq:true},{...frame,valid:[1]},{...frame,unexpected:3},{...frame,t_us:1e18}])assert.throws(()=>validateReplay(manifest,JSON.stringify(changed)+'\n'));
  assert.throws(()=>validateReplay({...manifest,frame_count:2},JSON.stringify(frame)+'\n'+JSON.stringify(frame)+'\n'));
  assert.throws(()=>validateReplay({...manifest,raw_file:'../raw.ndjson'},JSON.stringify(frame)+'\n'));
  const parsed=strictJSON('{"__proto__":{"polluted":true}}');assert.equal({}.polluted,undefined);assert.equal(parsed.__proto__.polluted,true);
});
test('Absent physical baseline disables derived musical output',()=>{
  const noBaseline={...manifest,evidence_class:'physical'};delete noBaseline.calibration;
  const parsed=validateReplay(noBaseline,JSON.stringify(frame)+'\n');assert.equal(parsed.baseline,null);
  assert.equal(features(frame,[[0,0,0]],parsed.baseline).active,false);
});
test('Motion resets across stale gaps and does not produce NaN velocity',()=>{
  const m=new Motion();m.update(makeControl());const c=m.update(makeControl({t_us:400000,centroid:[30,30,0]}));assert.deepEqual(c.velocity,[0,0,0]);
  const idle=m.update(makeControl({active:false,t_us:410000}));assert.equal(idle.active,false);
});
const sounds=[];
for(const mode of MODES)test('DSP '+mode+' is deterministic, audible and releases stale input',()=>{
  const a=new FieldSynth(8000),b=new FieldSynth(8000);a.setMode(mode);b.setMode(mode);a.control(makeControl());b.control(makeControl());
  const left=new Float32Array(1600),right=new Float32Array(1600),other=new Float32Array(1600),otherR=new Float32Array(1600);a.process(left,right);b.process(other,otherR);
  assert.deepEqual(left,other);assert(left.every(v=>Number.isFinite(v)&&Math.abs(v)<=.65));assert(Math.max(...left.map(Math.abs))>.001);sounds.push(left);
  const tail=new Float32Array(6400),tailR=new Float32Array(6400);a.process(tail,tailR);assert(Math.max(...tail.slice(-400).map(Math.abs))<1e-7);
});
test('Six instruments have distinct audio signatures',()=>{
  for(let i=0;i<sounds.length;i++)for(let j=0;j<i;j++)assert(Math.sqrt(sounds[i].reduce((s,v,k)=>s+(v-sounds[j][k])**2,0)/1600)>.003);
});
test('Direct vector DSP ignores positions; block partition does not change output',()=>{
  const a=new FieldSynth(8000),b=new FieldSynth(8000);a.control(makeControl({centroid:[-80,40,0]}));b.control(makeControl({centroid:[80,-40,90]}));
  const whole=new Float32Array(1000),right=new Float32Array(1000),parts=new Float32Array(1000);a.process(whole,right);
  for(let i=0;i<5;i++){const l=new Float32Array(200),r=new Float32Array(200);b.process(l,r);parts.set(l,i*200);}assert.deepEqual(whole,parts);
});
test('Malformed controls panic and memory remains bounded',()=>{
  const synth=new FieldSynth(8000);synth.setMode('gesture-memory');for(let i=0;i<600;i++)synth.control(makeControl({t_us:i*10000}));assert.equal(synth.memoryCount,512);synth.memoryAction('play');assert.equal(synth.tapeCount,512);
  assert.equal(synth.control(makeControl({proportions:[NaN]})),false);assert.equal(synth.tapeCount,0);
  assert.throws(()=>synth.process(new Float32Array(8193),new Float32Array(8193)));
});
test('Explicit stale heartbeats clear every persistent mode',()=>{
  for(const mode of ['field-resonator','orbital-hand','gesture-memory']){
    const synth=new FieldSynth(8000);synth.setMode(mode);synth.control(makeControl());
    const l=new Float32Array(800),r=new Float32Array(800);synth.process(l,r);synth.control(makeControl({t_us:100000}));
    if(mode==='gesture-memory')synth.memoryAction('play');
    for(let i=0;i<6;i++){synth.control(makeControl({t_us:200000+i*100000,stale:true}));synth.process(l,r);}
    assert(Math.max(...l.map(Math.abs))<1e-7);assert.equal(synth.tapeCount,0);assert(synth.orbitEnergy.every(v=>v===0));assert(synth.resRe.every(v=>v===0));
  }
});
assert.equal(await sha256('abc'),'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad');checks++;
console.log(`${checks} browser-core checks passed; no physical audio or sensing claim.`);

await import('./expressive/test.mjs');
