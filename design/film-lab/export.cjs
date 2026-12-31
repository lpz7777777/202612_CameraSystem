'use strict';
// Batch-export the exact browser defaults. No browser, dependency installation or camera required.
const fs = require('node:fs');
const path = require('node:path');
const {createHash} = require('node:crypto');
const {recipes, defaults} = require('./recipes.js');
const {cubeText} = require('./engine.js')();
const target = path.join(__dirname, 'Studio-700D-LUTs');
const stocks = require('./labels.js');
if (stocks.length !== 10 || stocks.length !== recipes.length) throw new Error('Expected ten stock labels and ten recipes');
fs.mkdirSync(target, {recursive:true});
if (fs.lstatSync(target).isSymbolicLink()) throw new Error('Output directory must be local');
const manifest = [];
const guide = [
  'Studio 700D    /    十款胶片  ·  33³ sRGB LUT',
  '',
  '解压后，在支持 .cube 的后期软件中打开一张已显影的 sRGB 照片。',
  '先按下表选择对应的照片风格和白平衡偏移，再套用同名 LUT 一次。',
  '已有相同基础配方的 JPEG 可直接套用。若照片已调过色，建议从较低强度开始。',
  '请先把 RAW 或 Log 转换为适合显示的 sRGB。此包供电脑试色，不能装入相机。',
  '',
  '每卷含明暗曲线、阴影和高光分色、色相映射及饱和度。',
  '颗粒、光晕、锐度另需空间处理。若要在胶片暗房中比较，请关闭「胶片质感」。',
  '这些风格是创作近似值，未经真实胶片测量。请保留原片。',
  '',
  '编号   胶片   /   基础照片风格   /   白平衡偏移   /   进阶效果'
];
function write(name, text){
  const destination = path.join(target, name);
  const existing = fs.lstatSync(destination, {throwIfNoEntry:false});
  if (existing && (!existing.isFile() || existing.nlink !== 1)) throw new Error('Unsupported file ' + name);
  const bytes = Buffer.from(text, 'utf8');
  fs.writeFileSync(destination, bytes);
  if (!fs.readFileSync(destination).equals(bytes)) throw new Error('Write check failed for ' + name);
  if (name !== 'SHA256SUMS.txt') manifest.push(createHash('sha256').update(bytes).digest('hex') + '  ' + name);
}
for (let i=0; i<stocks.length; i++){
  const {id, name, styleZh, shift} = stocks[i];
  if (id !== i+1 || !/^[A-Za-z0-9 -]+$/.test(name)) throw new Error('Unexpected stock at ' + i);
  const number = String(id).padStart(2, '0');
  const filename = number + '-' + name.replace(/ +/g, '-') + '.cube';
  const text = cubeText(recipes[i], defaults(i), name, 33);
  if (!text.includes('LUT_3D_SIZE 33\n') || text.trimEnd().split('\n').length !== 33**3+6 || /NaN|Infinity/.test(text))
    throw new Error('Invalid LUT generated for ' + name);
  write(filename, text);
  guide.push(number + '   ' + name + '   /   ' + styleZh + '   /   ' + shift.trim().replace(/ +/g, ' ') + '   /   ' + recipes[i].note);
}
guide.push('', '33 × 33 × 33   ·   35,937 行 RGB   ·   输入和输出范围 0 到 1   ·   R 索引变化最快',
  'SHA256SUMS.txt 列出十个 .cube 文件和本说明的 SHA-256 校验值。',
  '可在 PowerShell 中运行 Get-FileHash -Algorithm SHA256 *.cube 进行对照。', '');
write('README.txt', '\uFEFF' + guide.join('\r\n'));
write('SHA256SUMS.txt', manifest.join('\n') + '\n');
console.log('Verified 10 default 33^3 LUTs, README.txt and SHA256SUMS.txt in ' + target);
