'use strict';
const menu=$('.menu');function navToggle(open){menu.setAttribute('aria-expanded',open);$('#nav').classList.toggle('open',open)}
menu.onclick=()=>navToggle(!$('#nav').classList.contains('open'));
$('#nav').onclick=()=>navToggle(false);document.addEventListener('keydown',e=>{if(e.key==='Escape'&&$('#nav').classList.contains('open')){navToggle(false);menu.focus()}});
const choices=[...document.querySelectorAll('.choices button')];
function pick(btn){for(const b of choices){const on=b===btn;b.setAttribute('aria-pressed',on);document.getElementById(b.getAttribute('aria-controls')).hidden=!on}}
choices.forEach(b=>b.onclick=()=>pick(b));
function deepLink(){const b=choices.find(b=>['#'+b.id,'#'+b.getAttribute('aria-controls')].includes(location.hash));if(b){pick(b);b.scrollIntoView({block:'center'})}}
addEventListener('hashchange',deepLink);deepLink();
document.querySelectorAll('.copy').forEach(btn=>btn.onclick=async()=>{
 const code=btn.previousElementSibling;
 let ok=false;
 try{await navigator.clipboard.writeText(code.innerText);ok=true}catch{
 const range=document.createRange();range.selectNodeContents(code);const selection=getSelection();selection.removeAllRanges();selection.addRange(range);
 try{ok=document.execCommand('copy')}catch{}if(ok)selection.removeAllRanges();
 }
 const prev=btn.querySelector('svg');if(!prev)return;
 btn.classList.add('done');btn.setAttribute('aria-live','polite');btn.textContent=ok?t('Copied','تم النسخ'):t('Select & copy','انسخ النص');
 setTimeout(()=>{btn.replaceChildren(prev);btn.classList.remove('done')},1800)
});
