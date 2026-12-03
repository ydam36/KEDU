"""Generate a self-contained, explicitly synthetic interaction preview."""
from pathlib import Path
import argparse
import json
from kedu_coaching.corpus import Corpus
from kedu_coaching.models import Task

ROOT=Path(__file__).resolve().parent.parent


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    data=ROOT/'data';fx=json.loads((data/'demo/plan_demo.json').read_text())
    task=Task.model_validate(json.loads((data/'tasks/01_plan.json').read_text())).model_dump()
    payload={'config':{'tasks':[task],'textbook_url':'https://kedu-production-fd0c7de5.up.railway.app/','ai_enabled':False,'requires_app_code':False,'corpora':Corpus(data).stats()},'fixture':fx}
    html=(ROOT/'web/index.html').read_text()
    html=html.replace('<link rel="stylesheet" href="./assets/style.css">','<style>'+(ROOT/'web/style.css').read_text()+'</style>')
    html=html.replace('<a href="./teacher">교사 검토</a>','<span>화면 시연</span>')
    html=html.replace('href="./"','href="#today"')
    html=html.replace('<script src="./assets/learning.js" defer></script>','<script>'+(ROOT/'web/learning.js').read_text()+'</script>')
    html=html.replace('<script src="./assets/app.js" defer></script>', '<script>window.KEDU_PREVIEW='+json.dumps(payload,ensure_ascii=False).replace('<','\\u003c')+';</script><script>'+(ROOT/'web/app.js').read_text()+'</script>')
    a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(html,encoding='utf-8');print(a.output)


if __name__=='__main__':main()
