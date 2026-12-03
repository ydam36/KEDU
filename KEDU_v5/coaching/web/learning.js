/* Learner actions are stored separately from original assessment records. */
(() => {
  'use strict';
  const $=id=>document.getElementById(id),n=(tag,t,cls)=>{const e=document.createElement(tag);if(t!==undefined)e.textContent=t;if(cls)e.className=cls;return e;};
  const add=(p,...items)=>{items.forEach(x=>p.append(x));return p;};
  const button=(label,fn)=>{const b=n('button',label,'button secondary small');b.type='button';b.onclick=fn;return b;};
  const empty=()=>({events:[],clarifications:[],practices:[]});
  const uid=()=>crypto.randomUUID?crypto.randomUUID():'10000000-1000-4000-8000-100000000000'.replace(/[018]/g,c=>(c^crypto.getRandomValues(new Uint8Array(1))[0]&15>>c/4).toString(16));
  const pending=new Set(),cache={},sessions={};let config=null,report=null,effective=null,bundle=empty(),english=true;
  const editable=()=>report&&report.audit.mode!=='legacy';
  const summaryName={hint_acknowledged:'힌트 확인했다고 표시',example_opened:'수정 예시 열기',source_focused:'원문 위치 확인',concept_opened:'어휘 복습 펼치기',english_toggled:'영어 도움말 변경'};
  function applyEnglish(){document.body.classList.toggle('hide-english',!english);$('english-toggle').checked=english;}
  function init(options){config=options;try{english=localStorage.getItem('kedu.english')!=='off';}catch{}applyEnglish();
    $('english-toggle').onchange=()=>{english=$('english-toggle').checked;applyEnglish();try{localStorage.setItem('kedu.english',english?'on':'off');}catch{}if(editable())record('english_toggled','report',report.attempt_id,english);};
  }
  async function record(kind,target_kind,target_id,enabled=null){
    if(!editable())return;const id=report.attempt_id,payload={kind,target_kind,target_id,enabled};
    const work=(async()=>{try{
      let item;if(config.preview)item={id:uid(),attempt_id:id,kind:'interaction',created_at:new Date().toISOString(),payload};
      else item=(await config.request('attempts/'+id+'/events',{method:'POST',body:JSON.stringify({event_id:uid(),...payload})})).activity;
      const target=cache[id]||(cache[id]=empty());target.events.push(item);if(report?.attempt_id===id){bundle=target;renderActivity();}
    }catch{config.notify('일부 학습 활동 기록을 저장하지 못했습니다. 원문과 평가 결과는 유지됩니다.',true);}})();
    pending.add(work);try{await work;}finally{pending.delete(work);}
  }
  function focusSource(quotes,kind,id){
    const raw=report.original_text,ranges=[];
    for(const quote of quotes.filter(Boolean)){let start=0,index;while((index=raw.indexOf(quote,start))!==-1){ranges.push([index,index+quote.length]);start=index+quote.length;}}
    ranges.sort((a,b)=>a[0]-b[0]);const merged=[];for(const r of ranges){const last=merged.at(-1);if(last&&r[0]<=last[1])last[1]=Math.max(last[1],r[1]);else merged.push(r.slice());}
    const p=$('preserved-original');p.replaceChildren();let at=0;for(const [start,end] of merged){p.append(document.createTextNode(raw.slice(at,start)));p.append(n('mark',raw.slice(start,end)));at=end;}p.append(document.createTextNode(raw.slice(at)));
    $('source-location-note').textContent=merged.length?(merged.length>1?'같은 표현이 여러 곳에 있어 '+merged.length+'곳을 함께 표시했어요.':'수정 대상이 있는 원문 위치를 표시했어요.'):'일치하는 표현을 찾지 못했어요. 원문을 직접 확인해 주세요.';
    $('original-details').open=true;$('original-details').scrollIntoView({behavior:'smooth',block:'center'});p.tabIndex=-1;p.focus({preventScroll:true});record('source_focused',kind,id);
  }
  function unanswered(correctionId){return bundle.clarifications.some(x=>x.payload.correction_id===correctionId&&x.resolution?.status!=='resolved');}
  function focusItems(){
    const items=effective.analysis.corrections.filter(c=>c.kind!=='style').sort((a,b)=>Number(unanswered(b.id))-Number(unanswered(a.id)));
    const chosen=[],codes=new Set();for(const c of items){if(codes.has(c.error_code))continue;codes.add(c.error_code);chosen.push({type:'correction',id:c.id,label:unanswered(c.id)?'말하려던 뜻 확인':c.kind==='uncertain'?'의미 확인':c.hint,quote:c.original});if(chosen.length===3)break;}
    for(const g of effective.task.goals){if(chosen.length===3)break;const check=effective.analysis.checks.find(c=>c.goal_id===g.id);if(check?.result==='X'&&(g.domain==='writing'||!chosen.length))chosen.push({type:'goal',id:g.id,label:g.label,quote:check.evidence[0]||''});}
    return chosen;
  }
  function drawFocus(){const root=$('focus-list');root.replaceChildren();const items=focusItems();
    if(!items.length){root.append(n('p','먼저 고칠 항목이 따로 지정되지 않았어요. 과제 조건과 다음 행동을 확인해 보세요.'));return;}
    items.forEach(item=>{const row=add(n('div',undefined,'focus-item'),n('strong',item.label));if(item.quote)row.append(n('p',item.quote,'focus-quote'));row.append(button('원문에서 보기',()=>focusSource([item.quote],item.type,item.id)));root.append(row);});
  }
  function renderClarifications(c,box){box.replaceChildren();const entries=bundle.clarifications.filter(x=>x.payload.correction_id===c.id);
    entries.forEach(x=>{const row=n('div',undefined,'intent-message');add(row,n('strong',x.resolution?.status==='resolved'?'교사가 응답했어요':'확인 필요 · 의미 확인 요청'),n('p',x.payload.message));if(x.resolution)add(row,n('p','교사: '+x.resolution.response),n('p',x.resolution.status==='resolved'?'해결로 기록됨':'추가 설명이 필요해요','muted'));else row.append(n('p',config.preview?'파일 시연 안에 기록했어요. 실제 교사에게 전송되지는 않습니다.':'교사 검토 목록에 전달했습니다. 바로 재채점하지 않으며, 다음 재작성 분석에 설명을 함께 전달합니다.','muted'));box.append(row);});
    const card=box.closest('[data-correction-id]');card.classList.toggle('meaning-pending',unanswered(c.id));
    const tag=card.querySelector('.correction-head .tag');if(unanswered(c.id))tag.textContent='확인 필요 · 의미 확인 중';
  }
  function clarifyControls(c,card){
    const actions=n('div',undefined,'learning-actions');actions.append(button('원문에서 보기',()=>focusSource([c.original],'correction',c.id)));
    const acknowledged=bundle.events.some(e=>e.payload.kind==='hint_acknowledged'&&e.payload.target_id===c.id);
    const ack=button(acknowledged?'힌트 확인 표시됨':'힌트 확인했어요',async()=>{await record('hint_acknowledged','correction',c.id);ack.textContent='힌트 확인 표시됨';ack.disabled=true;});ack.disabled=acknowledged||!editable();actions.append(ack);card.querySelector('.correction-grid').after(actions);
    const d=add(n('details',undefined,'intent-form'),n('summary','제가 말하려던 뜻과 달라요'));
    const label=n('label','말하려던 뜻을 적어 주세요. 한국어나 익숙한 언어로 적어도 돼요.'),input=n('textarea');input.rows=2;input.maxLength=1500;input.setAttribute('aria-label','말하려던 뜻: '+c.original);label.append(input);d.append(label);
    const message=n('p',undefined,'muted');let draftId=null;
    const send=button('교사에게 의미 확인 요청',async()=>{const value=input.value.trim();if(!value){message.textContent='말하려던 뜻을 먼저 입력하세요.';return;}send.disabled=true;const attempt=report.attempt_id;draftId=draftId||uid();try{
      if(config.preview){bundle.clarifications.push({id:draftId,attempt_id:attempt,kind:'clarification',created_at:new Date().toISOString(),payload:{correction_id:c.id,message:value}});cache[attempt]=bundle;}
      else{await flush();const result=await config.request('attempts/'+attempt+'/clarifications',{method:'POST',body:JSON.stringify({request_id:draftId,correction_id:c.id,message:value})});bundle=result.bundle;cache[attempt]=bundle;}
      input.value='';draftId=null;message.textContent='요청 내용을 기록했어요. 처음 평가와 원문은 그대로 보존됩니다.';renderClarifications(c,messages);drawFocus();renderActivity();
    }catch(e){message.textContent=e.message;}finally{send.disabled=false;}});
    input.addEventListener('input',()=>{draftId=null;});send.disabled=!editable();add(d,send,message);const messages=n('div',undefined,'intent-messages');card.append(d,messages);renderClarifications(c,messages);
  }
  function practiceBox(){const root=$('practice-content');root.replaceChildren();const concepts=report.analysis.concepts;
    if(!concepts.length){root.append(n('p','어휘 복습 단어가 있는 결과에서 연습할 수 있어요.','muted'));return;}
    const select=n('select');select.id='practice-term';concepts.forEach(c=>{const o=n('option',c.term);o.value=c.term;select.append(o);});
    const termLabel=n('label','연습할 단어');termLabel.htmlFor=select.id;const prompt=n('p',undefined,'task-instruction');
    const input=n('textarea');input.id='practice-text';input.rows=3;input.maxLength=1500;const label=n('label','이 단어로 새로운 문장을 써 보세요.');label.htmlFor=input.id;
    const explanation=n('p',report.audit.mode==='ai'?'별도의 AI 분석을 요청합니다. 모델 호출 비용이 발생하며 원래 과제 점수에는 포함되지 않습니다.':'지금은 문장을 기록하고 검토 대기로 남깁니다. 자동 정오 판정은 하지 않습니다.','muted small-text');
    const result=n('div');let submissionId=null;
    const update=()=>{const c=concepts.find(x=>x.term===select.value);prompt.textContent='이번에 연습할 뜻: '+c.meaning;submissionId=null;};select.onchange=update;input.oninput=()=>{submissionId=null;};update();
    const send=button(report.audit.mode==='ai'?'새 문장 AI로 확인하기':'연습 문장 기록하기',async()=>{const value=input.value.trim();if(!value){result.textContent='연습할 문장을 입력해 주세요.';return;}send.disabled=true;result.textContent='연습 내용을 기록하고 있어요…';submissionId=submissionId||uid();try{await flush();const attempt=report.attempt_id;
      if(config.preview){const concept=concepts.find(c=>c.term===select.value);bundle.practices.push({id:submissionId,attempt_id:attempt,kind:'practice',created_at:new Date().toISOString(),payload:{term:select.value,text:value,report:{analysis:{checks:[{result:'확인 필요',feedback:'파일 시연에서는 새로운 문장을 채점하지 않습니다. 교사 검토가 필요해요.'}]},audit:{mode:'checklist',api_called:false},practice_context:{original_assessment_unchanged:true,matches_shown_example:concept.examples.some(x=>x.sentence.replace(/\s/g,'')===value.replace(/\s/g,'')),events_before_submit:JSON.parse(JSON.stringify(bundle.events))}}}});cache[attempt]=bundle;}
      else{const output=await config.request('attempts/'+attempt+'/practice',{method:'POST',body:JSON.stringify({submission_id:submissionId,term:select.value,text:value})});bundle=output.bundle;cache[attempt]=bundle;}
      input.value='';submissionId=null;result.textContent='선택 연습을 별도로 기록했어요. 원래 과제 결과는 바뀌지 않았어요.';renderPracticeHistory();renderActivity();
    }catch(e){result.textContent=e.message;}finally{send.disabled=false;}});send.disabled=!editable();add(root,termLabel,select,prompt,label,input,explanation,send,result);
    const history=n('div');history.id='practice-history';root.append(history);renderPracticeHistory();
  }
  function renderPracticeHistory(){const root=$('practice-history');if(!root)return;root.replaceChildren();bundle.practices.forEach(entry=>{const p=entry.payload,check=p.report.analysis.checks[0],review=entry.teacher_review,status=review?.result||check?.result||'확인 필요';
    const box=add(n('article',undefined,'practice-entry'),n('strong',p.term+' · '+(review?'교사 검토':'연습 결과')+' '+status),n('p',p.text,'quote'),n('p',review?.feedback||check?.feedback||'교사 확인이 필요해요.'));
    if(p.report.practice_context?.matches_shown_example)box.append(n('p','제시된 예문과 같은 문장입니다. 새로운 상황에서의 사용 여부는 별도 문장으로 확인해 보세요.','muted'));
    box.append(n('p','원래 과제 점수에 포함되지 않는 선택 연습','muted small-text'));root.append(box);
  });}
  function renderActivity(){const root=$('activity-summary');if(!root)return;root.replaceChildren();const counts={};bundle.events.forEach(e=>counts[e.payload.kind]=(counts[e.payload.kind]||0)+1);
    for(const [kind,count] of Object.entries(counts))root.append(n('p',summaryName[kind]+': '+count+'회'));
    root.append(n('p','의미 확인 요청: '+bundle.clarifications.length+'건 · 새 문장 연습: '+bundle.practices.length+'건'));
    const previous=report.audit.support_before_rewrite;
    if(previous){const d=add(n('details'),n('summary','이번 재작성 전에 사용한 피드백'));d.append(n('p','이전 글의 활동 '+(previous.events||[]).length+'건 · 의미 확인 '+(previous.clarifications||[]).length+'건 · 선택 연습 '+(previous.practices||previous.practice_records||[]).length+'건'));
      (previous.clarifications||[]).forEach(x=>d.append(n('p','이전 의미 확인: '+x.payload.message)));
      (previous.practices||previous.practice_records||[]).forEach(x=>d.append(n('p','이전 선택 연습: '+(x.payload?.text||x.text))));root.append(d);}
    root.append(n('p',config.preview?'시연 기록은 이 창에서만 유지됩니다. JSON으로 내려받아 보관할 수 있습니다.':'활동 기록은 교사가 피드백 사용 과정을 확인하도록 저장됩니다.','muted'));
    root.append(n('p','열람·클릭과 자가 확인 기록은 이해도나 실력 향상 점수가 아닙니다. 기록되지 않은 외부 도움의 여부도 알 수 없습니다.','muted'));
  }
  function enhance(raw,view,activity){report=raw;sessions[raw.attempt_id]=raw.session_id;effective=view;bundle=activity||cache[raw.attempt_id]||empty();cache[raw.attempt_id]=bundle;
    drawFocus();const focused=new Set(focusItems().filter(x=>x.type==='correction').map(x=>x.id));
    document.querySelectorAll('[data-goal-id]').forEach(row=>{const check=view.analysis.checks.find(x=>x.goal_id===row.dataset.goalId);if(check?.evidence.length)row.querySelector('.check-feedback').append(button('원문에서 보기',()=>focusSource(check.evidence,'goal',check.goal_id)));});
    document.querySelectorAll('[data-correction-id]').forEach(card=>{const c=view.analysis.corrections.find(x=>x.id===card.dataset.correctionId);clarifyControls(c,card);const example=card.querySelector('.correction-toggle');example.addEventListener('click',()=>{if(example.getAttribute('aria-expanded')==='true')record('example_opened','correction',c.id);});
      if(!focused.has(c.id)){const parent=card.parentElement;let extra=parent.querySelector('.other-corrections');if(!extra){extra=add(n('details',undefined,'other-corrections'),n('summary','다른 수정 제안 더 보기'));parent.append(extra);}extra.append(card);}
    });
    document.querySelectorAll('[data-term]').forEach(d=>d.addEventListener('toggle',()=>{if(d.open)record('concept_opened','concept',d.dataset.term);}));
    practiceBox();renderActivity();applyEnglish();
  }
  async function flush(){await Promise.allSettled([...pending]);}
  window.KEDULearning={init,enhance,flush,snapshot:()=>JSON.parse(JSON.stringify(bundle)),history:()=>Object.entries(cache).filter(([id])=>sessions[id]===report?.session_id).map(([attempt_id,activity])=>({attempt_id,activity})),record};
})();
