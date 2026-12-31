'use strict';
const assert=require('node:assert/strict');
const e=require('./engine.js')(),{recipes,defaults}=require('./recipes.js');
const digest=x=>require('node:crypto').createHash('sha256').update(x).digest('hex');
const W=112,H=63,src=new Uint8ClampedArray(W*H*4);
for(let i=0;i<W*H;i++){
 const px=i%W,py=Math.floor(i/W);
 src.set([Math.round(px/(W-1)*255),Math.round(py/(H-1)*255),((px*31+py*7)&255),255],i*4);
}
const prepared=e.prepare(src,W,H),luts=new Set(),renders=new Set();
for(let [i,p] of recipes.entries()){
 const s=defaults(i);
 assert.deepEqual(e.render(prepared,p,{...s,strength:0}),src,'zero strength must be bit-exact');
 assert.deepEqual(e.render(prepared,p,{...s,tone:false,color:false,texture:false}),src);
 const lut=e.makeLUT(p,s),raw=e.render(prepared,p,s);
 assert.equal(lut.length,33**3*3);assert(lut.every(x=>x>=0&&x<=1));
 luts.add(digest(lut));renders.add(digest(raw));
 assert.deepEqual(raw,e.render(prepared,p,s),'grain must be stable on redraw');
 assert.deepEqual(lut,e.makeLUT(p,{...s,grain:100,halo:0,sharp:0}),'texture must not leak into a cube');
 for(const field of ['grain','halo','sharp']){
   assert.notEqual(digest(raw),digest(e.render(prepared,p,{...s,[field]:100})),field+' ignored');
 }
 const fn=e.tone(p,s);
 for(let j=0;j<256;j++) assert(fn(j/256)<=fn((j+1)/256)+1e-10);
 if(p.mono)for(let j=0;j<src.length;j+=4) assert(raw[j]===raw[j+1]&&raw[j]===raw[j+2]);
}
assert.equal(luts.size,10);
assert.equal(renders.size,10);
const identity=e.cubeText(recipes[0],{...defaults(0),strength:0},'identity');
const rows=identity.trim().split('\n').slice(6).map(line=>line.split(' ').map(Number));
assert.equal(rows.length,33**3);
for(let i=0;i<rows.length;i++){
 [i%33,Math.floor(i/33)%33,Math.floor(i/1089)].forEach((n,c)=>assert(Math.abs(rows[i][c]-n/32)<1e-6));
}
const impulse=src.fill(0);
for(let i=3;i<src.length;i+=4)src[i]=255;
const point=(31*W+55)*4;
impulse.set([255,255,255,255],point);
const spread=e.render(e.prepare(impulse,W,H),recipes[8],{...defaults(8),tone:false,color:false,sharp:0,grain:0,halo:100});
assert(spread[point+4]>spread[point+5]&&spread[point+5]>spread[point+6]);
assert.equal(spread[point+4],spread[point+4*W]);
assert.equal(spread[point+4],spread[point-4]);
assert.equal(spread[0],0);
console.log('PASS ten unique LUTs, output, identity, grayscale, halo, grain, sharpening, monotonic curves and .cube R-fastest order');
