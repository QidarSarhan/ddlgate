'use strict';
const $=s=>document.querySelector(s),rr=document.body.dataset.game==='roundup',ar=document.documentElement.lang==='ar',t=(en,a)=>ar?a:en;
const cv=$('#c'),g=cv.getContext('2d'),field=$('#field'),targets=$('#targets'),motion=matchMedia('(prefers-reduced-motion: reduce)');
const statements=[
 ["CREATE INDEX idx_orders_user ON orders (user_id);",1,t('A plain index build blocks writes.','بناء الفهرس العادي يعطّل الكتابة.')],
 ["CREATE INDEX CONCURRENTLY idx_orders_user ON orders (user_id);",0,t('A concurrent build allows ordinary writes.','يسمح البناء المتزامن باستمرار الكتابة.')],
 ["ALTER TABLE orders ADD CONSTRAINT fk_u FOREIGN KEY (user_id) REFERENCES users(id);",1,t('Add NOT VALID and validate separately.','أضف NOT VALID وتحقّق في معاملة مستقلة.')],
 ["ALTER TABLE orders ADD CONSTRAINT fk_u FOREIGN KEY (user_id) REFERENCES users(id) NOT VALID;",0,t('This defers the scan. The initial lock still blocks writes briefly.','يتأجل الفحص، لكن القفل الأولي يعطّل الكتابة لفترة وجيزة.')],
 ["SET lock_timeout = '3s';",0,t('This limits how long a lock request can wait.','هذا يحدّ من مدة انتظار القفل.')],
 ["ALTER TABLE orders DROP COLUMN legacy_flag;",1,t('Deploy the code that stops using this column first.','انشر أولًا نسخة لا تستخدم هذا العمود.')],
 ["CREATE UNIQUE INDEX uq_email ON users (email);",1,t('Build the unique index concurrently.','أنشئ الفهرس الفريد بالتزامن مع الكتابة.')],
 ["CREATE UNIQUE INDEX CONCURRENTLY uq_email ON users (email);",0,t('The concurrent form preserves normal writes.','يتيح هذا الأسلوب استمرار الكتابة العادية.')],
 ["ALTER TABLE orders ALTER COLUMN user_id SET NOT NULL;",1,t('Without a proving check, the scan holds ACCESS EXCLUSIVE.','يحتاج الفحص إلى قفل حصري إذا لم يثبت قيد سابق أن العمود لا يحوي قيمًا فارغة.')],
 ["ALTER TABLE orders VALIDATE CONSTRAINT fk_user;",0,t('Separate validation allows normal reads and writes.','يتيح التحقق المستقل استمرار القراءة والكتابة.')],
 ["ALTER TABLE orders ADD COLUMN status text NOT NULL;",1,t('Existing rows need a value for the new column.','تحتاج الصفوف الحالية إلى قيمة للعمود الجديد.')],
 ["DROP INDEX idx_orders_status;",1,t('A plain DROP INDEX stops reads and writes.','حذف الفهرس بهذه الطريقة يوقف القراءة والكتابة.')]
];
const problems=[
 [t('Index build blocks writes','إنشاء الفهرس يعطّل الكتابة'),'CREATE INDEX CONCURRENTLY'],
 [t('Foreign key validation blocks writes','التحقق من المفتاح الأجنبي يعطّل الكتابة'),'ADD FK NOT VALID'],
 [t('Lock requests wait too long','طلبات القفل تنتظر طويلًا'),'SET lock_timeout'],
 [t('One huge backfill transaction','تعبئة البيانات كلها في معاملة واحدة'),t('Batch the backfill','قسّم التحديث إلى دفعات')],
 [t('A waiver hides the reason','استثناء دون تفسير'),t('Document the reason','وثّق سبب الاستثناء')],
 [t('Validation keeps the initial lock','التحقق يطيل مدة القفل الأولي'),t('Validate separately','تحقّق بشكل مستقل')]
];
const decoys=['DROP TABLE','DROP COLUMN','CREATE INDEX','SET NOT NULL','ADD UNIQUE','DROP INDEX'];
let W,H,dpr,S,running=false,paused=false,visible=false,raf=0,last=0,clock=0,parts=[],aim={x:0,y:0},cool=0,packet=null;
function live(s){$('#live').textContent=s}
function hud(){for(const [id,v] of Object.entries({sc:S.score,cb:'×'+S.combo,wv:S.wave,hp:S.hp}))$('#'+id).textContent=v}
function actions(){
  $('#overlay').hidden=running&&!paused;
  $('#targets').hidden=$('#prompt').hidden=!running||paused;
  document.querySelectorAll('.game-actions button').forEach(b=>b.disabled=!running||paused&&b.id!=='pause');
  $('#pause').firstChild.nodeValue=paused?t('Resume','متابعة'):t('Pause','إيقاف مؤقت');
  $('#start span').textContent=paused?t('Resume','متابعة'):S.over?t('Play again','العب مجددًا'):t('Start game','ابدأ اللعب');
  $('#status').textContent=paused?t('Paused','توقف مؤقت'):S.over?t('Game over','انتهت اللعبة'):'';
  $('#stats').textContent=S.over?t('Score '+S.score+' · Accuracy '+S.over.acc+'% · Grade '+S.over.grade+' · Best combo ×'+S.maxCombo,'النقاط '+S.score+' · الدقة '+S.over.acc+'٪ · التقييم '+S.over.grade+' · أفضل مضاعف ×'+S.maxCombo):'';
}
function reset(){S={score:0,combo:1,maxCombo:1,hits:0,miss:0,hp:3,wave:1,t:0,spawn:0,list:[],over:null};parts=[];clock=0;cool=0;packet=null;targets.replaceChildren();aim={x:W/2,y:H/2};hud()}
function spawn(){
 const q=statements[Math.floor(Math.random()*statements.length)];
 S.list.push({t:q[0],r:q[1],w:q[2],y:-40,v:52+S.wave*10+(Math.random()-.5)*18});
 S.spawn=Math.max(.6,2.2-S.wave*.15)*(.85+Math.random()*.3);
}
function start(){
 if(paused){toggle();return}
 reset();running=true;paused=false;
 if(rr)wave();else spawn();
 actions();live(rr?t('Catch the two matching fixes.','التقط الحلّين المناسبين.'):t('Decide on the highlighted statement.','اختر ما تفعله بالأمر الظاهر.'));
 if(rr)$('#throw').focus({preventScroll:true});else $('#pass').focus({preventScroll:true});
 sync()
}
function toggle(){
 if(!running)return;
 paused=!paused;actions();sync();
 if(paused)$('#start').focus({preventScroll:true});
}
function wave(){
 targets.replaceChildren();S.list=[];S.caught=0;
 const [problem,answer]=problems[(S.wave-1)%problems.length];
 $('#prompt').textContent=problem;
 const items=[answer,answer,...decoys];
 for(let i=7;i>0;i--){const j=Math.floor(Math.random()*(i+1));[items[j],items[i]]=[items[i],items[j]]}
 for(const [id,label] of items.entries()){
   const el=document.createElement('button');el.className='token';el.textContent=label;el.dir='auto';
   const token={id,label,ok:label===answer,el,seed:Math.random()*6.28};
   el.onclick=e=>{e.stopPropagation();attempt(token)};
   targets.append(el);S.list.push(token);
 }
 hud();position()
}
function position(){
 const cols=W<710?2:4,rows=8/cols,cw=W/cols,ch=(H-62)/rows;
 for(let p of S.list){
   const a=p.seed+(motion.matches?0:clock*(1+S.wave*.13));
   p.x=(p.id%cols+.5)*cw+Math.sin(a)*cw*.065;
   p.y=57+(Math.floor(p.id/cols)+.5)*ch+Math.cos(1.22*a)*Math.max(4,(ch-61)*.46);
   p.el.style.width=Math.min(cw*.82,190)+'px';p.el.style.left=p.x+'px';p.el.style.top=p.y+'px';
   p.el.classList.toggle('aim',Math.hypot(aim.x-p.x,aim.y-p.y)<Math.min(80,cw*.48));
 }
}
function burst(x,y,good){
 if(motion.matches)return;
 for(let n=0;n<54;n++){
   const a=Math.random()*6.28,v=30+Math.random()*250;
   parts.push({x,y,vx:v*Math.cos(a),vy:v*Math.sin(a),life:1,color:good?'#ff8ee8':'#ff673c'})
 }
}
function miss(note){
 S.hp--;S.combo=1;S.miss++;live(note);hud();
 if(S.hp<=0){
   running=false;let acc=Math.round(100*S.hits/(S.hits+S.miss));
   S.over={acc,grade:rr?(acc>=95?'A':acc>=85?'B':acc>=70?'C':'D'):(acc>=95?'S':acc>=85?'A':acc>=70?'B':acc>=55?'C':'D')};
   actions();$('#start').focus({preventScroll:true})
 }
}
function attempt(token){
 if(!running||paused||cool>0)return;
 cool=motion.matches?0:.5;
 const p=token||S.list.reduce((best,q)=>Math.hypot(q.x-aim.x,q.y-aim.y)<(best?Math.hypot(best.x-aim.x,best.y-aim.y):Math.min(80,W*.23))?q:best,null);
 if(p)aim={x:p.x,y:p.y};
 burst(aim.x,aim.y,p?.ok);
 if(p?.ok){
    p.el.remove();S.list=S.list.filter(q=>q!==p);S.caught++;
    const points=10*S.combo;S.score+=points;S.hits++;
    if(S.hits%3===0)S.combo=Math.min(8,S.combo+1);
    S.maxCombo=Math.max(S.maxCombo,S.combo);
    live(t('Correct','صحيح')+' +'+points+' · '+S.caught+'/2');
    if(S.caught===2){S.wave++;wave()}
 }else miss(t('Missed. Find the matching fix.','لم تصب الهدف. اختر الحل المناسب.'));
 hud();draw()
}
function act(block,auto=false,index=0){
 if(!running||paused||!S.list.length)return;
 const item=S.list.splice(index,1)[0],right=!!item.r===block;
 burst(W/2,packetY(item),right);
 if(right){
   S.hits++;
   if(!auto){S.combo=Math.max(S.combo,Math.min(12,1+Math.floor(S.hits/3)));S.maxCombo=Math.max(S.maxCombo,S.combo)}
   const points=auto?5:S.combo*10;S.score+=points;
   if(!auto&&S.wave<10&&S.hits>=S.wave*7)S.wave++;
   live('+'+points+' · '+item.w);
 }else miss(t('−1 life. ','خسرت محاولة. ')+item.w);
 if(motion.matches&&!S.list.length&&running)spawn();
 hud();draw()
}
function packetY(p){return motion.matches?H*.47:H*(.21+.57*(p.y+40)/470)}
function update(dt){
 clock+=dt;cool=Math.max(0,cool-dt);
 if(running&&!rr){
  S.t+=dt;S.spawn-=dt;if(S.spawn<=0)spawn();
  for(let j=S.list.length-1;j>=0&&running;j--){
    let item=S.list[j];item.y+=dt*item.v;
    if(item.y>430)act(false,true,j)
  }
 }
 for(const p of parts){p.x+=dt*p.vx;p.y+=dt*p.vy;p.life-=dt*1.55}
 parts=parts.filter(p=>p.life>0);
}
function draw(){
 if(!W||!H)return;
 g.clearRect(0,0,W,H);
 g.save();g.globalCompositeOperation='lighter';
 for(let j=0;j<850;j++){
   let a=j*2.39996+clock*.055,r=(j%100)/100,rx=.14+.59*r,ry=.16+.57*r;
   let x=W*(.5+Math.cos(a)*rx),y=H*(.5+Math.sin(a)*ry);
   g.fillStyle=j%3?'#ff1966':'#ff8848';g.globalAlpha=.1+.38*r;g.fillRect(x,y,1.4,1.4)
 }
 for(let k=0;k<30;k++){
  let radius=H*(.34+k*.007),angle=k*.28+clock*.15;
  g.strokeStyle=k%2?'#fe2485':'#ff5738';g.globalAlpha=.065+(k%5)*.03;g.lineWidth=k%5?.8:2;
  g.beginPath();g.ellipse(W/2,H/2,radius*1.33,radius*.82,-.28,angle,angle+2.8);g.stroke()
 }
 for(let k=0;k<200;k++){
   const x=W*(.5+Math.sin(21.77*k)*(.19+.31*(k%41)/41)),y=((k*97+clock*(70+11*(k%13)))%(H+80))-40;
   g.globalAlpha=.06+.48*(k%7)/7;g.fillStyle=k%2?'#ff2492':'#ff652e';g.fillRect(x,y,k%4===0?2:1,3+13*(k%11)/11)
 }
 // Three curved traces on each side follow the incoming statement.
 const target=running&&!rr&&S.list.length?packetY(S.list[0]):H*.5;
 for(const sign of [-1,1])for(let j=0;j<36;j++){
   const center=W*.5,edge=center+sign*W*(.47+.03*Math.sin(j*.35+clock));
   const bow=center+sign*W*(.26+.07*Math.cos(clock+j*.22));
   const rise=target+H*.13*Math.sin(clock*.93+j*.17);
   g.strokeStyle=sign<0?'#ff188c':'#ff4e23';g.lineWidth=j%8?.65:1.3;g.globalAlpha=.17;
   g.beginPath();g.moveTo(edge,-5);g.bezierCurveTo(bow,H*.45,edge,rise,center+sign*W*.33,H+10);g.stroke();
   const u=(clock*(.22+.03*(j%7))+j*.345)%1,v=1-u;
   const x=v*v*v*edge+3*v*v*u*bow+3*v*u*u*edge+u*u*u*(center+sign*W*.33);
   const y=-5*v*v*v+3*v*v*u*H*.45+3*v*u*u*rise+u*u*u*(H+10);
   g.fillStyle=sign<0?'#ff5ac5':'#ff9035';g.globalAlpha=.9;g.fillRect(x,y,2,4)
 }
 if(running&&!paused){
  if(rr){
    position();g.globalAlpha=.9;g.strokeStyle='#ffbd9b';g.lineWidth=1.6;g.beginPath();g.arc(aim.x,aim.y,Math.min(80,W*.23)*(cool?.45+cool:1),0,Math.PI*2);g.stroke();
  }else{
    const p=S.list[0];
    g.globalAlpha=1;g.shadowBlur=14;g.shadowColor='#ff4417';g.fillStyle='#ff6343';g.fillRect(0,H*.94,W,2);g.shadowBlur=0;
    if(packet!==p){
      packet=p;targets.replaceChildren();
      if(p){
       const el=document.createElement('div');el.className='packet';el.innerHTML=p.t.replace(/\b(CREATE|UNIQUE|INDEX|CONCURRENTLY|ALTER TABLE|SET|ADD|DROP|VALIDATE|NOT VALID|REFERENCES|ON)\b/g,'<b>$1</b>');
       targets.append(el)
      }
    }
    if(p){
      const box=targets.firstChild;
      box.style.top=Math.max(box.offsetHeight*.5+6,Math.min(H*.94-box.offsetHeight*.5,packetY(p)))+'px';
      const elapsed=Math.min(1,(p.y+40)/470);
      g.globalAlpha=.65;g.fillStyle='#ff9b6b';g.fillRect(W*elapsed/2,H*.94-4,W*(1-elapsed),3)
    }
    for(let j=0;j<S.list.length;j++){
     const y=packetY(S.list[j]);
     g.fillStyle=j?'#ff65bd':'#ffb499';g.fillRect(0,y,12,4);g.fillRect(W-12,y,12,4)
    }
  }
 }
 for(let p of parts){g.globalAlpha=p.life;g.fillStyle=p.color;g.fillRect(p.x,p.y,3,4)}
 g.restore()
}
function tick(now){
 const dt=last?Math.min(.06,(now-last)/1000):0;last=now;update(dt);draw();
 if(running||!S.over)raf=requestAnimationFrame(tick)
}
function sync(){
 cancelAnimationFrame(raf);last=0;if(motion.matches){cool=0;parts=[]}if(motion.matches&&running&&!rr&&!S.list.length)spawn();
 draw();if(!document.hidden&&visible&&!paused&&!motion.matches&&!S.over)raf=requestAnimationFrame(tick)
}
function size(){
 W=field.clientWidth;H=field.clientHeight;dpr=Math.min(devicePixelRatio,2);
 cv.width=W*dpr;cv.height=H*dpr;g.setTransform(dpr,0,0,dpr,0,0);aim={x:W/2,y:H/2};draw()
}
$('#start').onclick=start;$('#pause').onclick=toggle;
if(rr){
 $('#throw').onclick=()=>attempt();
 field.onpointermove=e=>{if(!running||paused)return;const r=field.getBoundingClientRect();aim={x:e.clientX-r.left,y:e.clientY-r.top};if(motion.matches)draw()};
 cv.onclick=e=>{const r=cv.getBoundingClientRect();aim={x:e.clientX-r.left,y:e.clientY-r.top};attempt()}
}else{
 $('#pass').onclick=()=>act(false);$('#block').onclick=()=>act(true);
 cv.onclick=e=>act(e.clientX-cv.getBoundingClientRect().left>W/2)
}
addEventListener('keydown',e=>{
 if(e.ctrlKey||e.altKey||e.metaKey)return;const k=e.key.toLowerCase();
 if(k==='enter'&&(!running||paused)&&!e.target.closest('a')){e.preventDefault();start();return}
 if(!running)return;
 if(k==='p'||k==='escape'){e.preventDefault();toggle();return}
 if(paused)return;
 if(!rr&&['arrowleft','arrowright','a','d'].includes(k)){e.preventDefault();if(!e.repeat)act(k==='d'||k==='arrowright');return}
 if(!rr)return;
 if(k===' '&&!e.target.closest('.token,#pause')){e.preventDefault();attempt();return}
 const dir={a:[-1,0],arrowleft:[-1,0],d:[1,0],arrowright:[1,0],w:[0,-1],arrowup:[0,-1],s:[0,1],arrowdown:[0,1]}[k];
 if(dir){e.preventDefault();aim.x=Math.max(0,Math.min(W,aim.x+dir[0]*24));aim.y=Math.max(0,Math.min(H,aim.y+dir[1]*24));if(motion.matches)draw()}
});
reset();size();actions();sync();
new ResizeObserver(size).observe(field);
new IntersectionObserver(([e])=>{visible=e.isIntersecting;sync()}).observe(field);
document.addEventListener('visibilitychange',sync);motion.addEventListener('change',sync);
window.__LW={act:rr?action=>{if(action==='throw')attempt()}:act,start,state:()=>S};
