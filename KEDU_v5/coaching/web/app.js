/* K-EDU UI renderer. Never insert model output with innerHTML. */
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const preview = window.KEDU_PREVIEW || null;
  const state = {config:null, fixture:null, report:null, reviews:[], token:null, history:[], imported:null};
  const labels = {vocabulary:'어휘', grammar:'문법·표기', writing:'쓰기'};
  const text = value => typeof value === 'string' ? value : (typeof value === 'number' ? String(value) : '');
  const list = value => Array.isArray(value) ? value : [];
  const node = (tag, content, className) => {const n=document.createElement(tag); if(content!==undefined)n.textContent=text(content); if(className)n.className=className;return n;};
  const append = (parent,...children) => {children.filter(Boolean).forEach(c=>parent.append(c));return parent;};
  const set = (id,...children) => $(id).replaceChildren(...children.filter(Boolean));
  const normalized = s => s.replace(/\s+/g,'');
  const safeUrl = value => {try {const u=new URL(value,location.href);return ['http:','https:'].includes(u.protocol)?u.href:null;}catch{return null;}};
  const clone = value => JSON.parse(JSON.stringify(value));
  function notify(message,error=false){$('notice').hidden=!message;$('notice').textContent=message;$('notice').classList.toggle('error',error);}
  function badge(result){const b=node('span',undefined,'result-badge '+(result==='O'?'result-o':result==='X'?'result-x':'result-pending'));append(b,node('strong',result==='O'?'O':result==='X'?'X':'?'),node('span',result==='O'?'충족':result==='X'?'다시 확인':'확인 필요'));return b;}
  async function request(path,options={}){
    const headers={'Content-Type':'application/json',...(options.headers||{})};
    if(state.token)headers['X-KEDU-Owner-Token']=state.token;
    if($('app-code').value)headers['X-KEDU-App-Token']=$('app-code').value;
    const r=await fetch('./api/'+path,{...options,headers});
    let body;try{body=await r.json();}catch{throw new Error('서버 응답을 읽지 못했습니다. 연결 상태를 확인하세요.');}
    if(!r.ok)throw new Error(typeof body.detail==='string'?body.detail:'입력 내용을 확인해 주세요.');return body;
  }
  async function busy(id,fn){const b=$(id),old=b.textContent;b.disabled=true;b.textContent='확인하고 있어요…';notify('');try{await fn();}catch(e){notify(e.message,true);}finally{b.disabled=false;b.textContent=old;}}
  function task(){return state.config.tasks.find(t=>t.id===$('task-select').value);}
  function drawTask(){const t=task();$('task-instruction').textContent=t.instruction;set('target-chips',...t.targets.map(x=>node('span',x,'chip')));}
  function modeHelp(){const mode=$('analysis-mode').value;$('access-wrap').hidden=mode!=='ai'||state.config?.requires_app_code===false;$('mode-help').textContent=mode==='demo'?'가상의 학습자 글과 고정 피드백을 사용합니다. 실제 AI 성능 평가가 아닙니다.':mode==='ai'?'AI가 작성한 평가 초안입니다. 불확실한 항목은 확인 필요로 표시합니다.':'원문을 저장하고 평가 항목을 검토 대기로 표시합니다. 자동 채점을 하지 않습니다.';}
  function provenance(ids,report){
    const records=list(report.sources).filter(x=>ids.includes(x.id));
    const details=node('details',undefined,'provenance');
    const label=report.audit.mode==='demo'?'시연용 설명 · 교사 검토 전':report.audit.mode==='legacy'?'기존 설명 · 검토 상태 확인 필요':(records.some(s=>s.kind==='textbook')?'교재 DB 참조 · AI 보완 설명 · 교사 검토 전':'AI 보완 설명 · 교사 검토 전');
    details.append(node('summary',label+' · 상세 근거 보기'));
    if(!records.length)details.append(node('p','이 설명에 연결된 교재 원문 근거는 없습니다.'));
    records.forEach(s=>{
      const row=node('div',undefined,'source-item');
      const candidate=s.url||(s.kind==='textbook'&&!preview?'./sources/'+encodeURIComponent(s.id):null);const url=candidate?safeUrl(candidate):null;
      if(url){const a=node('a',s.title);a.href=url;a.target='_blank';a.rel='noopener noreferrer';row.append(a);}else row.append(node('strong',s.title));
      if(s.locator)row.append(node('p',s.locator));
      row.append(node('p',s.kind==='textbook'?(s.content_verified?'첨부 자료에서 원문 확인 상태로 기록됨':'교재 DB 항목 · 원문 대조 필요'):s.kind==='demo'?'가상 시연 자료':'참고한 학습자 사례','source-status'));
      if(s.verification_note)row.append(node('p',s.verification_note));
      if(s.excerpt)row.append(node('p',s.excerpt,'quote'));
      details.append(row);
    });return details;
  }
  function effective(report,reviews){
    const r=clone(report),latest=reviews.length?reviews[reviews.length-1]:null;
    if(!latest)return r;
    r.analysis.summary_lines=['교사의 검토 의견을 영역별 결과에 반영했어요.',latest.note||'확인할 표현과 힌트를 살펴보세요.','검토 의견을 참고해 글을 다시 써 보세요.'];
    reviews.flatMap(v=>list(v.goal_reviews)).forEach(g=>{const c=r.analysis.checks.find(x=>x.goal_id===g.goal_id);if(c){c.result=g.result;if(g.note)c.feedback=g.note;}});
    r.analysis.corrections=r.analysis.corrections.filter(c=>{
      const v=reviews.flatMap(v=>list(v.correction_reviews)).filter(x=>x.correction_id===c.id).at(-1);
      if(v?.decision==='reject')return false;
      if(v?.decision==='revise'&&v.replacement){c.example=v.replacement;c.explanation=v.note||c.explanation;}
      return true;
    });return r;
  }
  function drawChecks(domain,r){
    const goals=r.task.goals.filter(g=>g.domain===domain),root=$(domain+'-checks');root.replaceChildren();
    goals.forEach(g=>{
      const c=r.analysis.checks.find(x=>x.goal_id===g.id)||{result:'확인 필요',feedback:'이 항목의 평가 결과를 확인해야 합니다.',evidence:[]};
      const row=node('div',undefined,'check-row');row.dataset.goalId=g.id;const feedback=node('div',undefined,'check-feedback');
      feedback.append(node('p',c.feedback));list(c.evidence).forEach(q=>feedback.append(node('span',q,'quote')));
      append(row,node('span',g.label,'check-label'),badge(c.result),feedback);root.append(row);
    });
    if(!goals.length)root.append(node('p','이번 과제에서 별도로 평가하지 않은 영역입니다.','empty'));
    const okay=goals.filter(g=>r.analysis.checks.find(c=>c.goal_id===g.id)?.result==='O').length;
    $(domain+'-count').textContent=goals.length?`${okay} / ${goals.length}개 목표 충족`:'';
  }
  function correctionCard(c,r){
    const card=node('article',undefined,'correction '+(c.kind==='style'?'style':''));
    card.dataset.correctionId=c.id;const head=node('div',undefined,'correction-head');
    append(head,node('strong',c.kind==='style'?'더 자연스럽게 쓰기':c.kind==='uncertain'?'의미 확인이 필요한 표현':'수정할 표현'),node('span',c.kind==='style'?'선택 제안':c.kind==='uncertain'?'확인 필요':'다시 확인','tag subtle'));card.append(head);
    const grid=node('div',undefined,'correction-grid');
    append(grid,append(node('div'),node('p','내가 쓴 표현','field-label'),node('p',c.original)),append(node('div'),node('p','수정 힌트','field-label'),node('p',c.hint)));card.append(grid);
    const expand=node('div',undefined,'correction-expand'),button=node('button','수정 예시 보기','correction-toggle');
    button.type='button';button.setAttribute('aria-expanded','false');
    const body=node('div',undefined,'correction-answer');body.id='example-'+Math.random().toString(36).slice(2);body.hidden=true;button.setAttribute('aria-controls',body.id);
    append(body,node('p','수정 예시','field-label'),node('p',c.example,'corrected-text'),node('p',c.explanation),provenance(list(c.source_ids),r));
    button.addEventListener('click',()=>{body.hidden=!body.hidden;button.setAttribute('aria-expanded',String(!body.hidden));button.textContent=body.hidden?'수정 예시 보기':'수정 예시 접기';});append(expand,button,body);card.append(expand);return card;
  }
  function conceptCard(c,r){
    const details=node('details',undefined,'concept'),heading=node('summary',c.term);if(c.gloss_en){const gloss=node('span',' · '+c.gloss_en,'english-gloss');gloss.lang='en';heading.append(gloss);}details.dataset.term=c.term;details.append(heading);const body=node('div',undefined,'concept-content');
    const field=(label,values,lang)=>{const dl=node('dl',undefined,'term-line');const dd=node('dd');list(values).filter(Boolean).forEach(x=>{const p=node('p',x);if(label==='활용'&&x.includes(' — ')){const parts=x.split(' — ');p.textContent=parts.shift();const gloss=node('span',' — '+parts.join(' — '),'english-support');gloss.lang='en';p.append(gloss);}if(lang){p.lang=lang;dl.classList.add('english-support');}dd.append(p);});append(dl,node('dt',label),dd);body.append(dl);};
    field('한국어 뜻',[c.meaning]);if(c.meaning_en)field('쉬운 영어 설명',[c.meaning_en],'en');field('내 표현',[c.my_expression||'이번 글에서 인용된 표현이 없습니다.']);if(c.usage)field('사용',[c.usage]);field('활용',c.forms);
    list(c.examples).forEach((e,i)=>{field(i?'추가 예문':'예문',[e.sentence]);if(e.translation_en)field('영어로 이해하기',[e.translation_en],'en');});if(c.cautions?.length)field('주의',c.cautions);
    const source=provenance(list(c.source_ids),r);if(c.gloss_en||c.meaning_en||list(c.examples).some(e=>e.translation_en))source.append(node('p','영어 뜻·풀이·번역은 이해를 돕는 보조 설명입니다. 교재의 공식 영어 풀이로 확인된 내용은 아니며, 교사 검토 전입니다.'));body.append(source);details.append(body);return details;
  }
  function render(report,reviews=[],activity){
    state.report=report;state.reviews=reviews;const r=effective(report,reviews);
    if(!preview&&state.token&&report.audit.mode!=='legacy')sessionStorage.setItem('kedu.last',JSON.stringify({id:report.attempt_id,sid:report.session_id}));
    $('result-area').hidden=false;$('compose').hidden=true;
    $('attempt-badge').textContent=report.phase==='revision'?'다시 쓴 글':'첫 글';
    $('report-state').textContent=report.audit.label||'평가 결과';
    set('summary-lines',...r.analysis.summary_lines.slice(0,3).map((line,i)=>append(node('p',undefined,'summary-line'),node('span',i===2?'→':'✓','dot'),node('span',line))));
    const metrics=[];
    Object.entries(labels).forEach(([domain,label])=>{
      const ids=r.task.goals.filter(g=>g.domain===domain).map(g=>g.id),count=r.analysis.checks.filter(c=>ids.includes(c.goal_id)&&c.result==='O').length;
      metrics.push(append(node('div',undefined,'metric'),node('span',label),node('strong',ids.length?`${count} / ${ids.length} 목표`:'별도 평가 없음')));drawChecks(domain,r);
    });set('summary-metrics',...metrics);
    ['vocabulary','grammar'].forEach(d=>set(d+'-corrections',...r.analysis.corrections.filter(c=>c.domain===d).map(c=>correctionCard(c,r))));
    if(!r.analysis.corrections.some(c=>c.domain==='grammar'))$('grammar-corrections').append(node('p',report.audit.mode==='checklist'?'아직 오류 분석을 수행하지 않았습니다.':'이번 결과에서 별도의 수정 제안이 없습니다.','empty'));
    set('concept-list',...r.analysis.concepts.map(c=>conceptCard(c,r)));
    if(!r.analysis.concepts.length)$('concept-list').append(node('p','현재 결과에 어휘 복습 자료가 없습니다.','empty'));
    const notes=[];if(r.analysis.strengths.length)notes.push(append(node('div',undefined,'note-block'),node('strong','잘한 점'),...r.analysis.strengths.map(s=>node('p',s))));
    if(r.analysis.next_actions.length)notes.push(append(node('div',undefined,'note-block'),node('strong','다음에 해 볼 일'),...r.analysis.next_actions.map(s=>node('p',s))));set('writing-notes',...notes);
    const len=r.length||{};
    $('length-note').textContent=`문장 수 참고: 약 ${len.estimated_sentences??'—'}문장. `+(len.minimum?`이 과제의 안내는 ${len.minimum}문장 이상${len.maximum?`, ${len.maximum}문장 이하`:''}입니다. `:(len.policy==='original_task_text'?'분량 조건은 원래 과제 지시를 확인하세요. ':'이 과제에는 분량 제한이 없습니다. '))+ '문장 분리 추정값만으로 자동 감점하지 않습니다.';
    $('source-location-note').textContent='';$('preserved-original').textContent=report.original_text;let prompt=$('frozen-task-instruction');if(!prompt){prompt=node('p',undefined,'task-instruction');prompt.id='frozen-task-instruction';$('original-details').prepend(prompt);}prompt.textContent=report.task.instruction;$('rewrite-input').value=report.original_text;
    $('demo-revision').hidden=report.audit.mode!=='demo';
    $('rewrite-button').disabled=report.audit.mode==='legacy';$('refresh-review').hidden=Boolean(preview)||report.audit.mode==='legacy';
    $('rewrite-help').textContent=report.audit.mode==='legacy'?'불러온 결과는 읽기 전용입니다. 원래 과제 조건을 등록한 뒤 새 코칭 세션으로 연결하세요.':preview?'파일 시연입니다. 이 창에서만 수정 결과를 비교하며 서버에는 저장하지 않습니다.':'처음 글과 재작성본을 각각 기록하고, 같은 과제에서 달라진 항목을 보여드려요.';
    $('comparison-card').hidden=!report.comparison;
    if(report.comparison){
      const children=report.comparison.changes.map(c=>{const g=r.task.goals.find(x=>x.id===c.goal_id);return append(node('div',undefined,'change-row'),node('span',g?.label||'학습 목표','change-label'),badge(c.before),node('span','→'),badge(c.after));});
      if(!children.length)children.push(node('p','목표별 판정의 변화가 아직 확인되지 않았습니다.'));
      const originals=node('details');originals.append(node('summary','처음 글과 다시 쓴 글 나란히 보기'));const pair=node('div',undefined,'correction-grid');append(pair,append(node('div'),node('h3','처음 글'),node('p',report.comparison.baseline_text||'기존 결과에서 원문을 확인해 주세요.','preserved-text')),append(node('div'),node('h3','다시 쓴 글'),node('p',report.original_text,'preserved-text')));originals.append(pair);children.push(originals);
      children.push(node('p',report.comparison.note,'muted small-text'));set('comparison-content',...children);
    }
    $('teacher-feedback').hidden=!reviews.length;
    if(reviews.length){const v=reviews[reviews.length-1];set('teacher-feedback-content',node('p',v.decision==='approved'?'교사가 항목을 검토했습니다.':'교사가 추가 확인을 요청했습니다.','saved'),node('p',v.note||'검토한 항목의 결과가 화면에 반영되었습니다.'),node('p','원래 AI 평가와 이전 검토 기록은 그대로 보존됩니다.','muted small-text'));}
    KEDULearning.enhance(report,r,activity);
  }
  function fakeReport(textValue,parent){
    const fx=state.fixture,which=normalized(textValue)===normalized(fx.initial.text)?'initial':normalized(textValue)===normalized(fx.revision.text)?'revision':null;
    if(!which)throw new Error('파일 시연에서는 제공된 두 예시 글을 사용해 주세요. 자유 입력의 분석은 서버에서 AI를 연결하면 사용할 수 있습니다.');
    const r={schema_version:'2.0.0',attempt_id:'preview-'+(state.history.length+1),session_id:'local-preview',parent_attempt_id:parent?.attempt_id||null,created_at:new Date().toISOString(),phase:parent?'revision':'initial',task:state.config.tasks.find(t=>t.id===fx.task_id),original_text:textValue,analysis:clone(fx[which].analysis),sources:fx.sources,audit:{mode:'demo',label:'가상 학습자 고정 시연 · 모델 미호출',api_called:false,teacher_review_status:'pending'},length:{estimated_sentences:textValue.split(/[.!?。！？]+/).filter(s=>s.trim()).length,minimum:5,maximum:null,policy:'guidance',is_estimate:true,auto_penalty:false},comparison:null};
    if(parent){r.audit.support_before_rewrite=KEDULearning.snapshot();const initial=state.history[0];r.comparison={baseline_attempt_id:initial.attempt_id,baseline_text:initial.original_text,changes:r.analysis.checks.flatMap(c=>{const b=initial.analysis.checks.find(x=>x.goal_id===c.goal_id);return b&&b.result!==c.result?[{goal_id:c.goal_id,before:b.result,after:c.result,improved:b.result==='X'&&c.result==='O'}]:[];}),note:'같은 과제의 피드백 후 재작성 결과입니다. 독립적인 한국어 능력 향상을 뜻하지 않습니다.'};}
    if(parent&&KEDULearning.history().some(h=>h.activity.clarifications.some(x=>x.resolution?.status!=='resolved'))){r.comparison.note+=' 이전 글에 미해결 의미 확인 요청이 있어 판정 변화를 교사가 확인해야 합니다.';r.comparison.changes.forEach(c=>{c.improved=false;c.needs_teacher_check=true;});}
    state.history.push(r);return r;
  }
  function legacyReport(raw){
    if(raw?.schema_version==='2.0.0'&&raw.analysis&&raw.task)return raw;
    const details=list(raw.details),goals=[],checks=[];let original='';
    details.forEach((d,i)=>{const domain=['vocabulary','grammar','writing'].includes(d.domain)?d.domain:'writing';const id='legacy.'+i;goals.push({id,domain,label:text(d.target)||'평가 항목 '+(i+1),description:text(d.prompt)});checks.push({goal_id:id,result:d.status==='correct'?'O':d.status==='incorrect'?'X':'확인 필요',evidence:[text(d.response)].filter(Boolean),feedback:text(d.feedback)||'기존 결과의 판단 근거를 확인하세요.',source_ids:[]});if(domain==='writing')original=text(d.response);});
    if(!original)original=text(raw.original_text)||text(raw.learner_text)||text(raw.response);
    const scalar = v=>typeof v==='string'?v:'';
    const concepts=list(raw.concept_explanations).map(c=>({term:scalar(c.concept_name)||scalar(c.term),meaning:scalar(c.definition)||scalar(c.meaning),gloss_en:scalar(c.gloss_en),meaning_en:scalar(c.meaning_en),my_expression:scalar(c.my_expression),usage:scalar(c.usage),forms:list(c.formation_rules).map(scalar).filter(Boolean),examples:list(c.examples).map(e=>typeof e==='string'?{sentence:e,explanation:''}:{sentence:scalar(e.sentence),explanation:scalar(e.explanation),translation_en:scalar(e.translation_en)}),cautions:list(c.cautions).map(scalar).filter(Boolean),source_ids:[]}));
    const summary=scalar(raw.learning_summary)||scalar(raw.summary?.message)||'기존 결과를 학습자 화면으로 정리했습니다.';
    return {schema_version:'2.0.0',attempt_id:'legacy-import',session_id:'legacy-import',phase:'initial',task:{id:'legacy',title:raw.session?.scope_label||'기존 학습 결과',goals,targets:[],instruction:details.find(x=>x.domain==='writing')?.prompt||'',min_sentences:null,max_sentences:null},original_text:original,analysis:{summary_lines:summary.split(/(?<=[.!?。])\s+/).filter(Boolean).slice(0,3),checks,corrections:[],concepts,strengths:[],next_actions:[],rubric_scores:[]},sources:[],audit:{mode:'legacy',label:'기존 결과 가져오기 · 원래 점수 보존'},length:{estimated_sentences:original.split(/[.!?。！？]+/).filter(s=>s.trim()).length,minimum:null,maximum:null},comparison:null,legacy_original:raw};
  }
  async function init(){
    try{
      state.config=preview?.config||await request('config');state.fixture=preview?.fixture||await request('demo');
      $('textbook-link').href=safeUrl(state.config.textbook_url)||'#';
      state.config.tasks.forEach(t=>{const o=node('option',t.title);o.value=t.id;$('task-select').append(o);});
      $('analysis-mode').querySelector('option[value="ai"]').disabled=!state.config.ai_enabled;
      $('task-select').addEventListener('change',drawTask);$('analysis-mode').addEventListener('change',modeHelp);drawTask();modeHelp();
      $('demo-load').addEventListener('click',()=>{$('task-select').value=state.fixture.task_id;drawTask();$('original-input').value=state.fixture.initial.text;$('analysis-mode').value='demo';modeHelp();$('original-input').focus();});
      $('assess-button').addEventListener('click',()=>busy('assess-button',async()=>{
        const value=$('original-input').value.trim();if(!value)throw new Error('먼저 글을 입력해 주세요.');state.history=[];state.imported=null;
        if(preview){if($('analysis-mode').value!=='demo')throw new Error('이 파일은 고정 예시 시연입니다. 서버를 실행하면 검토 대기와 AI 분석을 사용할 수 있습니다.');render(fakeReport(value));}
        else{const output=await request('assess',{method:'POST',body:JSON.stringify({task_id:task().id,text:value,mode:$('analysis-mode').value})});state.token=output.owner_token;sessionStorage.setItem('kedu.owner.'+output.report.session_id,state.token);render(output.report);}
        $('today').scrollIntoView({behavior:'smooth',block:'start'});
      }));
      $('demo-revision').addEventListener('click',()=>{$('rewrite-input').value=state.fixture.revision.text;$('rewrite-input').focus();});
      $('rewrite-button').addEventListener('click',()=>busy('rewrite-button',async()=>{
        const value=$('rewrite-input').value.trim();if(!value)throw new Error('다시 쓴 글을 입력해 주세요.');await KEDULearning.flush();
        if(preview)render(fakeReport(value,state.report));else{const output=await request('rewrite',{method:'POST',body:JSON.stringify({text:value,parent_attempt_id:state.report.attempt_id})});render(output.report,output.teacher_reviews);}
        $('comparison-card').scrollIntoView({behavior:'smooth',block:'start'});
      }));
      $('refresh-review').addEventListener('click',()=>busy('refresh-review',async()=>{const output=await request('attempts/'+state.report.attempt_id);const draft=$('rewrite-input').value;render(output.report,output.teacher_reviews,output.activity);$('rewrite-input').value=draft;notify(output.teacher_reviews.length?'교사의 검토를 반영했습니다.':'아직 교사 검토가 없습니다.');}));
      $('new-writing').addEventListener('click',()=>{sessionStorage.removeItem('kedu.last');$('compose').hidden=false;$('result-area').hidden=true;state.report=null;state.token=null;$('compose').scrollIntoView({behavior:'smooth'});});
      $('export-json').addEventListener('click',async()=>{await KEDULearning.flush();let history=state.history,activity_history=KEDULearning.history();try{if(!preview&&state.token&&state.report.audit.mode!=='legacy'){const output=await request('attempts/'+state.report.attempt_id+'/history');history=output.attempts;activity_history=output.activity_history;}}catch(e){notify(e.message,true);return;}const payload={report:state.report,teacher_reviews:state.reviews,attempt_history:history,activity_history,imported_original:state.imported};const blob=new Blob([JSON.stringify(payload,null,2)],{type:'application/json;charset=utf-8'}),url=URL.createObjectURL(blob),a=node('a');a.href=url;a.download='K-EDU_writing_result.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);});
      $('legacy-input').addEventListener('change',async event=>{try{const f=event.target.files[0];if(!f)return;if(f.size>3000000)throw new Error('3MB 이하의 결과 JSON을 사용하세요.');const raw=JSON.parse(await f.text());const r=legacyReport(raw.report||raw);r.audit.mode='legacy';r.audit.label='기존 결과 가져오기 · 원문과 점수 보존';state.imported=raw;render(r);notify('기존 결과를 읽기 전용으로 표시했습니다.');}catch(e){notify('결과 JSON을 확인해 주세요. '+e.message,true);}});
      const stats=state.config.corpora||{};
      set('data-status',node('p',`연결 자료: 교재 항목 ${stats.textbook_entries||0}개, KoLLA 문장 ${stats.datasets?.kolla||0}개, L2K-ARG 글 ${stats.datasets?.l2k_arg||0}편.`),...list(stats.warnings).map(w=>node('p',w)));
      const saved=!preview&&sessionStorage.getItem('kedu.last');
      if(saved&&new URLSearchParams(location.search).get('demo')!=='1'){try{const last=JSON.parse(saved);state.token=sessionStorage.getItem('kedu.owner.'+last.sid);if(state.token){const out=await request('attempts/'+last.id);render(out.report,out.teacher_reviews,out.activity);}}catch{notify('이전에 저장한 결과를 불러오지 못했습니다. 새 글을 작성할 수 있습니다.');}}
      if(preview||new URLSearchParams(location.search).get('demo')==='1'){$('demo-load').click();$('assess-button').click();}
    }catch(e){notify('화면을 준비하지 못했습니다. '+e.message,true);}
  }
  // For host applications: call KEDU.render(existingJSON) after loading this script.
  window.KEDU={render:raw=>render(legacyReport(raw)),normalize:legacyReport};
  KEDULearning.init({request,preview:Boolean(preview),notify});
  init();
})();
