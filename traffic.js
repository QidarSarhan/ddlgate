'use strict';
const $=s=>document.querySelector(s), ar=document.documentElement.lang==='ar', t=(e,a)=>ar?a:e;
const cases=[
  {mode:'SHARE',id:'LS-03',sql:'CREATE INDEX idx_orders_user ON orders (user_id);',fix:'CREATE INDEX CONCURRENTLY idx_orders_user ON orders (user_id);',
   problem:t("CREATE INDEX on 'orders' without CONCURRENTLY blocks writes.","إنشاء فهرس على orders دون CONCURRENTLY يعطّل الكتابة."),
   advice:t('Run outside a transaction. In Laravel, set public $withinTransaction = false;','نفّذ الأمر خارج المعاملة. في Laravel اضبط ‎public $withinTransaction = false;‎')},
  {mode:'ACCESS EXCLUSIVE',id:'LS-07',sql:'ALTER TABLE orders ALTER COLUMN user_id SET NOT NULL;',fix:'ALTER TABLE orders VALIDATE CONSTRAINT user_id_present;',
   problem:t("SET NOT NULL on 'orders' scans the table under ACCESS EXCLUSIVE.","يفحص SET NOT NULL جدول orders كاملًا تحت قفل ACCESS EXCLUSIVE."),
   advice:t('Validation phase only. First add CHECK (user_id IS NOT NULL) NOT VALID. Validate separately, then SET NOT NULL. On PostgreSQL 12+ the final exclusive lock skips the scan.','هذه مرحلة التحقق فقط. أضف أولًا ‎CHECK (user_id IS NOT NULL) NOT VALID‎ ثم تحقّق في معاملة مستقلة. يظل القفل حصريًا عند تنفيذ ‎SET NOT NULL‎، لكن PostgreSQL 12 فأحدث يتجنب إعادة الفحص.')},
  {mode:'SHARE ROW EXCLUSIVE',id:'LS-08',sql:'ALTER TABLE orders ADD CONSTRAINT fk_user FOREIGN KEY (user_id) REFERENCES users(id);',fix:'ALTER TABLE orders VALIDATE CONSTRAINT fk_user;',
   problem:t("Constraint added to 'orders' without NOT VALID validates every row under a strong lock.","إضافة القيد إلى orders دون NOT VALID تفحص كل الصفوف تحت قفل قوي."),
   advice:t('Validation phase only. Add the foreign key NOT VALID first, briefly locking writes on both tables. Validate separately with ROW SHARE on users.','هذه مرحلة التحقق فقط. أضف المفتاح الأجنبي مع NOT VALID أولًا، فتتوقف الكتابة لفترة وجيزة في الجدولين. تحقّق في معاملة مستقلة مع قفل ROW SHARE على users.')}
];
const kinds=['SELECT','INSERT','UPDATE','DELETE'];
// Direct conflicts for ordinary reads and writes on orders. The migration is
// already holding its lock on entry. No row locks or other DDL are modeled.
const conflicts={'SHARE':[1,2,3],'SHARE ROW EXCLUSIVE':[1,2,3],'ACCESS EXCLUSIVE':[0,1,2,3],'SHARE UPDATE EXCLUSIVE':[]};
let safe=false,selected=cases[0],blocked=[],paused=false,inView=false,frame=0,last=0;
const reduced=matchMedia('(prefers-reduced-motion: reduce)'),canvas=$('#traffic'),ctx=canvas.getContext('2d');
const glyph=(d)=>'<svg class="ico" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="'+d+'"/></svg>';
const rows=[...document.querySelectorAll('.kind')];
function change(fix){
  safe=fix;selected=cases[$('#ddl').selectedIndex];
  cache=null;
  const mode=fix?'SHARE UPDATE EXCLUSIVE':selected.mode;
  blocked=conflicts[mode];
  $('.hero').classList.toggle('safe',fix);
  $('#mode').textContent=mode;
  
  $('#sql').innerHTML=(fix?selected.fix:selected.sql).replace(/\b(CREATE INDEX|CONCURRENTLY|ON|ALTER TABLE|ALTER COLUMN|SET NOT NULL|VALIDATE CONSTRAINT|ADD CONSTRAINT|FOREIGN KEY|REFERENCES)\b/g,'<b>$1</b>').replace(' <b>ON</b>','<span class="sql-tail"> <b>ON</b>').replace(/(\(user_id\);)$/, '$1</span>');
  $('#rule').innerHTML=glyph(fix?'m4 13 5 5L20 6':'M10.3 4a2 2 0 0 1 3.4 0L22 19q.5 2-2 2H4q-2.5 0-2-2ZM12 9v4m0 4v.1')+selected.id;
  $('#message').textContent=fix?selected.advice:selected.problem;
  $('#kinds').textContent=blocked.length?blocked.map(n=>kinds[n]).join(' · '):t('None','لا شيء');
  $('.blocked span').textContent=selected===cases[2]&&!fix?t('Blocked on both tables','يتوقف في الجدولين'):t('Blocked','المتوقف');
  $('#rewrite span').textContent=fix?t('Restore original','استعد الأمر الأصلي'):t('Apply safer SQL','جرّب البديل');
  $('#rewrite path').setAttribute('d',fix?'M4 5v6h6M4 11a8 8 0 1 1 2 7':'m7 7-5 5 5 5m10-10 5 5-5 5M14 4l-4 16');
  rows.forEach((row,i)=>row.classList.toggle('flow',!blocked.includes(i)));
  if(!fix||heldStatic()) reset();
  else {phase=0;for(const lane of lanes)lane.waiting.length=0;for(const p of traffic)if(p.wait){p.wait=false;p.v=.23+.12*rand()}}
  paint();
}
$('#ddl').onchange=()=>change(false);$('#rewrite').onclick=()=>change(!safe);
const tau=Math.PI*2, sin=Math.sin,cos=Math.cos;
let seed=87;function rand(){seed=(seed*1664525+1013904223)>>>0;return seed/4294967296}
let W,H,D,cache,art,front,traffic=[],lanes=[],time=0,hold=0,rate=[137,88,100,79],phase=0;
function heldStatic(){return paused||reduced.matches}
function add(i,x){
  traffic.push({i,x,v:.165+.155*rand(),s:(rand()+rand()+rand()-1.5),curve:rand()*2-1,a:rand(),w:rand(),wait:false});
}
function reset(){
  traffic=[];lanes=rate.map(()=>({next:0,waiting:[]}));time=0;hold=0;phase=0;seed=877;
  for(let n=0;n<270;n++)advance(1/60);
}
// Fixed-rate arrivals with jitter, variable service speeds and a FIFO per kind.
// Simulated lock holds last 18s. Between repetitions all queued work can exit.
function advance(dt){
  time+=dt;hold+=dt;
  if(!safe&&hold>18){hold=0;phase=1;for(const lane of lanes)lane.waiting.length=0}
  if(phase&&hold>2.6){phase=0;hold=0}
  for(let i=0;i<4;i++){
    let lane=lanes[i];lane.next-=dt;
    while(lane.next<=0){add(i,-.02);lane.next+=(.5+rand())/rate[i]}
  }
  let count=0;
  for(const p of traffic){
    const line=lanes[p.i].waiting;
    if(phase&&p.wait){p.wait=false;p.v=.34+rand()*.18}
    if(!p.wait){
      let next=p.x+dt*p.v;
      if(!phase&&blocked.includes(p.i)&&p.x<.5){
        const end=.497-Math.min(.31,.0004*line.length);
        if(next>=end){line.push(p);p.wait=true;next=Math.min(.499,end+p.a*.006)}
      }
      p.x=next;
    }
    if(p.x<1.04)traffic[count++]=p;
  }
  traffic.length=count;
}
const y0=[.22,.43,.61,.80],ym=[.376,.463,.553,.642];
function flowY(i,x,s,c){
  const u=Math.abs(x-.5)*2,k=Math.min(1,u*1.25),side=x<.5?1:-1;
  let y=ym[i]+(y0[i]-ym[i])*k*k*(3-2*k);
  y+=sin(u*6.45)*[-.042,.029,.052,.047][i]*side;
  if(x>.5&&i===0)y-=sin(u*4.8)*.064;
  return H*(y+s*(.023+.054*u)+c*sin(x*14+i)*(.014+.041*u));
}
function xOf(x,y){return x*W-(y-H*.5)*.16*(1-Math.min(1,Math.abs(x-.5)*4))}
function layer(){const el=document.createElement('canvas');el.width=canvas.width;el.height=canvas.height;const g=el.getContext('2d');g.scale(D,D);return g}
function light(g,x,y,rx,ry,col){
  g.save();g.translate(x,y);g.scale(rx,ry);const r=g.createRadialGradient(0,0,0,0,0,1);r.addColorStop(0,col);r.addColorStop(1,'transparent');g.fillStyle=r;g.fillRect(-1,-1,2,2);g.restore()
}
function lens(g,near){
  const h=H*.362,w=Math.min(H*.139,W*.102);
  g.save();g.translate(W/2,H*.51);g.rotate(.16);g.globalCompositeOperation='lighter';
  function arc(u,v,color,weight,a,b){g.beginPath();g.ellipse(0,0,w*u,h*v,0,a,b);g.strokeStyle=color;g.lineWidth=weight;g.stroke()}
  const a=near?-Math.PI/2:Math.PI/2,b=a+Math.PI;
  for(let j=0;j<22;j++){
    const f=j/21;
    arc(.8+f*.55,.95+f*.13,'rgba(255,55,106,'+(.04+rand()*.16)+')',.6,a+rand()*.7,b-rand()*.7);
  }
  for(let j=0;j<5;j++){g.shadowColor=j===0?'#ff2f42':'#ff3b88';g.shadowBlur=[36,22,11,5,0][j];arc(1,1,['#ff324551','#ff2e6260','#ff556f80','#ff9267ad','#fff3cc'][j],[12,7,4,2.2,1.15][j],a,b)}
  g.shadowBlur=0;arc(1.15,1.033,'#ffa2acaa',.8,a,b);
  for(let j=0;j<105;j++){
    const theta=a+Math.PI*j/105,m=j%5===0;
    g.beginPath();g.moveTo(w*1.38*cos(theta),h*1.1*sin(theta));g.lineTo((w*1.38+(m?7:3))*cos(theta),(h*1.1+(m?6:2))*sin(theta));g.lineWidth=m?1:.7;g.strokeStyle=m?'#ffb590a0':'#ff61885c';g.stroke()
  }
  for(let n=0;n<600;n++){
    const theta=a+rand()*Math.PI,off=rand()**3*40;
    g.fillStyle=rand()<.5?'#ff704ac0':'#ff3980a6';g.fillRect(cos(theta)*(w+off),sin(theta)*(h+off*.52),rand()*1.7,rand()*2)
  }
  for(let i=0;i<8;i++)arc(1.4+i*.103,1.048+i*.016,'#ff529927',.6,a+.26+i*.08,b-.26-i*.08);
  for(let k of [a+.41,a+1.78,a+2.22]){
    let x=w*cos(k),y=h*sin(k);
    light(g,x,y,29,17,'#ff3947aa');light(g,x,y,52,2,'#ff998573')
  }
  g.restore()
}
function background(){
  seed=5483;art=layer();front=layer();let g=art;
  light(g,W*.49,H*.5,W*.48,H*.63,'#49112d');light(g,W*.51,H*.52,H*.45,H*.55,'#77142680');
  for(let x=W/2%36;x<W;x+=36)for(let y=H/2%36;y<H;y+=36){g.fillStyle='rgba(237,170,225,'+(.2*sin(Math.PI*y/H))+')';g.fillRect(x,y,1.3,1.3)}
  for(let j=0;j<1250;j++){
    let x=rand(),y=rand();g.fillStyle='rgba(255,123,153,'+rand()*.45*sin(Math.PI*y)+')';g.fillRect(W*x,H*y,rand()*1.9,1)
  }
  lens(g,false);lens(front,true);
  g.globalCompositeOperation='lighter';
  for(let i=0;i<4;i++){
    let stop=!phase&&blocked.includes(i),col=stop?'255,65,25':'255,20,157';
    for(let j=0;j<81;j++){
      let s=rand()*2-1,c=rand()*2-1;
      g.beginPath();
      for(let k=0;k<=140;k++){
        const x=k/140;if(stop&&x>.5)break;
        const y=flowY(i,x,s,c);g.lineTo(xOf(x,y),y)
      }
      g.lineWidth=j<4?10:rand()*.8+.19;g.strokeStyle='rgba('+col+','+(j<4?.048:rand()*.20+.04)+')';g.stroke()
    }
    if(stop){
      let y=ym[i]*H,x=xOf(.49,y);
      light(g,x,y,H*.26,H*.109,'#ff35068c');light(g,x,y,H*.08,H*.044,'#ff7c39c5');
      g.setLineDash([2,7]);g.beginPath();
      for(let k=54;k<=100;k++){const xx=k/100;g.lineTo(xx*W,flowY(i,xx,0,0))}g.lineWidth=.8;g.strokeStyle='#df61743c';g.stroke();g.setLineDash([])
    }
  }
  cache=blocked.join()+phase;
}
function resize(){
  W=canvas.clientWidth;H=canvas.clientHeight;D=Math.min(devicePixelRatio,2);
  canvas.width=Math.round(W*D);canvas.height=Math.round(H*D);cache=null;paint()
}
function paint(){
  if(!W||!H)return;
  if(cache!==blocked.join()+phase){
    $('.hero').classList.toggle('draining',!!phase&&!safe);
    $('#mode').textContent=phase&&!safe?t('LOCK RELEASED','انتهى القفل'):safe?'SHARE UPDATE EXCLUSIVE':selected.mode;
    $('.mode small').hidden=!!phase&&!safe;
    $('#kinds').textContent=blocked.length&&!phase?blocked.map(n=>kinds[n]).join(' · '):t('None','لا شيء');
    rows.forEach((row,i)=>row.classList.toggle('flow',phase||!blocked.includes(i)));
    const saved=seed;background();seed=saved;
  }
  let g=ctx;g.setTransform(1,0,0,1,0,0);g.clearRect(0,0,canvas.width,canvas.height);g.drawImage(art.canvas,0,0);g.scale(D,D);g.globalCompositeOperation='lighter';
  let waiting=0;
  for(let lane of lanes)waiting+=lane.waiting.length;
  for(let p of traffic){
    const {i,x,s,curve:c,a,w,wait}=p;
    let y=flowY(i,x,s,c),xx=xOf(x,y);
    const len=wait?.0014:(.002+.02*w*w),x0=x-len,py=flowY(i,x0,s,c),px=xOf(x0,py);
    const hot=blocked.includes(i)&&!phase;
    let color=hot?(a<.66?'#ff4113':a<.91?'#ff8445':'#ffceb4'):(a<.69?'#ff139b':a<.94?'#ff61c6':'#ffe1ed');
    g.globalAlpha=wait?.45+.5*w:.2+.78*a;
    g.strokeStyle=color;g.lineWidth=.45+w*w*1.65;g.beginPath();g.moveTo(px,py);g.lineTo(xx,y);g.stroke();
    let size=(.8+w*2.25)*(W<650?.76:1);
    g.fillStyle=color;g.fillRect(xx-size/2,y-size/2,size*1.14,size);
    if(w>.75){g.globalAlpha=.085;g.fillRect(xx-size*1.5,y-size*1.5,size*3,size*3)}
    if(wait&&w>.68){
      let q=(time*.61+a*25)%1,dx=q*H*.34,dy=Math.sin(a*439)*dx*1.15;
      g.globalAlpha=(1-q)*.92;g.fillStyle=color;g.fillRect(xx-dx,y+dy,1+w,1.6);
    }
  }
  g.globalAlpha=1;g.setTransform(1,0,0,1,0,0);g.drawImage(front.canvas,0,0);g.globalCompositeOperation='source-over';
  if($('#queued').textContent!==String(waiting))$('#queued').textContent=waiting;
}
function loop(now){
  let dt=last?Math.min(.075,(now-last)/1000):0;last=now;
  while(dt>0){const step=Math.min(dt,1/60);advance(step);dt-=step}
  paint();frame=requestAnimationFrame(loop);
}
function sync(){
  cancelAnimationFrame(frame);last=0;
  if(inView&&!document.hidden&&!heldStatic())frame=requestAnimationFrame(loop);
  $('#pause').hidden=reduced.matches;
  $('#pause').innerHTML=glyph(paused?'M6 4 19 12 6 20Z':'M9 5v14M15 5v14')+(paused?t('Resume','متابعة'):t('Pause','إيقاف مؤقت'));
}
$('#pause').onclick=()=>{paused=!paused;sync()};
reduced.addEventListener('change',sync);document.addEventListener('visibilitychange',sync);
new IntersectionObserver(([entry])=>{inView=entry.isIntersecting;sync()}).observe(canvas);
change(false);resize();sync();new ResizeObserver(resize).observe(canvas);
