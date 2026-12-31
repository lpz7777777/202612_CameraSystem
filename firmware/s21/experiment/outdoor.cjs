// SPDX-License-Identifier: GPL-2.0-or-later
// Compare the original unscaled film-lab renderer and both C kernels.
// Input coordinates, scan order, texture seed and default recipe are shared.
'use strict';
const fs=require('fs'),path=require('path'),assert=require('node:assert/strict');
const {recipes,defaults}=require('../../../design/film-lab/recipes.js');
const engine=require('../../../design/film-lab/engine.js')();
const dir=process.argv[2],w=5184,h=3456,count=w*h;
const read=file=>{
  const data=fs.readFileSync(file);
  assert.equal(data.length,count*3);
  return data;
};
const get=file=>read(path.join(dir,file));
const bytes=new Uint8ClampedArray(count*4);
{
  const source=get('s21-input.rgb');
  for(let i=0,j=0;i<source.length;i+=3,j+=4){
    bytes[j]=source[i];bytes[j+1]=source[i+1];bytes[j+2]=source[i+2];bytes[j+3]=255;
  }
}
const prepared=engine.prepare(bytes,w,h);
function stats(data,ref){
  let n=0,square=0;
  const hist=new Uint32Array(256);
  for(let i=0,j=0;i<data.length;i+=3,j+=4){
    for(let c=0;c<3;c++){
      const diff=Math.abs(data[i+c]-ref[j+c]);
      n+=diff;square+=diff*diff;hist[diff]++;
    }
  }
  function quantile(p){
    let sum=0;
    for(let k=0;k<256;k++)if((sum+=hist[k])>=data.length*p)return k;
  }
  return {mae:n/data.length,rmse:Math.sqrt(square/data.length),
          p95:quantile(.95),p99:quantile(.99),maximum:quantile(1)};
}
function pair(texture){
  const settings=defaults(5);
  settings.texture=texture;
  const ref=engine.render(prepared,recipes[5],settings);
  return {s20:stats(texture?read(process.argv[3]):get('s20-tint.rgb'),ref),
          s21:stats(get(texture?'s21-camera.rgb':'s21-tint.rgb'),ref)};
}
console.log(JSON.stringify({with_texture:pair(true),color_only:pair(false)}));
