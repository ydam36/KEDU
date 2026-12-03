"""Read-only teacher preview; no key, network or actual learner records."""
import argparse,json
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent

def main():
 p=argparse.ArgumentParser();p.add_argument('--output',required=True,type=Path);args=p.parse_args()
 fx=json.loads((ROOT/'data/demo/plan_demo.json').read_text());task=json.loads((ROOT/'data/tasks/01_plan.json').read_text())
 report={'attempt_id':'teacher-demo','session_id':'synthetic','original_text':fx['initial']['text'],'created_at':'2026-12-03T06:00:00Z','task':task,'analysis':fx['initial']['analysis'],'sources':fx['sources'],'rubric':None,'audit':{'mode':'demo','label':'고정 시연 · 실제 학습자 기록 아님','api_called':False,'prompt_version':'coaching-0.4-conference'}}
 issue=report['analysis']['corrections'][0]
 activity={'events':[{'id':'event-demo','kind':'interaction','created_at':'2026-12-03T06:01:00Z','payload':{'kind':'example_opened','target_kind':'correction','target_id':issue['id']}}],
 'clarifications':[{'id':'intent-demo','created_at':'2026-12-03T06:02:00Z','payload':{'correction_id':issue['id'],'message':'도서관 안에서 책을 읽는다는 뜻이에요.'}}],
 'practices':[{'id':'practice-demo','created_at':'2026-12-03T06:03:00Z','payload':{'term':'규칙적','text':'저는 규칙적으로 수영해요.','report':{'analysis':{'checks':[{'result':'확인 필요','feedback':'고정 시연의 선택 연습입니다. 자동 채점하지 않았습니다.'}]},'practice_context':{'matches_shown_example':False}}}}]}
 payload={'report':report,'teacher_reviews':[],'activity':activity}
 html=(ROOT/'web/teacher.html').read_text().replace('<link rel="stylesheet" href="./assets/style.css">','<style>'+(ROOT/'web/style.css').read_text()+'</style>')
 html=html.replace('href="./"','href="#"').replace('href="./teacher"','href="#"').replace('접근 키는 이 창의 메모리에만 사용합니다. 실제 서비스에서는 기관의 교사 로그인과 연결하세요.','교사 화면의 고정 미리보기입니다. 실제 접근 키를 입력하지 마세요. 이 파일은 저장·전송하지 않습니다.')
 html=html.replace('<script src="./assets/teacher.js" defer></script>','<script>window.KEDU_TEACHER_PREVIEW='+json.dumps(payload,ensure_ascii=False).replace('<','\\u003c')+';</script><script>'+(ROOT/'web/teacher.js').read_text()+'</script>')
 args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(html);print(args.output)
if __name__=='__main__':main()
