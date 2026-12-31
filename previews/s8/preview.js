const films = [
  "Kodak Gold 200",
  "Kodak Portra 400",
  "Kodak Ektar 100",
  "Kodak UltraMax 400",
  "Kodak Ektachrome E100",
  "Fuji C200",
  "Fuji Superia X-TRA 400",
  "Fuji Velvia 50",
  "CineStill 800T",
  "Kodak Tri-X 400"
];
const $=s=>document.querySelector(s);
const choices=[...document.querySelectorAll('nav button')];
const apertures=[...document.querySelectorAll('.lens button')];
const code="ACE";
const details=['1.5″ · ISO AUTO','1/250 · ISO 400','1/250 · ISO 400','1/4000 · ISO 12800'];
const suffix=['-partial-f1.4-auto','','-partial-f5.6','-partial-f16'];
let current=0, exposure=1, stock=0;
films.forEach((name,i)=>$('#film').add(new Option(name,i)));

function render(){
  const c=code[current], card=choices[current];
  document.body.dataset.theme=c;
  const filmShot=current===1 && stock>0;
  const lens=filmShot ? 1 : exposure;
  const src="screens/"+c+(filmShot ? "-stock-"+String(stock).padStart(2,"0") : suffix[lens])+".png";
  const label=c+' · '+card.querySelector("span").lastChild.textContent;
  const title=label+" · "+apertures[lens].textContent+" · "+films[filmShot?stock:0];
  $('#design').src=src;
  $('#design').alt=title;
  $('h2').textContent=label;
  $('#original').href=src;
  $('#details').textContent=details[lens];
  $('#film').value=stock;
  $('#position').textContent=String(stock+1).padStart(2,"0")+" / "+films.length;
  choices.forEach((b,i)=>b.setAttribute("aria-pressed",i===current));
  apertures.forEach((b,i)=>b.setAttribute("aria-pressed",i===lens));
}
function changeTheme(i){current=(i+choices.length)%choices.length; if(current!==1)stock=0; render()}
function changeLens(i){exposure=(i+apertures.length)%apertures.length; stock=0; render()}
function changeFilm(i){current=1; exposure=1; stock=(i+films.length)%films.length; render()}
function enlarge(show){
  document.body.classList.toggle('large',show);
  $('#back').setAttribute('aria-pressed',!show);
  $('#full').setAttribute('aria-pressed',show);
  $('#screen').setAttribute('aria-label',show?'回到机背':'放大查看当前仪表');
}
choices.forEach((b,i)=>b.onclick=()=>changeTheme(i));
apertures.forEach((b,i)=>b.onclick=()=>changeLens(i));
$('#previous').onclick=()=>changeTheme(current-1);
$('#next').onclick=()=>changeTheme(current+1);
$('#rewind').onclick=()=>changeFilm(stock-1);
$('#advance').onclick=()=>changeFilm(stock+1);
$('#film').onchange=e=>{changeFilm(Number(e.target.value)); e.target.blur()};
$('#back').onclick=()=>enlarge(false);
$('#full').onclick=()=>enlarge(true);
$('#screen').onclick=()=>enlarge(!document.body.classList.contains('large'));
document.addEventListener('keydown',e=>{
  if(e.altKey||e.ctrlKey||e.metaKey||e.target.tagName==='SELECT')return;
  const key=e.key.toLowerCase();
  if(key==='arrowleft') changeTheme(current-1);
  else if(key==='arrowright') changeTheme(current+1);
  else if(key==='arrowup') changeLens(exposure-1);
  else if(key==='arrowdown') changeLens(exposure+1);
  else if(key==='['||key===']')changeFilm(stock+(key==='['?-1:1));
  else if(/^[1-3]$/.test(key))changeTheme(Number(key)-1);
  else if(/^[ace]$/.test(key))changeTheme(code.indexOf(key.toUpperCase()));
  else if(key==='f'&&!e.repeat)$('#screen').click();
  else if(key==='escape')enlarge(false);
  else return;
  e.preventDefault();
  if(e.target.closest('nav'))choices[current].focus({preventScroll:true});
});
render();
