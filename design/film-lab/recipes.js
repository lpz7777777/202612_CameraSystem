'use strict';
// Artistic starting points, not measured film response. Curve at uniform 1/8 input
// intervals (8-bit output); color shifts per hue zone R,Y,G,C,B,M in RGB / 255.
// The .cube is a transform on top of the displayed input, never a RAW profile.
const recipes=[
  {note:'蜂蜜色高光，树影轻抬',curve:[11,35,66,102,142,178,209,234,248],
   hue:[[18,5,-8],[9,-1,-16],[14,2,-5],[-7,0,1],[-8,0,-3],[5,-3,-6]],
   low:'#527e77',high:'#ffbc52',amount:[37,51,109,21,19,18]},
  {note:'浅玫瑰肤色，柔和过渡',curve:[16,39,70,105,139,170,199,225,245],
   hue:[[6,7,8],[10,-6,1],[9,-4,10],[-5,-5,1],[-6,0,-6],[7,-2,0]],
   low:'#548281',high:'#ffb89d',amount:[25,49,92,17,12,8]},
  {note:'饱满的红色与利落细节',curve:[3,23,55,92,133,172,205,235,254],
   hue:[[17,-9,-7],[5,1,-5],[1,7,-3],[-5,6,5],[-8,-2,14],[3,-5,7]],
   low:'#355771',high:'#ffd1a3',amount:[25,19,118,8,8,42]},
  {note:'澄蓝天空与暖橙中间调',curve:[8,29,60,96,135,169,202,232,251],
   hue:[[10,0,-7],[11,0,-3],[5,4,-6],[-10,1,4],[-16,5,15],[4,1,0]],
   low:'#316094',high:'#ffb75b',amount:[30,33,111,28,15,28]},
  {note:'干净冷白，细腻灰阶',curve:[2,24,57,91,128,164,198,229,252],
   hue:[[9,-3,1],[1,1,-7],[-8,4,2],[-7,7,3],[-1,-4,6],[4,-2,2]],
   low:'#354570',high:'#bddeff',amount:[22,16,105,6,4,33]},
  {note:'薄荷绿树影，杏色暖光',curve:[13,40,74,110,144,177,205,230,248],
   hue:[[0,2,5],[-8,5,8],[-9,11,15],[-1,8,6],[-7,8,-6],[-4,2,1]],
   low:'#449478',high:'#ffd89a',amount:[42,23,97,18,9,12]},
  {note:'青绿暗部，洋红色亮部',curve:[8,26,57,94,131,167,202,234,250],
   hue:[[11,-3,5],[-6,7,1],[-6,9,6],[-7,12,-1],[-10,11,7],[10,-8,7]],
   low:'#1b997e',high:'#ff9fcb',amount:[39,32,108,31,19,25]},
  {note:'浓郁蓝绿，深邃阴影',curve:[2,18,48,88,130,174,212,241,254],
   hue:[[9,-5,2],[1,0,-4],[-6,10,-4],[-4,0,4],[7,-11,15],[11,-8,12]],
   low:'#49458a',high:'#ffc5bd',amount:[27,17,126,6,6,39]},
  {note:'钨丝灯蓝调，暖红光晕',curve:[8,29,64,104,143,178,208,232,247],
   hue:[[21,-6,-8],[12,-7,-2],[-9,4,10],[-13,9,14],[-12,10,14],[8,-5,2]],
   low:'#126baf',high:'#ff8e56',amount:[56,32,100,37,76,13]},
  {note:'强反差黑白，粗颗粒',curve:[6,21,47,88,137,180,213,236,250],
   hue:Array.from({length:6},()=>[0,0,0]),mono:true,
   low:'#5685ac',high:'#ffcd82',amount:[0,0,100,51,7,29]}
];
function defaults(i){
 const {amount:[shadows,highlights,saturation,grain,halo,sharp],low,high}=recipes[i];
 return {strength:100,curve:100,knots:recipes[i].curve.slice(),black:0,white:0,shadows,highlights,low,high,map:100,saturation,grain,halo,sharp,tone:true,color:true,texture:true};
}
if(typeof module!=='undefined') module.exports={recipes,defaults};
