'use strict';
// Standalone pixel pipeline used in a dedicated browser worker and in the numerical tests.
function filmEngine(){
 const clamp=x=>Math.min(1,Math.max(0,x)), luma=(r,g,b)=>.2126*r+.7152*g+.0722*b;
 const smooth=x=>{x=clamp(x);return x*x*(3-2*x)};
 const mix=(a,b,t)=>a+(b-a)*t;
 function tint(hex){
   const rgb=[1,3,5].map(k=>parseInt(hex.slice(k,k+2),16)/255);
   const grey=luma(...rgb);
   return rgb.map(c=>c-grey);
 }
 // A monotone cubic transfer through nine adjustable knots.
 function tone(p,s){
   const nodes=(s.knots||p.curve).map((c,i)=>{
     const x=i/8;
     const a=(s.black*x*(1-x)**3+s.white*(1-x)*x**3)*.019;
     return s.tone?clamp(mix(x,c/255,s.curve/100)+a):x;
   });
   for(let i=1;i<=8;i++) nodes[i]=Math.max(nodes[i-1],nodes[i]);
   const slope=nodes.map((x,i)=>{
     if(!i)return nodes[1]-x;
     if(i===8)return x-nodes[7];
     const a=x-nodes[i-1],b=nodes[i+1]-x;
     return a*b>0?2*a*b/(a+b):0;
   });
   return y=>{
     const k=Math.min(7,Math.floor(y*8)),t=y*8-k,u=1-t;
     return u*u*((1+2*t)*nodes[k]+t*slope[k])+t*t*((1+2*u)*nodes[k+1]-u*slope[k+1]);
   };
 }
 function makeLUT(p,s,N=33){
   const lut=new Float32Array(N*N*N*3), response=tone(p,s);
   const lo=tint(s.low),hi=tint(s.high);
   const mixAmount=s.strength/100, color=s.color, hueAmt=color?s.map/100:0, sat=color?s.saturation/100:1;
   const lower=color?s.shadows/100:0, upper=color?s.highlights/100:0;
   let at=0;
   // Adobe .cube row order: R varies fastest, then G, then B.
   for(let b=0;b<N;b++)for(let g=0;g<N;g++)for(let r=0;r<N;r++){
     const R=r/(N-1),G=g/(N-1),B=b/(N-1);
     const y=luma(R,G,B);
     const density=p.mono?mix(y,.30*R+.60*G+.10*B,clamp(hueAmt)):y;
     const Y=response(density);
     const max=Math.max(R,G,B),min=Math.min(R,G,B),chroma=max-min;
     let h=chroma===0?0:max===R?(G-B)/chroma:max===G?2+(B-R)/chroma:4+(R-G)/chroma;
     if(h<0)h+=6;
     const a=Math.floor(h)%6,u=smooth(h-Math.floor(h)),v=(a+1)%6;
     const chromaGain=sat*(p.mono?1-clamp(hueAmt):1);
     const zoneGain=Math.pow(chroma,.72)*hueAmt*Math.min(sat,1)/255;
     const lowAmt=lower*.46*(1-smooth((Y-.06)/.56))*smooth(Y/.19);
     const highAmt=upper*.46*smooth((Y-.34)/.54)*(.95-.82*smooth((Y-.85)/.15));
     for(let k=0;k<3;k++){
       const c=k===0?R:k===1?G:B;
       const shifted=Y+(c-y)*chromaGain+mix(p.hue[a][k],p.hue[v][k],u)*zoneGain+lo[k]*lowAmt+hi[k]*highAmt;
       lut[at++]=mix(c,clamp(shifted),mixAmount);
     }
   }
   return lut;
 }
 function cubeText(p,s,title,N=33){
   const lut=makeLUT(p,s,N);
   const lines=['TITLE "700D Studio / '+title+'"','# sRGB display RGB, normalized 0..1',
      '# Post-grade only. Grain, halation and sharpness are spatial and are excluded.',
      'LUT_3D_SIZE '+N,'DOMAIN_MIN 0 0 0','DOMAIN_MAX 1 1 1'];
   for(let i=0;i<lut.length;i+=3) lines.push(lut[i].toFixed(7)+' '+lut[i+1].toFixed(7)+' '+lut[i+2].toFixed(7));
   return lines.join('\n')+'\n';
 }
 // Separable box approximation. Clamp to the edge, never wrap to the adjacent row.
 function blur(src,w,h,r,count){
   const a=new Float32Array(src),tmp=new Float32Array(src.length);
   function pass(input,output,span,stride,rows,step){
     const div=1/(2*r+1);
     for(let j=0,start=0;j<rows;j++,start+=step){
       let sum=input[start]*(r+1);
       for(let i=1;i<=r;i++)sum+=input[start+Math.min(span-1,i)*stride];
       for(let i=0,k=start;i<span;i++,k+=stride){
         output[k]=sum*div;
         sum+=input[start+Math.min(span-1,i+r+1)*stride]-input[start+Math.max(0,i-r)*stride];
       }
     }
   }
   for(let i=0;i<count;i++){
     pass(a,tmp,w,1,h,w);
     pass(tmp,a,h,w,w,1);
   }
   return a;
 }
 // All texture fields depend only on the source. Regenerate them on photo change, not on slider movement.
 function prepare(bytes,w,h){
   const n=w*h,light=new Float32Array(n),edge=new Float32Array(n),grain=new Float32Array(n);
   const hist=new Uint32Array(128);
   let seed=0x71c59a3d;
   function random(){
     seed=Math.imul(seed,1664525)+1013904223|0;
     return (seed>>>0)/4294967296;
   }
   for(let i=0,j=0;i<n;i++,j+=4){
     const r=bytes[j]/255,g=bytes[j+1]/255,b=bytes[j+2]/255;
     const y=luma(r,g,b);
     hist[Math.min(127,y*128|0)]++;
     edge[i]=255*y;
     light[i]=smooth((Math.max(r,g,b)-.72)/.28)*smooth((y-.45)/.38);
     grain[i]=(random()+random()+random()-1.5)*(.25+.75*Math.sqrt(Math.max(0,4*y*(1-y))));
   }
   const longest=Math.max(w,h);
   const local=blur(edge,w,h,Math.max(1,Math.round(longest/1800)),1);
   const near=blur(light,w,h,Math.max(1,Math.round(longest/390)),2);
   const far=blur(light,w,h,Math.max(2,Math.round(longest/118)),2);
   for(let i=0;i<n;i++){
     edge[i]-=local[i];
     const a=Math.abs(edge[i]);
     edge[i]*=smooth(a/3)/(1+a/35);
     // A warm fringe around bright edges, not a red wash over a uniform bright sky.
     light[i]=Math.max(0,.61*near[i]+.39*far[i]-light[i]);
   }
   return {bytes,w,h,edge,grain,light,hist};
 }
 function render(source,p,s,N=33){
   const {bytes,edge,light,grain}=source;
   const out=new Uint8ClampedArray(bytes.length);
   const lut=makeLUT(p,s,N),step=(N-1)/255;
   const fac=s.texture?s.strength/100:0,grainAmt=fac*s.grain*.48,haloAmt=fac*s.halo*1.85,sharpAmt=fac*s.sharp*.022;
   const R=3,G=3*N,B=3*N*N;
   // Interpolate within the tetrahedron bounded by the sorted fractional coordinates.
   for(let j=0,i=0;j<bytes.length;j+=4,i++){
     const r=bytes[j]*step,g=bytes[j+1]*step,b=bytes[j+2]*step;
     const x=Math.min(N-2,r|0),y=Math.min(N-2,g|0),z=Math.min(N-2,b|0);
     const head=x*R+y*G+z*B,tail=head+R+G+B;
     let u=r-x,v=g-y,w=b-z,A=R,C=G,D=B,t;
     if(u<v){t=u;u=v;v=t;t=A;A=C;C=t}
     if(v<w){t=v;v=w;w=t;t=C;C=D;D=t}
     if(u<v){t=u;u=v;v=t;t=A;A=C;C=t}
     const one=head+A,two=one+C;
     const halo=haloAmt*light[i],detail=sharpAmt*edge[i]+grainAmt*grain[i];
     for(let q=0;q<3;q++){
       const mapped=lut[head+q]*(1-u)+lut[one+q]*(u-v)+lut[two+q]*(v-w)+lut[tail+q]*w;
       const glow=halo*(p.mono?1:q===0?1:q===1?.30:.13);
       out[j+q]=mapped*255+detail+glow*(1-mapped);
     }
     out[j+3]=255;
   }
   return out;
 }
 return {tone,makeLUT,cubeText,prepare,render};
}
if(typeof module!=='undefined') module.exports=filmEngine;
