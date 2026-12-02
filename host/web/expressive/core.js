/* SpatialCap expressive DSP: synthetic-only, dependency-free. */
function makeCore(){
  const N=7, TAU=2*Math.PI, modes=['field-choir','spatial-resonator','phase-field','gesture-loom','electrode-organism','field-granular'], scale=[0,3,5,7,10,12,15], clamp=(v,a=0,b=1)=>Math.max(a,Math.min(b,v));
  const pads=[[0,0],...Array.from({length:6},(_,i)=>[.65*Math.cos(i*TAU/6),.65*Math.sin(i*TAU/6)])];
  function rng(seed=17){let s=seed>>>0||1;return ()=>{s^=s<<13;s^=s>>>17;s^=s<<5;return (s>>>0)/4294967296;};}
  function field(sources,t,options={},random=rng(17)){
    const n=clamp(options.noise||0,0,.1),d=clamp(options.drift||0,0,.1),g=clamp(options.mismatch||0,0,.8);
    return {t,values:pads.map(([x,y],i)=>clamp(sources.reduce((sum,s)=>sum+clamp(s.gain??1)/(1+12*((x-s.x)**2+(y-s.y)**2+s.z**2))**1.3,0)*(1+g*Math.sin(i*2.3))+d*Math.sin(t*.13+i)+n*(2*random()-1),0,2)),valid:pads.map((_,i)=>i!==options.missing)};
  }
  class Controls{
    constructor(){this.last=null;}
    update(f, mapping='vector'){
      if(!f||!Number.isFinite(f.t)||!Array.isArray(f.values)||f.values.length!==N||!Array.isArray(f.valid)||f.valid.length!==N){this.last=null;return null;}
      const valid=f.valid.map((v,i)=>v===true&&Number.isFinite(f.values[i])&&f.values[i]>=0), count=valid.filter(Boolean).length;
      const raw=f.values.map((v,i)=>valid[i]?clamp(v,0,2):0),sum=raw.reduce((a,b)=>a+b,0),active=count>=4&&sum>.035;
      const p=raw.map(v=>active?v/sum:0),level=active?1-Math.exp(-sum*1.3):0;
      const x=p.reduce((s,v,i)=>s+v*pads[i][0],0),y=p.reduce((s,v,i)=>s+v*pads[i][1],0);
      const conc=active?clamp((p.reduce((s,v)=>s+v*v,0)-1/N)/(1-1/N)):0,conf=active?count/N*(1-Math.exp(-sum*3)):0;
      const dt=this.last?f.t-this.last.t:0,continuous=active&&this.last?.active&&dt>0&&dt<=.25&&valid.every((v,i)=>v===this.last.valid[i]);
      const dp=raw.map((v,i)=>continuous?clamp((p[i]-this.last.p[i])/dt,-8,8):0);
      const motion=clamp(dp.reduce((s,v)=>s+Math.abs(v),0)/8),approach=continuous?clamp((level-this.last.level)/dt,-4,4):0;
      this.last={t:f.t,active,p,level,valid};
      let w=p.slice();
      if(mapping==='raw')w=raw.map(v=>clamp(v));
      if(mapping==='relative')w=p.map(v=>clamp((v-1/N)*2));
      if(mapping==='centroid'||mapping==='hybrid'){
        const q=pads.map(([a,b])=>Math.exp(-7*((a-x)**2+(b-y)**2))),den=q.reduce((a,b)=>a+b,0);
        w=p.map((v,i)=>active?(mapping==='hybrid'?(v+q[i]/den)*.5:q[i]/den):0);
      }
      return {t:f.t,active,raw,p,w,level,x,y,conc,conf,motion,approach,dp,valid,continuous};
    }
  }
  class Synth{
    constructor(fs=48000,mode=modes[0],seed=17){
      if(!Number.isFinite(fs)||fs<8000||fs>192000||!modes.includes(mode))throw Error('invalid synth');
      this.fs=fs;this.mode=mode;this.random=rng(seed);this.c=new Controls();this.ph=new Float64Array(N);this.a=new Float64Array(N);this.b=new Float64Array(N);this.e=new Float64Array(N);this.w=new Float64Array(N);this.target=new Float64Array(N);this.res=new Float64Array(N).fill(1);this.fr=scale.map(n=>130.8128*2**(n/12));this.grains=Array.from({length:16},()=>({age:1,len:1,ph:0,f:0,pan:0}));this.tape=new Float32Array(512*N);this.head=0;this.count=0;this.play=0;this.record=false;this.loop=false;this.env=0;this.level=0;this.motion=0;this.conc=0;this.since=1e9;this.spawn=0;this.clock=0;this.lastT=null;this.alpha=1-Math.exp(-1/(fs*.018));this.dead=false;this.out=[0,0];
    }
    memory(action){if(action==='record'){this.head=this.count=0;this.record=true;this.loop=false;}else if(action==='play'){this.record=false;this.loop=this.count>1;this.play=0;}else if(action==='clear'){this.head=this.count=0;this.record=this.loop=false;}else throw Error('unknown memory action');}
    panic(){this.dead=true;this.level=0;this.target.fill(0);this.a.fill(0);this.b.fill(0);this.e.fill(0);this.w.fill(0);this.env=0;this.loop=this.record=false;for(const g of this.grains)g.age=g.len;this.c.last=null;this.lastT=null;this.since=1e9;}
    control(f,mapping='vector'){
      if(!f||!Number.isFinite(f.t)||(this.lastT!==null&&f.t<=this.lastT)){this.panic();return false;}
      const c=this.c.update(f,mapping);if(!c){this.panic();return false;}
      if(c.valid.filter(Boolean).length<4){this.panic();return false;}
      const previous=this.level;this.dead=false;this.lastT=f.t;this.since=0;this.level=c.level;this.motion=c.motion;this.conc=c.conc;
      for(let i=0;i<N;i++){
        const t=c.w[i]*c.level;
        if(this.mode==='spatial-resonator'&&c.continuous)this.a[i]=clamp(this.a[i]+.6*Math.max(0,t-this.target[i]),-1,1);
        if(this.mode==='spatial-resonator'&&c.active&&previous===0)this.a[i]=clamp(this.a[i]+.45*t,-1,1);
        this.target[i]=t;
      }
      if(this.record&&c.active){for(let i=0;i<N;i++)this.tape[this.head*N+i]=this.target[i];this.head=(this.head+1)%512;this.count=Math.min(512,this.count+1);}
      return true;
    }
    sample(){
      const fs=this.fs, stale=++this.since>fs*.25,mode=this.mode;
      if(stale&&!this.dead){this.panic();}
      if(this.dead){this.out[0]=this.out[1]=0;return this.out;}
      let level=this.level,l=0,r=0;
      this.env+=this.alpha*(level-this.env);
      for(let i=0;i<N;i++){
        let target=this.target[i];
        if(mode==='gesture-loom'&&this.loop&&this.count>1){let k=(this.head-this.count+Math.floor(this.play)+512)%512;target=.55*target+.65*this.tape[k*N+i];}
        this.w[i]+=this.alpha*(target-this.w[i]);
      }
      if(this.loop)this.play=(this.play+60/fs)%Math.max(1,this.count);
      if(mode==='field-granular'){
        this.spawn+=(6+105*this.motion+45*this.conc)*this.env/fs;
        if(this.spawn>=1){this.spawn-=1;let g=this.grains.find(v=>v.age>=v.len);if(g){let i=0,u=this.random();for(;i<N-1&&u>0;i++)u-=this.w[i]/Math.max(.001,this.env);g.age=0;g.len=Math.max(8,Math.floor(fs*(.035+.12*this.random())));g.ph=0;g.f=this.fr[i]*(1+this.random()*.5);g.pan=this.random()*2-1;}}
        for(const g of this.grains)if(g.age<g.len){const h=Math.sin(Math.PI*g.age++/g.len)**2;g.ph=(g.ph+TAU*g.f/fs)%TAU;const v=.11*h*(Math.sin(g.ph)+.35*Math.sin(2.013*g.ph));l+=v*(1-g.pan)*.5;r+=v*(1+g.pan)*.5;}
      }else for(let i=0;i<N;i++){
        const j=(i+1)%N,w=this.w[i],neighbor=this.w[j],f=this.fr[i],p=this.ph[i],pan=.8*pads[i][0];let v=0;
        if(mode==='field-choir'){
          this.ph[i]=(p+TAU*f*(1+.006*Math.sin(this.clock/fs*TAU*4+i))/fs)%TAU;
          const form=2+6*clamp(neighbor*3),a=Math.floor(form),b=form-a;
          v=w*(.45*Math.sin(this.ph[i])+.27*(1-b)*Math.sin(a*this.ph[i])+.27*b*Math.sin((a+1)*this.ph[i])+.12*Math.sin(3*this.ph[i]));
        }else if(mode==='spatial-resonator'){
          const decay=Math.exp(-1/(fs*(.12+1.3*neighbor))),ang=TAU*f/fs,re=this.a[i],im=this.b[i],couple=.00009*neighbor*this.a[j];
          this.a[i]=clamp(decay*(re*Math.cos(ang)-im*Math.sin(ang))+couple,-1,1);this.b[i]=clamp(decay*(re*Math.sin(ang)+im*Math.cos(ang)),-1,1);v=this.a[i]*.55;
        }else if(mode==='phase-field'){
          const k=35*neighbor+10*this.motion;this.ph[i]=(p+TAU*(f+k*Math.sin(this.ph[j]-p))/fs+TAU)%TAU;
          v=w*(Math.sin(this.ph[i]+2.1*neighbor*Math.sin(this.ph[j]))+.22*Math.sin(2*this.ph[i]));
        }else if(mode==='gesture-loom'){
          this.ph[i]=(p+TAU*f/fs)%TAU;v=w*Math.sin(this.ph[i]+.4*Math.sin(this.clock/fs*TAU*(.2+i*.09)));
        }else if(mode==='electrode-organism'){
          const drive=clamp(w*5+.15*this.e[j]);this.res[i]=clamp(this.res[i]+(.5*(1-this.res[i])-2.5*drive*this.res[i])/fs);
          this.e[i]+=this.alpha*(drive*this.res[i]-this.e[i]);this.ph[i]=(p+TAU*f*(1+.2*this.e[j])/fs)%TAU;
          v=.24*this.e[i]*(Math.sin(this.ph[i])+this.res[i]*Math.sin(2.01*this.ph[i]));
        }
        l+=v*(1-pan)*.5;r+=v*(1+pan)*.5;
      }
      this.clock++;this.out[0]=.32*Math.tanh(l);this.out[1]=.32*Math.tanh(r);return this.out;
    }
    process(left,right){if(left.length!==right.length||left.length>8192)throw Error('invalid block');for(let i=0;i<left.length;i++){const s=this.sample();left[i]=s[0];right[i]=s[1];}}
  }
  function gesture(t,kind='orbit'){if(t<.3||t>7.2)return [];const u=t-.3;if(kind==='dual')return [{x:.66*Math.cos(u*1.4),y:.35*Math.sin(u*1.4),z:.15,gain:.8},{x:.55*Math.cos(u*1.4+2.8),y:.35*Math.sin(u*1.4+2.8),z:.22,gain:.75}];return [{x:.64*Math.cos(u*1.6),y:.64*Math.sin(u*1.6),z:.12+.16*(1+Math.sin(u*2.1)),gain:1}];}
  return {modes,pads,field,rng,Controls,Synth,gesture};
}
globalThis.SpatialCapExpressive=makeCore();
