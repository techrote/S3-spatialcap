import {mkdir,writeFile} from 'node:fs/promises';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
import {execFileSync} from 'node:child_process';
import './core.js';
import {makeTrace,renderTake,pcmWav} from './render.js';
const {modes,Controls}=globalThis.SpatialCapExpressive,out=process.argv[2];if(!out)throw Error('output directory required');
await mkdir(out,{recursive:false});
const trace=makeTrace('dual'),faults=makeTrace('dual',{noise:.04,drift:.01,mismatch:.4,missing:2});
const hash=x=>createHash('sha256').update(x).digest('hex');
const traceFile=JSON.stringify({version:1,evidence_class:'synthetic',geometry:'FIELD-7 proxy',units:'dimensionless model response',frames:trace},null,2)+'\n';
await writeFile(join(out,'dual-field-take.json'),traceFile);
await writeFile(join(out,'fault-field-take.json'),JSON.stringify({version:1,evidence_class:'synthetic',frames:faults},null,2)+'\n');
const stats=[];
for(const mode of modes){
  let direct=null;
  for(const mapping of ['vector','centroid']){
    const a=renderTake(trace,{mode,mapping}),wav=pcmWav(a),name=mode+'-'+mapping+'.wav';let peak=0,energy=0,diff=0;
    for(let i=0;i<a.left.length;i++){if(!Number.isFinite(a.left[i])||!Number.isFinite(a.right[i]))throw Error('nonfinite');peak=Math.max(peak,Math.abs(a.left[i]),Math.abs(a.right[i]));energy+=a.left[i]**2+a.right[i]**2;if(direct)diff+=(a.left[i]-direct[i])**2;}
    if(peak<=.001||peak>.32)throw Error('headroom '+mode);
    if(!direct)direct=a.left;
    await writeFile(join(out,name),wav);stats.push({mode,mapping,file:name,sha256:hash(wav),frames:a.left.length,sample_rate:a.fs,peak,rms:Math.sqrt(energy/(2*a.left.length)),difference_from_direct_rms:mapping==='centroid'?Math.sqrt(diff/a.left.length):0});
  }
}
const faultStats={};for(const mapping of ['vector','raw','relative','centroid','hybrid']){
  const clean=new Controls(),fault=new Controls();let active=0,loss=0,motion=0,n=0;
  for(let i=0;i<trace.length;i++){const a=clean.update(trace[i],mapping),b=fault.update(faults[i],mapping);if(b.active)active++;if(a.active&&b.active){loss+=a.w.reduce((sum,v,j)=>sum+Math.abs(v-b.w[j]),0);motion+=Math.abs(a.motion-b.motion);n++;}}
  faultStats[mapping]={fault_active_frames:active,matched_active_frames:n,mean_l1_control_change:loss/Math.max(1,n),mean_motion_change:motion/Math.max(1,n)};
}
const report={evidence_class:'synthetic hosted software',source_sha:execFileSync('git',['rev-parse','HEAD'],{encoding:'utf8'}).trim(),node:process.version,trace_sha256:hash(traceFile),audio:stats,fault_comparison:faultStats,physical_sensing:'NOT RUN',listening:'NOT RUN',physical_latency:'NOT RUN'};
await writeFile(join(out,'qualification.json'),JSON.stringify(report,null,2)+'\n');
console.log('Generated '+stats.length+' stereo WAVs; synthetic only.');
