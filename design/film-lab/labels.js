'use strict';
// Display metadata from firmware/s3/stocks.json. No photos or file paths.
const filmLabels=[
  {"id":1,"name":"Kodak Gold 200","model":"Gold","iso":"200","kindZh":"黄金负片","base":"efb121","accent":"9e251b","ink":"211813","styleZh":"标准","shift":"A4  0"},
  {"id":2,"name":"Kodak Portra 400","model":"Portra","iso":"400","kindZh":"人像负片","base":"f2dec7","accent":"ac365c","ink":"532234","styleZh":"人像","shift":"A3  M1"},
  {"id":3,"name":"Kodak Ektar 100","model":"Ektar","iso":"100","kindZh":"鲜彩负片","base":"b62825","accent":"eda21d","ink":"fff4dc","styleZh":"风光","shift":"A1  M1"},
  {"id":4,"name":"Kodak UltraMax 400","model":"UltraMax","iso":"400","kindZh":"日常负片","base":"154a85","accent":"ffbc20","ink":"e8f0ff","styleZh":"标准","shift":"A1  G1"},
  {"id":5,"name":"Kodak Ektachrome E100","model":"E100","iso":"100","kindZh":"日光反转片","base":"102e5c","accent":"f3b71b","ink":"f5f8fa","styleZh":"可靠设置","shift":"B2  M1"},
  {"id":6,"name":"Fuji C200","model":"C200","iso":"200","kindZh":"清新负片","base":"e2e3c7","accent":"248459","ink":"153a34","styleZh":"中性","shift":"B1  G2"},
  {"id":7,"name":"Fuji Superia X-TRA 400","model":"Superia X-TRA","iso":"400","kindZh":"彩色负片","base":"078520","accent":"c22151","ink":"f3f1cc","styleZh":"标准","shift":"B2  G2"},
  {"id":8,"name":"Fuji Velvia 50","model":"Velvia","iso":"50","kindZh":"风光反转片","base":"f4e7d4","accent":"bd2553","ink":"1a5345","styleZh":"风光","shift":"B1  M2"},
  {"id":9,"name":"CineStill 800T","model":"800T","iso":"800","kindZh":"灯光负片","base":"242529","accent":"bc3832","ink":"f8f5e3","styleZh":"中性","shift":"B5  M2"},
  {"id":10,"name":"Kodak Tri-X 400","model":"Tri-X","iso":"400","kindZh":"黑白负片","base":"222328","accent":"f3b822","ink":"e0e1e4","styleZh":"单色","shift":"0  0"}
];
if (typeof module!=='undefined') module.exports=filmLabels;
