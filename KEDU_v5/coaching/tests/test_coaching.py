import asyncio
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest
from fastapi.testclient import TestClient
from kedu_coaching.app import create_app
from kedu_coaching.config import Settings, ROOT
from kedu_coaching.corpus import Corpus
from kedu_coaching.importers import parse_m2, parse_l2k, participant_split
from kedu_coaching.models import Task
from kedu_coaching.service import validate_analysis


DATA=ROOT/"data"
FIXTURE=json.loads((DATA/"demo/plan_demo.json").read_text())


class StubProvider:
    def __init__(self,invalid=False): self.calls=[];self.invalid=invalid
    async def analyze(self,payload,repair=None):
        self.calls.append((deepcopy(payload),repair))
        return {"summary_lines":["글을 확인했습니다.","입력된 조건을 유지합니다.","힌트를 살펴보세요."],"checks":[
            {"goal_id":g["id"],"result":"O","evidence":["원문에 없는 근거" if self.invalid else payload["learner_original"]],"feedback":"입력 근거"}
            for g in payload["task"]["goals"]]}, {"provider_model":"test-double"}


class API(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.provider=StubProvider()
        self.settings=replace(Settings.from_env(),data_dir=DATA,database=Path(self.tmp.name)/"app.sqlite",teacher_token="test-teacher-key",
                              app_token="test-class-key",enable_ai=True,llm_key="test-dummy",llm_model="test-model",trusted_host_auth=False)
        self.app=create_app(self.settings,self.provider);self.client=TestClient(self.app)
    def tearDown(self): self.client.close();self.tmp.cleanup()
    def assess(self,mode="demo",text=None,task=None):
        r=self.client.post('/api/assess',json={"task_id":task or FIXTURE['task_id'],"text":text or FIXTURE['initial']['text'],"mode":mode},headers={"X-KEDU-App-Token":"test-class-key"})
        self.assertEqual(r.status_code,200,r.text);return r.json()
    def test_rewrite_preserves_original_and_frozen_task(self):
        out=self.assess();first=out['report'];headers={"X-KEDU-Owner-Token":out['owner_token']}
        r=self.client.post('/api/rewrite',headers=headers,json={"parent_attempt_id":first['attempt_id'],"text":FIXTURE['revision']['text']})
        self.assertEqual(r.status_code,200,r.text);second=r.json()['report']
        self.assertEqual(second['task'],first['task'])
        self.assertEqual(sum(c['improved'] for c in second['comparison']['changes']),2)
        hist=self.client.get('/api/attempts/'+first['attempt_id']+'/history',headers=headers).json()['attempts']
        self.assertEqual(len(hist),2);self.assertEqual(hist[0],first);self.assertNotEqual(hist[0]['original_text'],hist[1]['original_text'])
        self.assertFalse(second['audit']['api_called']);self.assertEqual(self.provider.calls,[])
    def test_isolation_and_basic_header_coexist(self):
        out=self.assess();path='/api/attempts/'+out['report']['attempt_id']
        self.assertEqual(self.client.get(path).status_code,403)
        self.assertEqual(self.client.get(path,headers={'X-KEDU-Owner-Token':'wrong'}).status_code,403)
        self.assertEqual(self.client.get(path,headers={'Authorization':'Basic dGVzdDp0ZXN0','X-KEDU-Owner-Token':out['owner_token']}).status_code,200)
    def test_demo_rejects_arbitrary_essay(self):
        r=self.client.post('/api/assess',json={'task_id':FIXTURE['task_id'],'text':'저는 학생이에요.','mode':'demo'})
        self.assertEqual(r.status_code,422);self.assertEqual(len(self.provider.calls),0)
    def test_no_invented_length_for_free_writing(self):
        out=self.assess('ai','저는 오늘 공부했어요.',task='FREE_V1')['report']
        self.assertIsNone(out['length']['minimum']);self.assertFalse(out['length']['auto_penalty']);self.assertIsNone(out['rubric'])
        self.assertTrue(out['audit']['api_called']);self.assertEqual(len(self.provider.calls),1)
        self.assertEqual(self.provider.calls[0][0]['task']['min_sentences'],None)
    def test_ai_requires_access_code(self):
        r=self.client.post('/api/assess',json={'task_id':'FREE_V1','text':'안녕하세요.','mode':'ai'})
        self.assertEqual(r.status_code,403);self.assertFalse(self.provider.calls)
    def test_invalid_model_quote_retries_then_rejects(self):
        self.provider.invalid=True
        r=self.client.post('/api/assess',json={'task_id':'FREE_V1','text':'안녕하세요.','mode':'ai'},headers={'X-KEDU-App-Token':'test-class-key'})
        self.assertEqual(r.status_code,503);self.assertEqual(len(self.provider.calls),2);self.assertIsNotNone(self.provider.calls[1][1]);self.assertEqual(self.app.state.store.queue(),[])
    def test_teacher_review_is_separate_and_requires_all_items(self):
        out=self.assess();r=out['report'];path='/api/teacher/attempts/'+r['attempt_id']+'/reviews'
        body={'reviewer':'R1','decision':'approved'}
        self.assertEqual(self.client.post(path,json=body).status_code,403)
        h={'X-KEDU-Teacher-Token':'test-teacher-key'}
        self.assertEqual(self.client.post(path,json=body,headers=h).status_code,422)
        body.update(goal_reviews=[{'goal_id':g['id'],'result':'확인 필요','note':'검토 의견'} for g in r['task']['goals']],correction_reviews=[{'correction_id':c['id'],'decision':'reject'} for c in r['analysis']['corrections']])
        self.assertEqual(self.client.post(path,json=body,headers=h).status_code,200)
        fetched=self.client.get('/api/attempts/'+r['attempt_id'],headers={'X-KEDU-Owner-Token':out['owner_token']}).json()
        self.assertEqual(fetched['report'],r);self.assertEqual(len(fetched['teacher_reviews']),1)
    def test_unknown_goals_and_made_up_sources_rejected(self):
        task=self.app.state.service.task(FIXTURE['task_id'])
        for field,value in [('goal_id','invented'),('source_ids',['made-up-page'])]:
            raw=deepcopy(FIXTURE['initial']['analysis']);raw['checks'][0][field]=value
            with self.assertRaises(ValueError):validate_analysis(raw,task,FIXTURE['initial']['text'],FIXTURE['sources'],None)
    def test_empty_evidence_not_passed(self):
        task=self.app.state.service.task(FIXTURE['task_id']);raw=deepcopy(FIXTURE['initial']['analysis']);raw['checks'][0]['evidence']=['']
        out=validate_analysis(raw,task,FIXTURE['initial']['text'],FIXTURE['sources'],None)
        self.assertEqual(out.checks[0].result,'확인 필요')
    def test_source_page_readable_and_escaped(self):
        r=self.client.get('/sources/concept_3A_0054');self.assertEqual(r.status_code,200);self.assertIn('교재 쪽수 미제공',r.text);self.assertNotIn('"metadata"',r.text)
    def test_rewrite_cannot_replace_conditions(self):
        out=self.assess();r=self.client.post('/api/rewrite',headers={'X-KEDU-Owner-Token':out['owner_token']},json={'parent_attempt_id':out['report']['attempt_id'],'text':'오늘 공부했어요.','task_id':'FREE_V1'})
        self.assertEqual(r.status_code,422)


class CorpusTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.corpus=Corpus(DATA)
    def test_counts_and_missing_scores(self):
        stats=self.corpus.stats();self.assertEqual(stats['datasets'],{'kolla':1418,'l2k_arg':484});self.assertEqual(stats['l2k_scored'],363);self.assertEqual(stats['textbook_entries'],1265)
        rows=[r for r in self.corpus.records if r['dataset']=='l2k_arg'];self.assertEqual(sum(x['scores'] is None for x in rows),121)
        self.assertTrue(all(x['essay_id'] is None and not x['evaluation_eligible'] for x in self.corpus.records if x['dataset']=='kolla'))
    def test_participant_split_and_holdout_exclusion(self):
        rows=[r for r in self.corpus.records if r['dataset']=='l2k_arg'];groups={}
        for r in rows:groups.setdefault(r['participant_id'],set()).add(r['split'])
        self.assertTrue(all(len(v)==1 for v in groups.values()));self.assertEqual(sum(r['split']=='holdout' for r in rows),80)
        sample=rows[10];found=self.corpus.retrieve(sample['source_text'],'argumentative',sample['id'])
        self.assertTrue(all(x['split']!='holdout' and x.get('participant_id')!=sample['participant_id'] for x in found))
    def test_no_l2k_argument_criteria_for_personal_plan(self):
        found=self.corpus.retrieve(FIXTURE['initial']['text'],'personal_plan');self.assertTrue(all(r['dataset']=='kolla' for r in found))
    def test_m2_two_refs_and_invalid_span(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'x.m2';p.write_text('S 저는 학교에 공부해요 .\nA 1 2|||PART|||학교에서|||REQUIRED|||-NONE-|||0\nA -1 -1|||noop|||-NONE-|||REQUIRED|||-NONE-|||1\n')
            rows=parse_m2(p);self.assertEqual(len(rows[0]['references']),2);self.assertEqual(rows[0]['references'][0]['text'],'저는 학교에서 공부해요 .')
            p.write_text('S 가요 .\nA 0 9|||ERR|||수정|||REQUIRED|||-NONE-|||0\n')
            with self.assertRaises(ValueError):parse_m2(p)
    def test_actual_reimport_matches_snapshot(self):
        raw=DATA/'raw';parsed=parse_l2k(raw/'l2k_jsonl',raw/'l2k_scores');saved=[x for x in self.corpus.records if x['dataset']=='l2k_arg'];self.assertEqual(parsed,saved)
        self.assertEqual(parse_m2(raw/'kolla_m2'),[x for x in self.corpus.records if x['dataset']=='kolla'])
    def test_textbook_homonyms_remain_distinct(self):
        rows=[x for x in self.corpus.textbooks if x['targets']==['짜다']];self.assertGreaterEqual(len(rows),2);self.assertNotEqual(rows[0]['excerpt'],rows[-1]['excerpt'])


if __name__=='__main__':unittest.main()
