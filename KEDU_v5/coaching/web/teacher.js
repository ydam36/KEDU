(() => {
  'use strict';
  const $=id=>document.getElementById(id);
  let current=null;
  const n=(tag,text,cls)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=String(text);if(cls)e.className=cls;return e;};
  const add=(e,...children)=>{children.forEach(c=>e.append(c));return e;};
  function notice(message,error=false){$('teacher-notice').hidden=!message;$('teacher-notice').textContent=message;$('teacher-notice').classList.toggle('error',error);}
  async function api(path,options={}){if(window.KEDU_TEACHER_PREVIEW){if(options.method)throw new Error('교사 화면 미리보기에서는 저장하지 않습니다.');const data=window.KEDU_TEACHER_PREVIEW;if(path==='queue')return {items:[{attempt_id:data.report.attempt_id,title:data.report.task.title,created_at:data.report.created_at,review_count:0,pending_clarifications:data.activity.clarifications.length,practice_count:data.activity.practices.length}]};return JSON.parse(JSON.stringify(data));}const r=await fetch('./api/teacher/'+path,{...options,headers:{'Content-Type':'application/json','X-KEDU-Teacher-Token':$('teacher-token').value}});const body=await r.json();if(!r.ok)throw new Error(typeof body.detail==='string'?body.detail:'검토 내용을 확인하세요.');return body;}
  function select(options,value){const e=n('select');options.forEach(([id,label])=>{const o=n('option',label);o.value=id;e.append(o);});e.value=value;return e;}
  function field(label,input){return add(n('label',label),input);}
  async function loadQueue(){try{const data=await api('queue');$('queue').replaceChildren();data.items.forEach(item=>{const b=n('button',`${item.title}\n${new Date(item.created_at).toLocaleString('ko-KR')} · ${item.review_count?'검토 기록 있음':'검토 전'} · 의미 확인 ${item.pending_clarifications||0}건 · 연습 ${item.practice_count||0}건`);b.onclick=()=>open(item.attempt_id);$('queue').append(add(n('li',undefined,'queue-item'),b));});notice(data.items.length?'검토할 글을 선택하세요.':'아직 제출된 글이 없습니다.');}catch(e){notice(e.message,true);}}
  async function open(id){try{
    const data=await api('attempts/'+id);current=data.report;const root=$('teacher-details');root.replaceChildren();
    const header=add(n('div',undefined,'card'),n('h2',current.task.title),n('p',current.audit.label,'tag subtle'),n('p',current.task.instruction,'task-instruction'),n('h3','학습자 원문'),n('p',current.original_text,'preserved-text'));root.append(header);
    const activity=data.activity||{events:[],clarifications:[],practices:[]};
    const learning=add(n('section',undefined,'card'),n('h2','학습자의 의미 확인과 선택 연습'));
    learning.append(n('p','의미 확인 요청은 해당 수정 제안과 함께 검토하세요. 원래 과제의 목표 판정과 수정 제안은 아래에서 별도로 수정합니다.','activity-warning'));
    activity.clarifications.forEach(entry=>{const c=current.analysis.corrections.find(x=>x.id===entry.payload.correction_id);const answer=entry.resolution;
      const status=select([['','응답 상태 선택'],['needs_more_info','추가 설명 요청'],['resolved','의미 확인 해결']],answer?.status||'');status.dataset.clarification=entry.id;
      const response=n('textarea');response.rows=3;response.maxLength=2000;response.value=answer?.response||'';response.dataset.clarificationResponse=entry.id;
      learning.append(add(n('div',undefined,'review-control teacher-intent'),n('h3','학습자의 의미 확인 요청'),n('p',c?.original||'원문 확인','quote'),n('p',entry.payload.message),field('응답 상태',status),field('학습자에게 보낼 설명',response)));
    });
    activity.practices.forEach(entry=>{const p=entry.payload,check=p.report.analysis.checks[0],prior=entry.teacher_review;
      const value=select([['','검토 대기'],['O','O · 문맥에 맞음'],['X','X · 다시 확인'],['확인 필요','확인 필요']],prior?.result||'');value.dataset.practice=entry.id;
      const response=n('textarea');response.rows=2;response.maxLength=2000;response.value=prior?.feedback||'';response.dataset.practiceResponse=entry.id;
      const block=add(n('div',undefined,'review-control'),n('h3',p.term+' · 별도 문장 연습'),n('p',p.text,'quote'),n('p','연습 초안: '+(check?.result||'확인 필요')+' · '+(check?.feedback||'')),field('선택 연습의 교사 판단',value),field('연습 피드백',response));
      if(p.report.practice_context?.matches_shown_example)block.append(n('p','제시 예문과 같은 문장입니다. 독립적인 새 문장 사용으로 해석하지 마세요.','activity-warning'));learning.append(block);
    });
    if(!activity.clarifications.length&&!activity.practices.length)learning.append(n('p','아직 의미 확인 요청이나 선택 연습이 없습니다.','muted'));root.append(learning);
    const log=add(n('details',undefined,'card'),n('summary','피드백 사용 기록 '+activity.events.length+'건'),n('p','열람·클릭과 자가 확인은 이해도·독립 수행·실력 향상의 증거가 아닙니다.','activity-warning'));
    const labels={hint_acknowledged:'힌트 확인 자가 표시',example_opened:'수정 예시 열기',source_focused:'원문 위치 확인',concept_opened:'어휘 복습 펼치기',english_toggled:'영어 도움말 변경'};
    activity.events.forEach(e=>log.append(n('p',new Date(e.created_at).toLocaleString('ko-KR')+' · '+labels[e.payload.kind]+' · '+(e.payload.kind==='english_toggled'?(e.payload.enabled?'켜기':'끄기'):e.payload.target_kind==='correction'?(current.analysis.corrections.find(c=>c.id===e.payload.target_id)?.original||'수정 제안'):e.payload.target_kind==='goal'?(current.task.goals.find(g=>g.id===e.payload.target_id)?.label||'목표'):e.payload.target_id),'activity-entry')));root.append(log);
    const audit=add(n('details',undefined,'card'),n('summary','연구용 실행 정보'),n('p','모델: '+(current.audit.provider_model||'호출 없음')),n('p','프롬프트 버전: '+(current.audit.prompt_version||'기존 기록')),n('p','프롬프트 해시: '+(current.audit.system_sha256||'기존 기록에 없음')),n('p','참조 자료: '+current.sources.length+'건'));
    const exportButton=n('button','이 글의 검토·활동 JSON 저장','button secondary');exportButton.onclick=()=>{const u=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));const a=n('a');a.href=u;a.download='K-EDU_teacher_record.json';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);};audit.append(exportButton);root.append(audit);
    const goals=add(n('section',undefined,'card'),n('h2','목표별 판단'));const merged=(field,id)=>Array.from(new Map(data.teacher_reviews.flatMap(v=>v[field]||[]).map(v=>[v[id],v])).values());const latest={goal_reviews:merged('goal_reviews','goal_id'),correction_reviews:merged('correction_reviews','correction_id'),rubric_scores:merged('rubric_scores','criterion_id')};
    current.task.goals.forEach(g=>{const c=current.analysis.checks.find(x=>x.goal_id===g.id)||{result:'확인 필요',evidence:[],feedback:''};const prior=latest?.goal_reviews.find(x=>x.goal_id===g.id);const value=select([['','검토 상태 선택'],['O','O · 충족'],['X','X · 다시 확인'],['확인 필요','확인 필요']],prior?.result||'');value.dataset.goal=g.id;
      const note=n('input');note.placeholder='판단 근거 또는 학습자에게 전달할 설명';note.dataset.goalNote=g.id;note.value=prior?.note||'';
      goals.append(add(n('div',undefined,'review-control'),n('strong',g.label),n('p',`AI/기존 판단: ${c.result} · ${c.feedback}`),...c.evidence.map(q=>n('p',q,'quote')),field('교사 판단',value),field('교사 설명',note)));});root.append(goals);
    const corrections=add(n('section',undefined,'card'),n('h2','수정 제안 검토'));
    current.analysis.corrections.forEach(c=>{const prior=latest?.correction_reviews.find(x=>x.correction_id===c.id);const value=select([['','검토 상태 선택'],['accept','제안 수용'],['reject','수정 불필요'],['revise','다른 수정안 제시']],prior?.decision||'');value.dataset.correction=c.id;
      const replacement=n('input');replacement.value=prior?.replacement||c.example;replacement.dataset.replacement=c.id;
      const note=n('input');note.placeholder='검토 근거';note.value=prior?.note||'';note.dataset.correctionNote=c.id;
      corrections.append(add(n('div',undefined,'review-control'),n('p',c.original,'quote'),n('p','힌트: '+c.hint),n('p','수정 예시: '+c.example),n('p',c.explanation),field('판단',value),field('교사 수정안',replacement),field('검토 설명',note)));});
    if(!current.analysis.corrections.length)corrections.append(n('p','등록된 수정 제안이 없습니다.','muted'));root.append(corrections);
    if(current.rubric){const box=add(n('section',undefined,'card'),n('h2',current.rubric.title),n('p','프로젝트용 초안 루브릭입니다. 원래 말뭉치의 점수와 합산하지 않습니다.','muted'));
      current.rubric.criteria.forEach(c=>{const row=current.analysis.rubric_scores.find(x=>x.criterion_id===c.id);const previous=latest?.rubric_scores.find(x=>x.criterion_id===c.id);const value=select([['','미판정'],...c.allowed_scores.map(s=>[String(s),String(s)])],previous?.score!=null?String(previous.score):'');value.dataset.rubric=c.id;
        const reason=n('input');reason.value=previous?.reason||'';reason.dataset.rubricReason=c.id;
        box.append(add(n('div',undefined,'review-control'),n('strong',c.label),n('p','AI 제안 점수: '+(row?.score??'미판정')),n('p',row?.reason||''),...Object.entries(c.anchors).map(([score,meaning])=>n('p',score+' · '+meaning,'small-text')),field('교사 점수',value),field('판단 근거',reason)));});root.append(box);}
    const evidence=add(n('section',undefined,'card'),n('h2','참조한 자료'));
    current.sources.forEach(s=>{const d=add(n('details',undefined,'concept'),n('summary',s.title+(s.locator?' · '+s.locator:'')),n('p',s.verification_note,'muted small-text'),n('p',s.excerpt,'preserved-text'));if(s.url&&/^https?:\/\//.test(s.url)){const a=n('a','출처 열기');a.href=s.url;a.target='_blank';a.rel='noopener noreferrer';d.append(a);}evidence.append(d);});root.append(evidence);
    const submit=add(n('section',undefined,'card'),n('h2','검토 기록 저장'));const note=n('textarea');note.rows=4;note.id='review-note';note.placeholder='학습자에게 전달할 종합 의견';const status=select([['changes_requested','추가 확인 요청'],['approved','원래 과제 검토 완료']],'changes_requested');status.id='review-decision';
    const save=n('button','검토 저장','button primary');save.id='save-review';save.onclick=saveReview;if(window.KEDU_TEACHER_PREVIEW){save.disabled=true;save.textContent='미리보기 · 저장하지 않음';}add(submit,field('종합 의견',note),field('검토 상태',status),n('p','원문과 처음 평가를 수정하지 않고 새 검토 기록을 추가합니다.','muted small-text'),save);root.append(submit);
    if(data.teacher_reviews.length){const h=add(n('details',undefined,'card'),n('summary','이전 검토 기록 '+data.teacher_reviews.length+'건'));data.teacher_reviews.forEach(v=>h.append(n('p',`${v.reviewer} · ${new Date(v.created_at).toLocaleString('ko-KR')} · ${v.note||'별도 의견 없음'}`)));root.append(h);}
    notice(window.KEDU_TEACHER_PREVIEW?'읽기 전용 미리보기입니다. 교사의 응답과 검토 항목을 살펴보세요.':'목표와 수정 제안을 검토하고 저장하세요. 선택 연습은 별도로 검토할 수 있습니다.');
  }catch(e){notice(e.message,true);}}
  async function saveReview(){const b=$('save-review');b.disabled=true;try{
    const reviewer=$('reviewer-name').value.trim();if(!reviewer)throw new Error('검토자 이름 또는 연구용 ID를 입력하세요.');
    const goal_reviews=Array.from(document.querySelectorAll('[data-goal]')).filter(e=>e.value).map(e=>({goal_id:e.dataset.goal,result:e.value,note:Array.from(document.querySelectorAll('[data-goal-note]')).find(x=>x.dataset.goalNote===e.dataset.goal).value}));
    const correction_reviews=Array.from(document.querySelectorAll('[data-correction]')).filter(e=>e.value).map(e=>({correction_id:e.dataset.correction,decision:e.value,replacement:e.value==='revise'?Array.from(document.querySelectorAll('[data-replacement]')).find(x=>x.dataset.replacement===e.dataset.correction).value:null,note:Array.from(document.querySelectorAll('[data-correction-note]')).find(x=>x.dataset.correctionNote===e.dataset.correction).value}));
    const clarification_reviews=Array.from(document.querySelectorAll('[data-clarification]')).filter(e=>e.value).map(e=>({request_id:e.dataset.clarification,status:e.value,response:Array.from(document.querySelectorAll('[data-clarification-response]')).find(x=>x.dataset.clarificationResponse===e.dataset.clarification).value}));
    const practice_reviews=Array.from(document.querySelectorAll('[data-practice]')).filter(e=>e.value).map(e=>({practice_id:e.dataset.practice,result:e.value,feedback:Array.from(document.querySelectorAll('[data-practice-response]')).find(x=>x.dataset.practiceResponse===e.dataset.practice).value}));
    const rubric_scores=Array.from(document.querySelectorAll('[data-rubric]')).map(e=>({criterion_id:e.dataset.rubric,score:e.value===''?null:Number(e.value),reason:Array.from(document.querySelectorAll('[data-rubric-reason]')).find(x=>x.dataset.rubricReason===e.dataset.rubric).value,evidence:[]}));
    await api('attempts/'+current.attempt_id+'/reviews',{method:'POST',body:JSON.stringify({reviewer,decision:$('review-decision').value,note:$('review-note').value,goal_reviews,correction_reviews,rubric_scores,clarification_reviews,practice_reviews})});
    await open(current.attempt_id);await loadQueue();notice('교사 검토를 저장했습니다. 원문과 기존 평가는 보존되었습니다.');
  }catch(e){notice(e.message,true);}finally{b.disabled=false;}}
  $('load-queue').addEventListener('click',loadQueue);
  if(window.KEDU_TEACHER_PREVIEW){$('teacher-token').disabled=true;$('reviewer-name').value='시연용 검토자';loadQueue().then(()=>open(window.KEDU_TEACHER_PREVIEW.report.attempt_id));}
})();
