// Reuse the existing Studio web samples, byte for byte. Do not read a memory card.
// file: URLs taint a canvas in Chrome, so the browser must receive same-origin data URIs.
const fs = require('node:fs'), path = require('node:path');
const root = path.resolve(__dirname,'../Studio-700D');
const files = JSON.parse(fs.readFileSync(path.join(root,'project/viewer/rolls.js'),'utf8').replace(/^const films = /,'').trim().replace(/;$/,''));
if (files.length!==10) throw Error('Expected ten Studio comparison frames');
const result=files.map((f,n)=>{
  const {id,name,model,iso,kindZh,shift,styleZh,base,accent,ink,same}=f;
  if(!same.endsWith('-3059.jpg') || id!==n+1 || !fs.existsSync(path.join(root,'Studio-700D-all',same))) throw Error(same);
  const data=fs.readFileSync(path.join(root,'project/work/web',same));
  if (data[0]!==255 || data[1]!==216) throw Error('Missing JPEG signature');
  return {id,name,model,iso,kindZh,shift,styleZh,base,accent,ink,same,src:'data:image/jpeg;base64,'+data.toString('base64')};
});
fs.writeFileSync(path.join(__dirname,'samples.js'),'// Existing Studio web proxies. Source photography belongs to the project owner.\nconst stocks='+JSON.stringify(result)+';\n');
console.log('Packed',result.length,'existing JPEG proxies');
