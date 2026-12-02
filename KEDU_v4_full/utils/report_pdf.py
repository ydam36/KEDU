import json, os, tempfile, re
from pathlib import Path
from xml.sax.saxutils import escape
from io import BytesIO
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image, PageBreak
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from utils.writing_rubric import RUBRIC, metrics

LABELS={x['id']:x['label'] for x in RUBRIC['criteria']}; LABELS['writing']='쓰기'

def render_pdf(result,path):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import numpy as np
    pdfmetrics.registerFont(UnicodeCIDFont('HYSMyeongJo-Medium'))
    base=ParagraphStyle('body',fontName='HYSMyeongJo-Medium',fontSize=10,leading=16,wordWrap='CJK',spaceAfter=5)
    heading=ParagraphStyle('heading',parent=base,fontSize=16,leading=23,spaceBefore=12,textColor=colors.HexColor('#183A58'))
    story=[]; buffers=[]
    def p(t,style=base):return Paragraph(escape(str(t)).replace('\n','<br/>'),style)
    def add(t):story.append(p(t))
    def title(t):story.append(p(t,heading))
    def table(rows,widths):
        t=Table([[p(c) for c in row] for row in rows],colWidths=widths,repeatRows=1,hAlign='LEFT');t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#E1EAF2')),('VALIGN',(0,0),(-1,-1),'TOP'),('LINEBELOW',(0,0),(-1,-1),.35,colors.lightgrey),('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5)]));story.append(t)
    def chart(fig):
        b=BytesIO();fig.savefig(b,format='png',dpi=150,bbox_inches='tight');plt.close(fig);b.seek(0);buffers.append(b);im=Image(b);im.drawWidth=440;im.drawHeight=440*im.imageHeight/im.imageWidth;story.append(im)
    d=result['report']; m=d['metrics']; title('KEDU | 종합 쓰기 평가 보고서');add(f"학습자: {d['learner_id']}  /  교재 수준: {d['level']}  /  단원: {d['units']}");add(f"보고서 ID: {result['report_id']}\n생성일: {result['created_at']}\n승인일: {result['teacher_review']['reviewed_at']}");add(d['rubric_source']);title(f"종합 점수  {m['total']['earned']} / 100")
    w=d.get('writing_proficiency')
    if w:
        grade=w.get('final_grade')
        level={1:'초급',2:'초급',3:'중급',4:'중급',5:'고급',6:'고급'}.get(grade,'')
        grade_style=ParagraphStyle('grade',parent=base,fontSize=36,leading=44,textColor=colors.HexColor('#183A58'),spaceAfter=4)
        label_style=ParagraphStyle('grade_label',parent=base,fontSize=11,leading=16)
        box=Table([[p('추정 한국어 쓰기 숙달도',label_style)],[p(f'{grade}급' if grade in (1,2,3,4,5,6) else '미판정',grade_style)],[p(level or w.get('reason','판정 근거 부족'))]],colWidths=[450],hAlign='LEFT')
        box.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,-1),colors.HexColor('#E1EAF2')),('LEFTPADDING',(0,0),(-1,-1),14),('TOPPADDING',(0,0),(-1,-1),4),('BOTTOMPADDING',(0,0),(-1,-1),4)]))
        story.extend([Spacer(1,8),box,Spacer(1,8)])
    for group,label in [('domains','평가 영역'),('criteria','세부 평가 항목')]:
        title(label);table([['항목','원점수','100점 환산']]+[[LABELS[k],f"{v['earned']}/{v['max']}",v['normalized']] for k,v in m[group].items()],[220,115,115])
    if 'writing_proficiency' in d:
        w=d['writing_proficiency']; story.append(PageBreak()); title('한국어 쓰기 숙달도 (별도 평가)'); add(w['source']); add(w['notice'])
        if 'final_grade' in w:
            add(f"잠정 {w['provisional_grade']}급 → 조정 {w['final_grade']}급 / 급수 내 점수 {w['total']}/100"); table([['구인','점수','척도']]+[[k,v,w['scales'][k]] for k,v in w['scores'].items()],[220,115,115]); add(f"누적 {w['cumulative_score']}/600, 환산 {w['converted_score']}/100"); add(w['score_basis']); add(w['grade_evidence']['rationale'])
            for c in w['criteria']: add(c['criterion']+': '+c['rationale']+' / '+ ' · '.join(c['quotes']))
            for x in w['grade_evidence']['limitations']: add('제한: '+x)
        else: add(w.get('reason','미판정'))
    story.append(PageBreak());title('영역별 성취도')
    names=['Vocabulary','Grammar','Writing']; vals=[m['domains'][k]['normalized'] for k in ('vocabulary','grammar','writing')]; angles=np.linspace(0,2*np.pi,3,endpoint=False).tolist();fig,ax=plt.subplots(figsize=(5,3.2),subplot_kw={'polar':True});ax.plot(angles+[angles[0]],vals+[vals[0]],marker='o');ax.fill(angles+[angles[0]],vals+[vals[0]],alpha=.15);ax.set_xticks(angles,names);ax.set_ylim(0,100);ax.set_yticks([20,40,60,80,100]);chart(fig)
    title('세부 평가 항목별 성취도');fig,ax=plt.subplots(figsize=(6,2.6));keys=list(m['criteria']);v=[m['criteria'][k]['normalized'] for k in keys];ax.barh(keys,v);ax.invert_yaxis();ax.set_xlim(0,110);ax.set_xlabel('Score / 100');ax.bar_label(ax.containers[0],fmt='%.1f');fig.tight_layout();chart(fig)
    story.append(PageBreak());title('종합평가 과제 및 응답');add(d['task']['stimulus']);add(d['task']['instruction']);add(d['answer'] or '응답 없음');title('세부 채점 근거')
    for c in d['criteria']:
        title(f"{LABELS[c['criterion']]}  {c['score']}/{m['criteria'][c['criterion']]['max']}");add(c['rationale']);add('응답 인용: '+(' / '.join(c['quotes']) or '없음'));add('누락: '+(' / '.join(c['missing']) or '없음'))
    title('오류 유형별 빈도');freq=d['error_frequency'];table([['오류 코드','빈도']]+[[k,v] for k,v in freq.items()] or [['오류 코드','빈도']],[330,120]);
    if freq:
        fig,ax=plt.subplots(figsize=(6,max(2, .45*len(freq)+1)));ax.barh(list(freq),list(freq.values()));ax.set_xlabel('Observed errors');ax.bar_label(ax.containers[0]);fig.tight_layout();chart(fig)
    else:add('기록된 오류 없음')
    for e in d['errors']:add(f"{e['code']} | {e['quote']} → {e['correction']}\n{e['explanation']}")
    title('형성평가 이력');add('과제 간 동등성 미검증: 점수는 개별 기록이며 학습 향상의 증거가 아님.');h=d['formative'];table([['순서','목표','어휘','문법','쓰기','총점']]+[[i+1,a['objective_id'],*[a['metrics']['domains'][k]['normalized'] if a['metrics'] else '미판정' for k in ('vocabulary','grammar','writing')],a['score'] if a['score'] is not None else '미판정'] for i,a in enumerate(h)],[40,150,65,65,65,65]);
    valid=[(i+1,a) for i,a in enumerate(h) if a['metrics']]
    if valid:
        fig,ax=plt.subplots(figsize=(6,2.6));
        for k in ('vocabulary','grammar','writing'):ax.scatter([i for i,a in valid],[a['metrics']['domains'][k]['normalized'] for i,a in valid],label=k)
        ax.set_ylim(0,105);ax.set_xlabel('Attempt (not comparable)');ax.set_ylabel('Score / 100');ax.legend();fig.tight_layout();chart(fig)
    title('종합 피드백');add(d['feedback']);
    for key,label in [('strengths','강점'),('improvements','개선점'),('next_steps','후속 학습 제안')]:
        title(label)
        for s in result['narrative'][key]:add('• '+s)
    title('교사 검토');add(result['teacher_review'].get('reason') or '승인');
    def footer(canvas,doc):canvas.setFont('HYSMyeongJo-Medium',9);canvas.drawRightString(550,25,str(doc.page))
    SimpleDocTemplate(str(path),pagesize=A4,rightMargin=65,leftMargin=65,topMargin=45,bottomMargin=45).build(story,onFirstPage=footer,onLaterPages=footer)

def save_approved_report(result,root):
    if result['status']!='approved' or result['teacher_review']['decision']!='approve':raise ValueError('Teacher approval required')
    d=result['report'];
    if metrics(d['criteria'])!=d['metrics']:raise ValueError('Score mismatch')
    def safe(s):
        if not re.fullmatch(r'[A-Za-z0-9_-]+',str(s)):raise ValueError('Unsafe path ID')
        return str(s)
    folder=Path(root)/safe(d['learner_id'])/safe(d['session_id']);folder.mkdir(parents=True,exist_ok=True,mode=0o700)
    pdf=folder/'final_report.pdf'; js=folder/'final_report.json'; result=dict(result,output_paths={'pdf':str(pdf),'json':str(js)})
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        p=Path(tmp)/pdf.name;j=Path(tmp)/js.name;render_pdf(result,p);j.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');p.chmod(0o600);j.chmod(0o600);os.replace(p,pdf);os.replace(j,js)
    return result
