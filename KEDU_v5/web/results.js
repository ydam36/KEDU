/* Map historical JSON to learner components without changing stored records. */
(() => {
  'use strict';
  const n=(tag,text,parent,cls)=>{const e=document.createElement(tag);if(typeof text==='string'||typeof text==='number')e.textContent=text;if(cls)e.className=cls;if(parent)parent.append(e);return e;};
  const arr=v=>Array.isArray(v)?v:[];
  const clean=v=>typeof v==='string'?v.replace(/\[AI\s*보완[·ㆍ\s]*미검증\]\s*/g,''):'';
  const label={vocabulary:'어휘',grammar:'문법',mechanics:'표기',content:'내용',organization:'구성'};
  const domain=k=>k==='vocabulary'?'vocabulary':['grammar','mechanics'].includes(k)?'grammar':'writing';
  const badge=(p,status)=>n('span',status==='O'?'O · 충족':status==='X'?'X · 다시 확인':'확인 필요',p,'result '+(status==='O'?'yes':status==='X'?'no':'pending'));
  function expand(p,title){let d=n('details',undefined,p);n('summary',title,d);return d;}
  function evidence(p,ids,sources,hasAI=true){
    const box=expand(p,hasAI?'AI 보완 설명 · 교사 검토 전 · 상세 근거':'교재 DB 근거 · 확인 상태 보기');
    const found=arr(sources).filter(s=>ids.includes(s.id));
    if(!found.length)n('p','이 설명과 직접 연결된 교재 원문 근거가 없습니다.',box);
    found.forEach(s=>{let a=n('a',s.title+' · '+s.locator,box);a.href='/coaching/sources/'+encodeURIComponent(s.id);a.target='_blank';a.rel='noopener';n('p',s.verification_note,box,'muted');});
  }
  function correction(p,c,sources){
    const row=n('article',undefined,p,'correction');n('h4','내가 쓴 표현',row);n('p',clean(c.quote||c.learner_answer),row,'quote');
    n('h4','수정 힌트',row);n('p',clean(c.correction_tip)||'문맥과 문장 안에서 이 표현이 알맞은지 살펴보세요.',row);
    const b=n('button','수정 예시 보기',row,'secondary'),body=n('div',undefined,row);b.type='button';body.hidden=true;b.setAttribute('aria-expanded','false');
    b.onclick=()=>{body.hidden=!body.hidden;b.setAttribute('aria-expanded',String(!body.hidden));b.textContent=body.hidden?'수정 예시 보기':'수정 예시 접기';};
    n('h4','수정 예시',body);n('p',clean(c.correction||c.correct_answer),body,'example');n('p',clean(c.explanation),body);
    evidence(body,arr(c.source_chunk_ids),sources);
  }
  function download(p,labelText,value){const b=n('button',labelText,p,'secondary');b.onclick=()=>{const u=URL.createObjectURL(new Blob([JSON.stringify(value,null,2)],{type:'application/json'}));const a=n('a');a.href=u;a.download='K-EDU_preserved_result.json';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);};}
  function render(p,state,review,onRewrite){
    p.replaceChildren();p.classList.add('learning-results');
    const items=arr(state.evaluation?.item_results),item=items[0]||{},concepts=arr(review?.concept_explanations),sources=arr(state.sources);
    const criteria=arr(item.rubric?.criteria);
    const summary=n('section',undefined,p,'summary-card');n('h2','오늘의 쓰기 결과',summary);
    const positive=arr(review?.key_takeaways).map(clean).find(s=>s&&!/5\s*[~～–-]\s*7/.test(s));
    const lines=[positive||'이번 글의 표현과 평가 결과를 아래에서 확인할 수 있어요.',
      '어휘·문법·표기·쓰기 결과를 나누어 살펴보세요.',
      arr(review?.error_corrections).length||arr(item.rubric?.errors).length?'수정 힌트를 읽고 같은 과제로 다시 써 보세요.':'과제 조건을 확인하고 글을 다시 다듬어 보세요.'];
    lines.forEach(s=>n('p',s.length>110?s.slice(0,107)+'…':s,summary));
    const cards={};for(let [key,title] of [['vocabulary','어휘'],['grammar','문법·표기'],['writing','쓰기']]){cards[key]=n('section',undefined,p,'domain-card');n('h2',title,cards[key]);}
    for(let key of Object.keys(cards)){
      const rows=criteria.filter(c=>domain(c.criterion)===key);
      if(!rows.length){badge(cards[key],'확인 필요');n('p','기존 결과에 이 영역의 개별 판정 근거가 충분하지 않습니다.',cards[key]);}
      rows.forEach(c=>{const row=n('div',undefined,cards[key],'goal-row');n('strong',label[c.criterion]||'학습 목표',row);
        // A rubric score is not a binary answer. Only explicit binary labels transfer.
        badge(row,['O','X'].includes(c.result)?c.result:'확인 필요');n('p',clean(c.rationale),row);arr(c.quotes).forEach(q=>n('p',q,row,'quote'));
      });
    }
    const corrections=arr(review?.error_corrections).length?review.error_corrections:arr(item.rubric?.errors);
    corrections.forEach(c=>correction(cards[String(c.code||arr(c.error_codes)[0]||'').startsWith('V')?'vocabulary':'grammar'],c,sources));
    if(!corrections.length)n('p','이번 기록에는 별도의 수정 제안이 없습니다.',cards.grammar,'muted');
    n('h3','어휘 복습',cards.vocabulary);
    concepts.forEach(c=>{
      const source=sources.find(s=>s.id===c.concept_id);
      const parent=source?.concept_type==='grammar'?cards.grammar:cards.vocabulary;
      const d=expand(parent,clean(c.concept_name)||'학습한 표현');
      if(c.gloss_en){const gloss=n('span',' · '+clean(c.gloss_en),d.querySelector('summary'),'english-gloss');gloss.lang='en';}
      [['한국어 뜻',c.definition],['사용',c.usage]].forEach(([h,v])=>{n('h4',h,d);n('p',clean(v),d);});
      if(c.meaning_en){n('h4','쉬운 영어 설명',d);n('p',clean(c.meaning_en),d).lang='en';}
      const related=corrections.find(e=>arr(e.target_ids).includes(c.concept_id));
      n('h4','내가 쓴 표현',d);n('p',related?.learner_answer||'이 기록에는 해당 단어의 원문 인용이 별도로 저장되지 않았습니다.',d);
      n('h4','활용',d);arr(c.formation_rules).forEach(s=>n('p',clean(s),d));
      n('h4','예문',d);arr(c.examples).forEach(e=>{n('p',clean(e.sentence),d,'quote');if(e.translation_en)n('p',clean(e.translation_en),d,'english-translation').lang='en';n('p',clean(e.explanation),d,'muted');});
      arr(c.cautions).forEach(s=>n('p',clean(s),d));
      const ids=[c.concept_id,...arr(c.examples).flatMap(e=>arr(e.source_chunk_ids))].filter(Boolean);evidence(d,ids,sources);if(c.gloss_en||c.meaning_en||arr(c.examples).some(e=>e.translation_en))n('p','영어 뜻·풀이·번역은 이해를 돕는 보조 설명이며 교재의 공식 영어 풀이로 확인된 내용은 아닙니다.',d.lastElementChild,'muted');
    });
    if(!concepts.length)n('p','현재 결과에 어휘 복습 자료가 없습니다.',cards.vocabulary,'muted');
    if(review?.learning_summary){const d=expand(cards.writing,'이전 종합 설명 보기');n('p',clean(review.learning_summary),d);n('p','이전 생성 설명을 보존한 내용입니다. 분량과 필수 조건은 아래 원래 과제 지시를 기준으로 확인하세요.',d,'muted');}
    if(item.suggested_feedback)n('p',clean(item.suggested_feedback),cards.writing);
    if(review?.personalized_advice){let d=expand(cards.writing,'이전 학습 조언 보기');n('p',clean(review.personalized_advice),d);}
    const coach=n('button','원문 보며 코칭하기',cards.grammar,'secondary');coach.onclick=async()=>{coach.disabled=true;try{await onRewrite();}catch(e){coach.disabled=false;n('p',e.message,cards.grammar);}};n('p','원문 강조, 의미 확인 요청, 별도 문장 연습을 사용할 수 있어요. 기존 평가를 보존하여 열며 즉시 재채점하지 않습니다.',cards.grammar,'muted');
    const rewrite=n('section',undefined,p,'rewrite-card');n('h2','다시 쓰기',rewrite);
    const prompt=expand(rewrite,'원래 과제와 제출한 글 보기');
    arr(state.task?.items).forEach(t=>['stimulus','instruction','response_format'].forEach(k=>{if(t[k])n('p',t[k],prompt);}));
    n('p',item.learner_answer||'',prompt,'preserved');
    const input=n('textarea',undefined,rewrite);input.rows=8;input.maxLength=12000;input.value=item.learner_answer||'';input.setAttribute('aria-label','다시 쓴 글');
    const b=n('button','다시 확인하기',rewrite),message=n('p','원래 과제 조건으로 코칭을 이어 갑니다. 기존 원문과 점수는 그대로 보존됩니다.',rewrite,'muted');
    b.disabled=!item.learner_answer;b.onclick=async()=>{if(!input.value.trim()){message.textContent='다시 쓴 글을 입력하세요.';return;}b.disabled=true;message.textContent='같은 과제 조건으로 확인하고 있어요…';try{await onRewrite(input.value);}catch(e){message.textContent=e.message;}finally{b.disabled=false;}};
    download(rewrite,'원문·기존 평가 JSON 저장',{task:state.task,evaluation:state.evaluation,review});
    const raw=expand(p,'보존된 수치 평가 확인');n('p','기존 평가를 보존한 참고 자료입니다. O/X 또는 공식 한국어 급수로 자동 환산하지 않습니다.',raw,'muted');
    criteria.forEach(c=>n('p',(label[c.criterion]||'평가 항목')+': '+String(c.score??'미판정'),raw));
    if(state.evaluation?.writing_proficiency){const w=state.evaluation.writing_proficiency;n('p','이전 시스템의 쓰기 숙달도 추정: '+(w.final_grade? w.final_grade+'급':'미판정')+' · 공식 급수 검증 결과가 아닙니다.',raw);}
  }
  window.KEDUResults={render,download};
})();
