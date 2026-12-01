/* Bounded illustrative response model. No measured transfer function. */
export const MAX_CHANNELS = 14;
export const clamp = (v, low = 0, high = 1) => Math.min(high, Math.max(low, v));
export const GEOMETRIES = {
  'FIELD-1': [[0, 0, 0]],
  'FIELD-7': [[0, 0, 0], ...Array.from({length: 6}, (_, i) => [70 * Math.cos(i * Math.PI / 3), 70 * Math.sin(i * Math.PI / 3), 0])],
  'LINE-7': Array.from({length: 7}, (_, i) => [(i - 3) * 30, 0, 0]),
  'FIELD-3D': [[-70, -70, 0], [70, -70, 0], [70, 70, 0], [-70, 70, 0], [-70, -70, 80], [70, -70, 80], [70, 70, 80], [-70, 70, 80]],
  'FIELD-DUAL': [-100, 100].flatMap(x => [[x, 0, 0], [x - 32, -32, 0], [x + 32, -32, 0], [x + 32, 32, 0], [x - 32, 32, 0]]),
  'FIELD-13': [...Array.from({length: 12}, (_, i) => [(i % 4 - 1.5) * 55, (Math.floor(i / 4) - 1) * 55, 0]), [0, 0, -30]],
};
export class SyntheticField {
  constructor(seed = 17) { this.state = seed >>> 0 || 1; }
  random() { let x = this.state; x ^= x << 13; x ^= x >>> 17; x ^= x << 5; this.state = x >>> 0; return this.state / 4294967296; }
  frame(positions, hands, t_us, seq, options = {}) {
    const noise = options.noise ?? 1.5, coupling = options.coupling ?? 0.08;
    const drift = (options.drift ?? 0.15) * t_us / 1e6;
    const ideal = positions.map(p => hands.reduce((sum, h) => {
      const distance2 = p.reduce((v, coordinate, k) => v + (coordinate - h[k]) ** 2, 0);
      return sum + 900 / (1 + distance2 / 2500) ** 1.25;
    }, 0));
    const common = this.random() * 2 - 1;
    const average = ideal.reduce((a, b) => a + b, 0) / positions.length;
    return {version: '0.1', seq, t_us, raw: ideal.map((s, i) => Math.round(clamp(10000 + drift * (1 + i * 0.03) +
      (1 - coupling) * s + coupling * average + noise * (this.random() * 2 - 1 + 0.3 * common), 0, 4294967295))),
      valid: positions.map(() => true), dropped_total: 0, scan_span_us: 0};
  }
}
export function features(frame, positions, baseline, channels = []) {
  const calibrated = Array.isArray(baseline) && baseline.length === frame.raw.length;
  const signal = frame.raw.map((raw, i) => calibrated && frame.valid[i] ? Math.max(0,
    (raw - baseline[i]) * (channels[i]?.polarity ?? 1) * (channels[i]?.gain ?? 1)) : 0);
  const strength = signal.reduce((a, b) => a + b, 0);
  const proportions = signal.map(v => strength > 0 ? v / strength : 0);
  const valid_fraction = frame.valid.filter(Boolean).length / frame.valid.length;
  const active = calibrated && strength > 12 * Math.sqrt(frame.raw.length) && valid_fraction > 0.5;
  const centroid = active ? [0, 1, 2].map(k => proportions.reduce((a, p, i) => a + p * positions[i][k], 0)) : null;
  const variance = centroid ? proportions.reduce((a, p, i) => a + p * positions[i].reduce((d, v, k) => d + (v - centroid[k]) ** 2, 0), 0) : 0;
  const entropy = proportions.length > 1 ? -proportions.reduce((a, p) => a + (p > 0 ? p * Math.log(p) : 0), 0) / Math.log(proportions.length) : 0;
  const confidence = active ? valid_fraction * (1 - Math.exp(-strength / 250)) * 0.82 : 0;
  return {t_us: frame.t_us, signal, proportions, strength, centroid, spread: Math.sqrt(variance), entropy,
    dominance: Math.max(...proportions), valid_fraction, active, confidence, calibrated, velocity: [0, 0, 0], gesture: active ? 'hold' : 'idle'};
}
export class Motion {
  constructor() { this.last = null; this.turn = []; }
  update(control) {
    if (!control.active || !this.last?.active || control.t_us <= this.last.t_us || control.t_us - this.last.t_us > 250000) {
      control.velocity = [0, 0, 0];
      this.turn = []; this.last = structuredClone(control); return control;
    }
    const dt = (control.t_us - this.last.t_us) / 1e6;
    control.velocity = control.centroid.map((v, i) => (v - this.last.centroid[i]) / dt);
    const speed = Math.hypot(...control.velocity), strengthRate = (control.strength - this.last.strength) / dt;
    let angle = Math.atan2(control.centroid[1], control.centroid[0]) - Math.atan2(this.last.centroid[1], this.last.centroid[0]);
    angle = Math.atan2(Math.sin(angle), Math.cos(angle));
    this.turn.push([control.t_us, angle]);
    this.turn = this.turn.filter(v => control.t_us - v[0] < 2500000).slice(-150);
    const rotation = this.turn.reduce((sum, value) => sum + value[1], 0);
    control.gesture = speed < 4 ? (strengthRate > 150 ? 'approach' : strengthRate < -150 ? 'retreat' : 'hold') : Math.abs(rotation) > 3 ? 'orbit' : speed > 100 ? 'fast motion' : 'sweep';
    this.last = structuredClone(control); return control;
  }
}

