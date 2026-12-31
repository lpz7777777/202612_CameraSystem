/* SPDX-License-Identifier: GPL-2.0-or-later */
'use strict';
// Replay the same bytes in the desktop engine. RGB888 in, RGB888 out.
const fs=require('node:fs'), assert=require('node:assert/strict');
const {recipes,defaults}=require('../../../design/film-lab/recipes.js');
const {prepare,render}=require('../../../design/film-lab/engine.js')();
const [w,h,mode,...ids]=process.argv.slice(2).map(Number);
const rgb=fs.readFileSync(0), n=w*h;
assert.equal(rgb.length,n*3);
const rgba=new Uint8ClampedArray(n*4).fill(255);
for (let i=0;i<n;i++) for (let c=0;c<3;c++) rgba[4*i+c]=rgb[3*i+c];
const src=prepare(rgba,w,h);
for (const id of ids){
  const s=defaults(id-1);
  if (!mode) s.texture=false;
  const out=render(src,recipes[id-1],s);
  for (let i=0;i<n;i++) for (let c=0;c<3;c++) rgb[3*i+c]=out[4*i+c];
  process.stdout.write(Buffer.from(rgb));
}
