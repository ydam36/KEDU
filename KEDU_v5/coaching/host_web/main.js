'use strict';
const $=id=>document.getElementById(id);let state=null,busy=false;
const decisions={approve:'승인',regenerate:'재생성',abort:'중단',stop_for_review:'검토를 위해 중단'};
const el=(tag,text,p)=>{const e=document.createElement(tag);if(typeof text==='string'||typeof text==='number')e.textContent=text;if(p)p.append(e);return e;};
function button(p,text,fn){const b=el('button',text,p);b.onclick=fn;return b;}
function paragraph(p,t){if(typeof t==='string')el('p',t,p);}
function task(p,t,inputs){for(const i of t.items||[]){el('h3','쓰기 과제',p);for(const k of ['stimulus','instruction','response_format'])paragraph(p,i[k]);if(inputs){let a=el('textarea',undefined,p);a.rows=8;a.setAttribute('aria-label','나의 글');inputs.push([i.item_id,a]);}}}
async function api(path,body){const r=await fetch(path,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});const d=await r.json();if(!r.ok){if(d.detail?.session_id)sessionStorage.setItem('sid',d.detail.session_id);throw Error(typeof d.detail==='string'?d.detail:'처리하지 못했습니다. 입력 내용과 서버 상태를 확인하세요.');}return d;}
async function run(fn){if(busy)return;busy=true;$('notice').textContent='처리 중입니다. 잠시 기다려 주세요.';try{await fn();$('notice').textContent='';}catch(e){$('notice').textContent=e.message;}finally{busy=false;}}
async function list(){const ids=await api('/api/sessions');$('sessions').replaceChildren();ids.forEach(id=>{const o=el('option',id,$('sessions'));o.value=id;});if(state)$('sessions').value=state.session_id;}
function send(response){run(async()=>{render(await api('/api/sessions/'+state.session_id+'/reply',{interrupt_id:state.interrupt.id,response}));await list();});}
async function rewrite(text){const out=await api('/api/sessions/'+state.session_id+'/coaching',{text});sessionStorage.setItem('kedu.owner.'+out.report.session_id,out.owner_token);sessionStorage.setItem('kedu.last',JSON.stringify({id:out.report.attempt_id,sid:out.report.session_id}));location.assign('/coaching/');}
function render(s){
  state=s;sessionStorage.setItem('sid',s.session_id);const p=$('progress');p.replaceChildren();el('h3','학습 진행',p);paragraph(p,`${s.learner_id} · 교재 ${s.level||'선택 전'}`);paragraph(p,`완료한 학습 목표 ${s.completed.length}개`);
  for(const o of s.plan?.objectives||[])paragraph(p,(s.completed.includes(o.objective_id)?'✓ ':'○ ')+o.title);
  const a=$('action');a.replaceChildren();const q=s.interrupt?.payload;
  $('heading').textContent=q?.actor==='teacher'?'교사 검토':q?.type==='learner_response'?'오늘의 쓰기 과제':q?.type==='learner_review'?'학습 결과 확인':'교재 쓰기 학습';
  if(q){
    paragraph(a,q.message);
    if(q.type==='learner_response'){const inputs=[];task(a,q.task,inputs);button(a,'답변 제출',()=>send({answers:Object.fromEntries(inputs.map(([id,v])=>[id,v.value]))}));}
    else if(q.type==='learner_review'){paragraph(a,'아래의 영역별 결과와 복습 내용을 확인해 주세요.');button(a,'복습 완료',()=>send({confirmed:true}));}
    else{
      if(q.task)task(a,q.task);
      if(q.validation_error)paragraph(a,typeof q.validation_error==='string'?q.validation_error:'검토 항목을 확인해 주세요.');
      if(q.evaluation)KEDUResults.download(a,'평가 원본 JSON 저장',q.evaluation);
      if(q.explanation)KEDUResults.download(a,'복습 원본 JSON 저장',q.explanation);
      if(q.report)KEDUResults.download(a,'보고서 원본 JSON 저장',q.report);
      const reason=el('textarea',undefined,a);reason.rows=2;reason.placeholder='교사 검토 의견';
      for(const d of q.allowed_decisions||[])button(a,decisions[d]||'검토 처리',()=>send({decision:d,reason:reason.value}));
    }
  }else{paragraph(a,s.finished?'학습을 마쳤습니다. 결과를 확인하세요.':'저장된 단계에서 이어서 진행할 수 있습니다.');if(s.next_nodes?.length)button(a,'중단된 단계 다시 실행',()=>run(async()=>render(await api('/api/sessions/'+s.session_id+'/retry',{}))));}
  const e=$('evaluation');e.hidden=!s.evaluation?.status;if(!e.hidden)KEDUResults.render(e,s,q?.type==='learner_review'?(s.review||q.review):null,rewrite);
  const h=$('history');h.replaceChildren();h.hidden=!s.history?.length;if(!h.hidden){const d=el('details',undefined,h);el('summary','보존된 평가 이력',d);const t=el('table',undefined,d);s.history.forEach((x,i)=>{const tr=el('tr',undefined,t);[i+1,x.mode==='summative'?'종합 평가':'연습',x.score??'미판정'].forEach(v=>el('td',v,tr));});paragraph(d,'이전 수치 점수는 보존됩니다. 다른 과제의 점수 차이를 곧바로 실력 향상으로 해석하지 않습니다.');}
  const r=$('report');r.replaceChildren();r.hidden=!s.report?.report_id;if(!r.hidden){el('h2','종합평가 보고서',r);for(const [key,title] of [['strengths','잘한 점'],['improvements','확인할 점'],['next_steps','다음 학습']]){el('h3',title,r);(s.report.narrative?.[key]||[]).forEach(x=>paragraph(r,x));}if(s.finished&&s.report.status==='approved')for(const kind of ['pdf','json']){const link=el('a',kind.toUpperCase()+' 내려받기 ',r);link.href='/api/sessions/'+s.session_id+'/report/'+kind;}}
}
$('start').onclick=()=>run(async()=>{render(await api('/api/sessions',{instruction:$('instruction').value,learner_id:$('learner').value}));await list();});
$('load').onclick=()=>run(async()=>{if($('sessions').value)render(await api('/api/sessions/'+$('sessions').value));});
run(async()=>{await list();const sid=sessionStorage.getItem('sid');if(sid&&Array.from($('sessions').options).some(o=>o.value===sid))render(await api('/api/sessions/'+sid));});
