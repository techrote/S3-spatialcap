import {FieldSynth} from './dsp.js';
class SpatialCapProcessor extends AudioWorkletProcessor {
  constructor() {
    super(); this.synth = new FieldSynth(sampleRate);
    this.port.onmessage = event => {
      const message = event.data;
      try {
        if (message.type === 'control') this.synth.control(message.control);
        else if (message.type === 'mode') this.synth.setMode(message.mode);
        else if (message.type === 'panic') this.synth.panic();
        else if (message.type === 'memory') this.synth.memoryAction(message.action);
      } catch { this.synth.panic(); }
    };
  }
  process(inputs, outputs) {
    const out = outputs[0];
    if (out?.length >= 2) this.synth.process(out[0], out[1]);
    return true;
  }
}
registerProcessor('spatialcap', SpatialCapProcessor);
