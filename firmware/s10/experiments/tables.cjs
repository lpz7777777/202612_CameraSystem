'use strict';
// stdout is binary. Order matches recipes.js and the 1-based film menu.
const {recipes, defaults} = require('../../../design/film-lab/recipes.js');
const {tone} = require('../../../design/film-lab/engine.js')();
if (recipes.length !== 10) throw Error('expected ten stocks');
function smooth(x) {
  x = Math.max(0, Math.min(1, x));
  return x * x * (3 - 2 * x);
}
function tint(hex) {
  const channels = [1,3,5].map(i => parseInt(hex.slice(i, i+2), 16));
  const [r,g,b] = channels;
  const grey = .2126*r + .7152*g + .0722*b;
  return channels.map(c => c - grey);
}
for (const [i, p] of recipes.entries()) {
  const s = defaults(i), curve = tone(p, s);
  const lo = tint(s.low), hi = tint(s.high);
  const table = Buffer.alloc(769);
  for (let y = 0; y < 256; y++) {
    const Y = curve(y / 255);
    table.writeUInt8(Math.round(255 * Y), y);
    if (p.mono) continue;
    // Reuse the lab's shadow/highlight masks on the mapped density.
    const sh = s.shadows*.0046*(1 - smooth((Y-.06)/.56))*smooth(Y/.19);
    const hl = s.highlights*.0046*smooth((Y-.34)/.54)*(.95 - .82*smooth((Y-.85)/.15));
    const [r,g,b] = lo.map((c,k) => c*sh + hi[k]*hl);
    // ML imgconv.c rgb2yuv422_rec709 coefficients for chroma only.
    table.writeInt8(Math.round((-117*r - 394*g + 512*b) / 1024), 256+y);
    table.writeInt8(Math.round((512*r - 465*g - 46*b) / 1024), 512+y);
  }
  table.writeUInt8(p.mono ? 0 : Math.round(128*s.saturation/100), 768);
  process.stdout.write(table);
}
