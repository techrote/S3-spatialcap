import './core.js';
const {Synth,modes,mappings}=globalThis.SpatialCapExpressive;
class ExpressiveProcessor extends AudioWorkletProcessor{
  constructor(){
    super();this.synth=new Synth(sampleRate,modes[0],20261202);this.mode=modes[0];this.mapping='vector';this.shape=.5;this.blocks=0;
    this.port.onmessage=e=>{
      try{
        const m=e.data;
        if(m.type==='configure'){
          if(!modes.includes(m.mode)||!mappings.includes(m.mapping)||!Number.isFinite(m.shape)||m.shape<0||m.shape>1)throw Error('configuration');
          if(m.mode!==this.mode||m.mapping!==this.mapping){this.synth=new Synth(sampleRate,m.mode,20261202);this.mode=m.mode;this.mapping=m.mapping;}
          this.synth.shape=m.shape;this.shape=m.shape;
        }else if(m.type==='frame')this.synth.control(m.frame,this.mapping);
        else if(m.type==='panic')this.synth.panic();
        else if(m.type==='memory')this.synth.memory(m.action);
      }catch{this.synth.panic();}
    };
  }
  process(inputs,outputs){
    const out=outputs[0];if(out?.length>=2){this.synth.process(out[0],out[1]);if(++this.blocks%16===0){let peak=0;for(let i=0;i<out[0].length;i++)peak=Math.max(peak,Math.abs(out[0][i]),Math.abs(out[1][i]));this.port.postMessage({type:'meter',peak});}}
    return true;
  }
}
registerProcessor('spatialcap-expressive',ExpressiveProcessor);
