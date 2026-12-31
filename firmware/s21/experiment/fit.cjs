// SPDX-License-Identifier: GPL-2.0-or-later
// Offline calibration. The S11 BINs, S15 kernel and film-lab stay untouched.
'use strict';
const fs=require('fs'),path=require('path'),assert=require('node:assert/strict');
const root=path.resolve(__dirname,'../../..');
const {recipes,defaults}=require(path.join(root,'design/film-lab/recipes.js'));
const engine=require(path.join(root,'design/film-lab/engine.js'))();
const tile=65536*4, N=256**3, stride=[1,33,1089];
const bytes=new Uint8ClampedArray(tile*4), neutral=new Uint8Array(tile);
const truth=new Uint8Array(N*3);
const adjusted=x=>x-(x>>8);
function quant(x){return Math.max(0,Math.min(255,(x+128)>>8))}
const freq=new Uint32Array(N);
if(process.argv.includes('--photos')){
  const {execFileSync}=require('node:child_process');
  for(const n of [3100,3101,3102]){
    const file=path.join(root,'private/organization/s20-inspect/card/ML/FILM/BACKUP/100CANON','IMG_'+n+'.JPG');
    const js='from PIL import Image;import sys;sys.stdout.buffer.write(Image.open(sys.argv[1]).convert("RGB").tobytes())';
    const filename=execFileSync('wslpath',['-w',file],{encoding:'utf8'}).trim();
    const data=execFileSync('python.exe',['-B','-c',js,filename],{maxBuffer:60e6});
    assert.equal(data.length,5184*3456*3);
    for(let i=0;i<data.length;i+=3)freq[data[i]+256*data[i+1]+65536*data[i+2]]++;
  }
}
function run(id){
  const file=path.join(root,'firmware/s11/color/pack',String(id).padStart(2,'0')+'.BIN');
  const buf=fs.readFileSync(file),lut=new Uint16Array(buf.buffer,buf.byteOffset+64,35937*3);
  const s=defaults(id-1), mono=!!recipes[id-1].mono;
  s.texture=false;
  const base=new Int32Array(256),grey=new Int32Array(256),offs=new Int32Array(256);
  for(let i=0;i<256;i++){
    base[i]=(i+4)>>3;
    offs[i]=Math.trunc((i*256-base[i]*2040)*s.saturation/100);
    const n=3369*(i>>3),t=(i&7)*32+(i>>3);
    grey[i]=adjusted(Math.round((lut[n]*(255-t)+lut[n+3369]*t)/255));
  }
  const cross=new Float64Array(99),square=new Float64Array(99);
  const sum=new Float64Array(lut.length),num=new Uint32Array(lut.length);
  for(let start=0;start<N;start+=tile){
    for(let q=0;q<tile;q++){
      bytes[4*q]=q&255; bytes[4*q+1]=q>>8&255;
      bytes[4*q+2]=(start+q)>>16; bytes[4*q+3]=255;
    }
    const web=engine.render({bytes,edge:neutral,light:neutral,grain:neutral},recipes[id-1],s);
    for(let q=0;q<tile;q++){
      const off=3*(base[bytes[q*4]]+33*base[bytes[q*4+1]]+1089*base[bytes[q*4+2]]);
      for(let c=0;c<3;c++){
        const want=web[4*q+c], val=lut[off+c], input=bytes[q*4+c];
        truth[3*(start+q)+c]=want;
        if(!val||val===65535||mono) continue;
        const error=want*256-adjusted(val), index=33*c+base[input];
        const delta=input*256-base[input]*2040;
        cross[index]+=error*delta;
        square[index]+=delta*delta;
        sum[off+c]+=error-offs[input]; num[off+c]++;
      }
    }
  }
  const slope=Array.from(cross,(x,i)=>square[i]?Math.max(0,Math.min(255,Math.round(128*x/square[i]))):128);
  const correction=Int32Array.from(sum,(x,i)=>num[i]?Math.round(x/num[i]):0);
  const delta=new Int32Array(768);
  for(let i=0;i<768;i++){
    let a=i&255, n=base[a];
    delta[i]=((a*256-n*2040)*slope[n+33*(i>>8)]+64)>>7;
  }
  const dense=new Int32Array(1278);
  for(let i=0;i<1278;i++){
    const u=Math.max(0,64*i-144);
    const n=Math.min(31,Math.floor(u/2550))*3369,t=u%2550;
    dense[i]=adjusted(Math.round((lut[n]*(2550-t)+lut[n+3369]*t)/2550));
  }
  const photos=[0,0,0];
  const hist=Array.from({length:3},()=>new Uint32Array(256));
  for(let i=0;i<N;i++){
    const r=i&255,g=i>>8&255,b=i>>16;
    if(mono){
      const z=r*3+g*6+b, want=truth[3*i];
      if(freq[i]){
        photos[0]+=3*freq[i]*Math.abs(quant(grey[Math.floor((z+5)/10)])-want);
        photos[1]+=3*freq[i]*Math.abs(quant(dense[(z+5)>>1])-want);
        photos[2]=photos[0];
      }
      hist[0][Math.abs(quant(grey[Math.floor((z+5)/10)])-want)]+=3;
      hist[1][Math.abs(quant(dense[(z+5)>>1])-want)]+=3;
      hist[2][Math.abs(quant(grey[Math.floor((z+5)/10)])-want)]+=3;
    } else {
      const pos=3*(base[r]+33*base[g]+1089*base[b]);
      for(let c=0;c<3;c++){
        const v=lut[pos+c], mapped=adjusted(v), input=(i>>(c*8))&255;
        const adjust=v&&v!==65535, want=truth[3*i+c];
        const old=mapped+(adjust?offs[input]:0);
        const fresh=mapped+(adjust?delta[256*c+input]:0);
        if(freq[i]){
          photos[0]+=freq[i]*Math.abs(quant(old)-want);
          photos[1]+=freq[i]*Math.abs(quant(fresh)-want);
          photos[2]+=freq[i]*Math.abs(quant(old+correction[pos+c])-want);
        }
        hist[0][Math.abs(quant(old)-want)]++;
        hist[1][Math.abs(quant(fresh)-want)]++;
        hist[2][Math.abs(quant(old+correction[pos+c])-want)]++;
      }
    }
  }
  const score=hist.map(hist=>{
      const mae=hist.reduce((s,n,i)=>s+i*n,0)/(3*N),peak=hist.findLastIndex(x=>x>0);
      return {mae,peak,hist:[...hist.slice(0,peak+1)]};
  });
  const photo=photos.map(e=>e/(5184*3456*9));
  console.log(id,photo.map(v=>v.toFixed(4)).join(" "),score.map(h=>h.mae.toFixed(5)+' ('+h.peak+')').join(' | '));
  return {id,photo,checksum:buf.readUInt32LE(16),base:score[0],tangent:score[1],mean:score[2],slope};
}
const rows=[];
for(let i=1;i<=10;i++)rows.push(run(i));
fs.writeFileSync(path.join(process.argv[2],'measurements.json'),JSON.stringify(rows,null,2)+'\n');