// Reject duplicates before parsing can silently discard them.
export function strictJSON(text, maxBytes = 16384) {
  if (new TextEncoder().encode(text).length > maxBytes) throw new Error('JSON exceeds its size bound');
  let index = 0;
  const whitespace = () => { while (index < text.length && /[\t\r\n ]/.test(text[index])) index++; };
  function string() {
    const start = index++;
    while (index < text.length) {
      if (text[index] === '\\') { index += 2; continue; }
      if (text[index++] === '"') return JSON.parse(text.slice(start, index));
    }
    throw new Error('Unterminated JSON string');
  }
  function value(depth = 0) {
    if (depth > 32) throw new Error('JSON nesting limit exceeded');
    whitespace();
    if (text[index] === '"') return string();
    if (text[index] === '{') {
      index++; whitespace(); const result = Object.create(null), keys = new Set();
      if (text[index] === '}') { index++; return result; }
      while (index < text.length) {
        whitespace(); if (text[index] !== '"') throw new Error('Expected object key');
        const key = string(); if (keys.has(key)) throw new Error(`Duplicate JSON key: ${key}`); keys.add(key);
        whitespace(); if (text[index++] !== ':') throw new Error('Expected colon');
        result[key] = value(depth + 1); whitespace(); const end = text[index++];
        if (end === '}') return result;
        if (end !== ',') throw new Error('Expected comma or object end');
      }
      throw new Error('Unterminated object');
    }
    if (text[index] === '[') {
      index++; whitespace(); const result = [];
      if (text[index] === ']') { index++; return result; }
      while (index < text.length) {
        if (result.length >= 200000) throw new Error('Array bound exceeded');
        result.push(value(depth + 1)); whitespace(); const end = text[index++];
        if (end === ']') return result;
        if (end !== ',') throw new Error('Expected comma or array end');
      }
      throw new Error('Unterminated array');
    }
    for (const [literal, result] of [['true', true], ['false', false], ['null', null]]) {
      if (text.slice(index, index + literal.length) === literal) { index += literal.length; return result; }
    }
    const number = text.slice(index).match(/^-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?/);
    if (!number) throw new Error('Invalid JSON value');
    index += number[0].length; const result = Number(number[0]);
    if (!Number.isFinite(result)) throw new Error('Nonfinite JSON number');
    return result;
  }
  const result = value(); whitespace();
  if (index !== text.length) throw new Error('Trailing JSON content');
  return result;
}

