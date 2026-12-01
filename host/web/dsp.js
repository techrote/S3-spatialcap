/* Portable bounded browser DSP reference. No external dependencies. */
import {clamp} from './field.js';
const TAU = Math.PI * 2;
const SCALE = [0, 3, 5, 7, 10, 12, 15, 17, 19, 22, 24, 27, 29, 31];
export const MODES = ['vector-theremin', 'field-resonator', 'orbital-hand', 'spatial-swarm', 'gesture-memory', 'direct-electrode'];

export class FieldSynth {
  constructor(sampleRate = 48000) {
    if (!Number.isFinite(sampleRate) || sampleRate < 8000 || sampleRate > 192000) throw new Error('Unsupported sample rate');
    this.fs = sampleRate; this.mode = 'direct-electrode'; this.channels = 7;
    this.phase = new Float64Array(16); this.weights = new Float64Array(14); this.oldWeights = new Float64Array(14);
    this.target = new Float64Array([0, 60, .4, 0, 0, .4, 0]); this.smooth = this.target.slice();
    this.resRe = new Float64Array(14); this.resIm = new Float64Array(14); this.spareRe = new Float64Array(14); this.spareIm = new Float64Array(14);
    this.poleRe = new Float64Array(14); this.poleIm = new Float64Array(14); this.radius = Math.exp(-1 / (.45 * this.fs));
    this.orbitAngle = new Float64Array(8); this.orbitEnergy = new Float64Array(8); this.orbitSpeed = new Float64Array(8); this.orbitEnvelope = new Float64Array(8); this.orbitNotes = new Float64Array(8);
    this.swarmX = new Float64Array(8); this.swarmY = new Float64Array(8); this.swarmDX = new Float64Array(8); this.swarmDY = new Float64Array(8);
    this.memory = new Float64Array(512 * 7); this.tape = new Float64Array(512 * 7); this.memoryCount = 0; this.memoryHead = 0; this.tapeCount = 0; this.tapePosition = 0; this.recording = true;
    this.tapeT = new Float64Array(7); this.memoryMutation = .08; this.memoryAttraction = .3;
    this.sinceUpdate = 1e9; this.total = 0; this.spawn = 0; this.lastSpawn = -1e9; this.lastControl = null; this.active = false; this.randomState = 12345;
    this.alpha = 1 - Math.exp(-1 / (.012 * this.fs)); this.release = 1 - Math.exp(-1 / (.020 * this.fs));
    for (let i = 0; i < 14; i++) { const frequency = 130.81278265 * 2 ** (SCALE[i] / 12); this.poleRe[i] = this.radius * Math.cos(TAU * frequency / this.fs); this.poleIm[i] = this.radius * Math.sin(TAU * frequency / this.fs); }
    for (let i = 0; i < 8; i++) { this.orbitAngle[i] = i * TAU / 8; this.orbitSpeed[i] = .4 + i * .05; this.orbitNotes[i] = 48 + SCALE[i]; this.swarmX[i] = .6 * Math.cos(i * TAU / 8); this.swarmY[i] = .6 * Math.sin(i * TAU / 8); }
  }
  random() { let v = this.randomState; v ^= v << 13; v ^= v >>> 17; v ^= v << 5; this.randomState = v >>> 0; return this.randomState / 2147483648 - 1; }
  setMode(mode) { if (!MODES.includes(mode)) throw new Error('Unknown instrument'); if (mode !== this.mode) { this.panic(); this.mode = mode; } }
  control(c) {
    const p = c.proportions;
    if (!Array.isArray(p) || p.length < 1 || p.length > 14 || !p.every(v => Number.isFinite(v) && v >= 0) || !Number.isFinite(c.strength) || c.strength < 0) { this.panic(); return false; }
    const center = c.centroid ?? [0, 0, 0], velocity = c.velocity ?? [0, 0, 0];
    if (!Array.isArray(center) || center.length < 2 || !center.every(Number.isFinite) || !Array.isArray(velocity) || !velocity.every(Number.isFinite) || !Number.isFinite(c.t_us)) { this.panic(); return false; }
    for (const key of ['confidence', 'entropy', 'spread']) if (c[key] !== undefined && !Number.isFinite(c[key])) { this.panic(); return false; }
    if (c.stale) { this.lastControl = c.t_us; this.panic(); return true; }
    if (this.lastControl !== null && c.t_us < this.lastControl) this.panic();
    const dt = this.lastControl === null ? .016 : clamp((c.t_us - this.lastControl) / 1e6, 0, .1);
    const oldLevel = this.target[0], wasActive = this.active;
    this.active = c.active !== false && !c.stale; this.channels = p.length;
    const sum = p.reduce((a, b) => a + b, 0);
    this.oldWeights.set(this.weights); this.weights.fill(0);
    for (let i = 0; i < p.length; i++) this.weights[i] = sum ? p[i] / sum : 0;
    this.target[0] = this.active ? 1 - Math.exp(-c.strength / 1000) : 0;
    this.target[1] = 60 + 24 * clamp(center[0] / 100, -1, 1);
    this.target[2] = clamp(.25 + center[1] / 250 + .35 * (c.entropy ?? 0));
    this.target[3] = Math.sin(Math.atan2(center[1], center[0])) * .7;
    this.target[4] = clamp(Math.hypot(...velocity) / 500);
    this.target[5] = clamp((c.spread ?? 0) / 120); this.target[6] = 1 - clamp(c.confidence ?? 0);
    if (this.mode === 'field-resonator' && this.active) for (let i = 0; i < this.channels; i++) this.resRe[i] = clamp(this.resRe[i] + .8 * Math.max(0, this.weights[i] * this.target[0] - this.oldWeights[i] * oldLevel), -4, 4);
    if (this.mode === 'orbital-hand' && this.active && (!wasActive || this.target[4] > .08) && this.total - this.lastSpawn > .16 * this.fs) {
      const i = this.spawn++ % 8; this.orbitEnergy[i] = this.target[0]; this.orbitSpeed[i] = .25 + 1.5 * this.target[4] + .7 * this.target[5];
      this.orbitAngle[i] = (Math.atan2(center[1], center[0]) + TAU) % TAU; this.orbitEnvelope[i] = this.target[0] * .4;
      let dominant = 0; for (let j = 1; j < this.channels; j++) if (this.weights[j] > this.weights[dominant]) dominant = j;
      this.orbitNotes[i] = 48 + SCALE[dominant]; this.lastSpawn = this.total;
    }
    if (this.mode === 'spatial-swarm') {
      const tx = clamp(center[0] / 120, -1, 1), ty = clamp(center[1] / 120, -1, 1);
      for (let i = 0; i < 8; i++) {
        let rx = 0, ry = 0;
        for (let j = 0; j < 8; j++) if (j !== i) { const dx = this.swarmX[i] - this.swarmX[j], dy = this.swarmY[i] - this.swarmY[j], d = .04 + dx * dx + dy * dy; rx += dx / d; ry += dy / d; }
        this.swarmDX[i] = clamp(this.swarmDX[i] * Math.exp(-dt * 2) + dt * ((tx - this.swarmX[i]) * (.5 + this.target[0]) + .035 * rx), -1, 1);
        this.swarmDY[i] = clamp(this.swarmDY[i] * Math.exp(-dt * 2) + dt * ((ty - this.swarmY[i]) * (.5 + this.target[0]) + .035 * ry), -1, 1);
      }
      for (let i = 0; i < 8; i++) { this.swarmX[i] = clamp(this.swarmX[i] + dt * this.swarmDX[i], -1.5, 1.5); this.swarmY[i] = clamp(this.swarmY[i] + dt * this.swarmDY[i], -1.5, 1.5); }
    }
    if (this.mode === 'gesture-memory') {
      if (this.recording && this.active) { this.memory.set(this.target, this.memoryHead * 7); this.memoryHead = (this.memoryHead + 1) % 512; this.memoryCount = Math.min(512, this.memoryCount + 1); }
      if (wasActive && !this.active && !this.tapeCount && this.memoryCount > 1) this.memoryAction('play');
    }
    this.lastControl = c.t_us; this.sinceUpdate = 0; return true;
  }
  memoryAction(action) {
    if (action === 'clear') { this.memoryCount = this.tapeCount = this.memoryHead = 0; this.recording = true; }
    else if (action === 'record') { this.memoryCount = this.memoryHead = 0; this.recording = true; }
    else if (action === 'play' || action === 'layer') {
      for (let i = 0; i < this.memoryCount; i++) { const index = (this.memoryHead - this.memoryCount + i + 512) % 512; for (let k = 0; k < 7; k++) this.tape[i * 7 + k] = this.memory[index * 7 + k]; }
      this.tapeCount = this.memoryCount; this.tapePosition = 0; this.recording = action === 'layer';
    } else throw new Error('Unknown memory action');
  }
  panic() { this.target[0] = 0; this.weights.fill(0); this.resRe.fill(0); this.resIm.fill(0); this.orbitEnergy.fill(0); this.orbitEnvelope.fill(0); this.tapeCount = 0; this.sinceUpdate = 1e9; this.active = false; }
  oscillator(index, frequency, modulation = 0) { this.phase[index] = (this.phase[index] + TAU * clamp(frequency, 15, this.fs * .2) / this.fs) % TAU; return Math.sin(this.phase[index] + modulation); }
  process(left, right) {
    if (left.length !== right.length || left.length > 8192) throw new Error('Audio block exceeds bounds');
    for (let sample = 0; sample < left.length; sample++) {
      const stale = this.sinceUpdate >= this.fs * .25;
      let target = this.target;
      if (this.mode === 'gesture-memory' && this.tapeCount > 1 && !stale) {
        this.tapePosition = (this.tapePosition + 60 / this.fs) % this.tapeCount;
        const i = Math.floor(this.tapePosition), next = (i + 1) % this.tapeCount, f = this.tapePosition - i;
        const live = this.target[0] > .01 ? this.memoryAttraction : 0;
        for (let k = 0; k < 7; k++) this.tapeT[k] = (this.tape[i * 7 + k] * (1 - f) + this.tape[next * 7 + k] * f) * (1 - live) + this.target[k] * live;
        this.tapeT[1] += this.memoryMutation * 12 * Math.sin(this.tapePosition / this.tapeCount * TAU); target = this.tapeT;
      }
      for (let k = 1; k < 7; k++) this.smooth[k] += this.alpha * (target[k] - this.smooth[k]);
      let wanted = stale ? 0 : target[0];
      if (!stale && this.mode === 'orbital-hand') for (let i = 0; i < 8; i++) wanted = Math.max(wanted, this.orbitEnergy[i] * .65);
      if (!stale && this.mode === 'field-resonator') for (let i = 0; i < this.channels; i++) wanted = Math.max(wanted, Math.min(.5, Math.hypot(this.resRe[i], this.resIm[i])));
      this.smooth[0] += (wanted < this.smooth[0] ? this.release : this.alpha) * (wanted - this.smooth[0]);
      const [level, note, timbre, pan, motion, spread, uncertainty] = this.smooth;
      let l = 0, r = 0;
      if (this.mode === 'vector-theremin') {
        const f = 440 * 2 ** ((note - 69) / 12);
        const tone = (this.oscillator(0, f) + .32 * timbre * this.oscillator(1, 2 * f, motion * .5 * Math.sin(this.phase[0])) + .18 * spread * this.oscillator(2, 3 * f)) / 1.5 + this.random() * uncertainty * .035;
        l = tone * Math.sqrt((1 - pan) / 2); r = tone * Math.sqrt((1 + pan) / 2);
      } else if (this.mode === 'direct-electrode') {
        for (let i = 0; i < this.channels; i++) {
          const neighbor = (i + 1) % this.channels, tone = this.oscillator(i, 130.81278265 * 2 ** (SCALE[i] / 12), .18 * this.weights[neighbor] * Math.sin(this.phase[neighbor]));
          const amp = Math.sqrt(this.weights[i] / this.channels), position = this.channels > 1 ? -.8 + 1.6 * i / (this.channels - 1) : 0;
          l += tone * amp * Math.sqrt((1 - position) / 2); r += tone * amp * Math.sqrt((1 + position) / 2);
        }
      } else if (this.mode === 'field-resonator') {
        const noise = this.random(), coupling = (1 - this.radius) * .04;
        for (let i = 0; i < this.channels; i++) {
          const previous = (i + this.channels - 1) % this.channels, next = (i + 1) % this.channels;
          this.spareRe[i] = this.poleRe[i] * this.resRe[i] - this.poleIm[i] * this.resIm[i] + coupling * (this.resRe[previous] + this.resRe[next]) + (1 - this.radius) * this.weights[i] * level * noise * 3;
          this.spareIm[i] = this.poleIm[i] * this.resRe[i] + this.poleRe[i] * this.resIm[i] + coupling * (this.resIm[previous] + this.resIm[next]);
          const position = this.channels > 1 ? -.8 + 1.6 * i / (this.channels - 1) : 0;
          l += this.spareRe[i] * Math.sqrt((1 - position) / 2); r += this.spareRe[i] * Math.sqrt((1 + position) / 2);
        }
        this.resRe.set(this.spareRe); this.resIm.set(this.spareIm);
      } else if (this.mode === 'orbital-hand') {
        for (let i = 0; i < 8; i++) {
          const previous = this.orbitAngle[i]; this.orbitAngle[i] = (previous + TAU * this.orbitSpeed[i] / this.fs) % TAU;
          this.orbitEnergy[i] *= Math.exp(-1 / (4 * this.fs)); this.orbitEnvelope[i] *= Math.exp(-1 / (.13 * this.fs));
          if (this.orbitAngle[i] < previous) this.orbitEnvelope[i] += this.orbitEnergy[i];
          const tone = this.oscillator(i, 440 * 2 ** ((this.orbitNotes[i] - 69) / 12)), position = Math.sin(this.orbitAngle[i]) * .8;
          l += tone * this.orbitEnvelope[i] * Math.sqrt((1 - position) / 2) / 3; r += tone * this.orbitEnvelope[i] * Math.sqrt((1 + position) / 2) / 3;
        }
      } else if (this.mode === 'spatial-swarm') {
        for (let i = 0; i < 8; i++) {
          const tone = this.oscillator(i, 110 * 2 ** ((SCALE[i] + this.swarmY[i] * 5) / 12), .15 * motion * Math.sin(this.phase[(i + 1) % 8])), position = clamp(this.swarmX[i] * .6, -.9, .9);
          l += tone * Math.sqrt((1 - position) / 2) / 5; r += tone * Math.sqrt((1 + position) / 2) / 5;
        }
      } else {
        const frequency = 440 * 2 ** ((note - 69) / 12);
        for (let i = 0; i < 3; i++) { const ratio = i === 0 ? 1 : i === 1 ? 1.501 : 2.003;
          const tone = this.oscillator(i, frequency * ratio, .15 * timbre * Math.sin(this.phase[(i + 1) % 3])), position = clamp(pan + (i - 1) * .25, -.9, .9);
          l += tone * Math.sqrt((1 - position) / 2) / 2.5; r += tone * Math.sqrt((1 + position) / 2) / 2.5;
        }
      }
      left[sample] = .65 * Math.tanh(l * level * .8); right[sample] = .65 * Math.tanh(r * level * .8);
      this.sinceUpdate++; this.total++;
    }
  }
}