const integer = (v, maximum = Number.MAX_SAFE_INTEGER) => Number.isSafeInteger(v) && v >= 0 && v <= maximum;
export function validateReplay(manifest, rawText) {
  if (!manifest || manifest.version !== '0.2' || !['synthetic', 'physical', 'replay'].includes(manifest.evidence_class)) throw new Error('Expected v0.2 manifest with evidence class');
  if (manifest.evidence_class === 'replay' && !manifest.source) throw new Error('Replay needs source provenance');
  if (typeof manifest.session_id !== 'string' || manifest.session_id.length < 1 || manifest.session_id.length > 128) throw new Error('Invalid session ID');
  if (typeof manifest.firmware?.git_sha !== 'string') throw new Error('Firmware identity missing');
  if (manifest.acquisition?.raw_units !== 'counts' || manifest.acquisition?.timebase !== 'device_monotonic_us') throw new Error('Unsupported units or timebase');
  if (!/^[a-f0-9]{64}$/.test(manifest.raw_sha256 ?? '')) throw new Error('SHA256 missing or malformed');
  if (typeof manifest.raw_file !== 'string' || !manifest.raw_file || /[\\/]/.test(manifest.raw_file) || ['.', '..'].includes(manifest.raw_file)) throw new Error('raw_file must be sibling filename');
  if (!integer(manifest.frame_count, 100000)) throw new Error('Frame count exceeds 100,000');
  const channels = manifest.channels, electrodes = manifest.geometry?.electrodes;
  if (!Array.isArray(channels) || channels.length < 1 || channels.length > 14 || !Array.isArray(electrodes) || electrodes.length !== channels.length || manifest.geometry.units !== 'mm') throw new Error('Invalid geometry/channel count');
  const ids = new Set();
  channels.forEach((channel, i) => {
    if (typeof channel.id !== 'string' || ids.has(channel.id) || channel.id !== electrodes[i]?.id) throw new Error('Channel IDs must be unique and ordered');
    ids.add(channel.id);
    if (![1, -1].includes(channel.polarity ?? 1) || !Number.isFinite(channel.gain ?? 1) || (channel.gain ?? 1) <= 0) throw new Error('Invalid polarity or gain');
    if (!Array.isArray(electrodes[i].position_mm) || electrodes[i].position_mm.length !== 3 || !electrodes[i].position_mm.every(Number.isFinite)) throw new Error('Invalid electrode position');
  });
  const baseline = manifest.calibration?.baseline;
  if (baseline !== undefined && (!Array.isArray(baseline) || baseline.length !== channels.length || !baseline.every(v => Number.isFinite(v) && v >= 0))) throw new Error('Invalid calibration baseline');
  if (!rawText.endsWith('\n')) throw new Error('Raw stream must terminate with newline');
  const lines = rawText.slice(0, -1).split('\n');
  if (lines.length !== manifest.frame_count || lines.length > 100000 || lines.length === 0) throw new Error('Frame count differs from manifest');
  const allowed = ['version', 'seq', 't_us', 'raw', 'valid', 'dropped_total', 'scan_span_us'];
  let previous = null, gaps = 0;
  const frames = lines.map((line, i) => {
    const f = strictJSON(line);
    if (!f || f.version !== '0.1' || Object.keys(f).some(k => !allowed.includes(k)) || !integer(f.seq) || !integer(f.t_us) || !integer(f.dropped_total)) throw new Error(`Invalid frame ${i + 1}`);
    if (f.scan_span_us !== undefined && !integer(f.scan_span_us)) throw new Error('Invalid scan span');
    if (!Array.isArray(f.raw) || f.raw.length !== channels.length || !f.raw.every(v => integer(v, 4294967295)) || !Array.isArray(f.valid) || f.valid.length !== channels.length || !f.valid.every(v => typeof v === 'boolean')) throw new Error(`Invalid vector at frame ${i + 1}`);
    if (previous && (f.seq <= previous.seq || f.t_us <= previous.t_us || f.dropped_total < previous.dropped_total)) throw new Error(`Sequence/time/drop regression at frame ${i + 1}`);
    if (previous) gaps += f.seq - previous.seq - 1;
    previous = f; return f;
  });
  return {frames, positions: electrodes.map(e => e.position_mm.slice()), baseline: baseline?.slice() ?? null, gaps};
}
export async function sha256(data) {
  if (!globalThis.crypto?.subtle) throw new Error('SHA256 verification requires localhost or HTTPS');
  const bytes = typeof data === 'string' ? new TextEncoder().encode(data) : data;
  const digest = await crypto.subtle.digest('SHA-256', bytes);
  return Array.from(new Uint8Array(digest), v => v.toString(16).padStart(2, '0')).join('');
}
