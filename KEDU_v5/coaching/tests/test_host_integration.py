"""Exercise the real host routes/middleware with only the original LLM workflow stubbed."""
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient


class HostIntegration(unittest.TestCase):
    def setUp(self):
        default=Path(__file__).resolve().parents[2]
        self.root=Path(os.getenv('KEDU_TEST_HOST_ROOT',str(default))).resolve()
        if not (self.root/'web/app.py').exists():self.skipTest('Run this test from an integrated deployment root')
        self.tmp=tempfile.TemporaryDirectory()
        def module(name,**attrs):
            result=types.ModuleType(name);result.__dict__.update(attrs);return result
        setting=module('config.settings',OPENAI_API_KEY='',OPENAI_MODEL='test-disabled',RUNTIME_DIR=Path(self.tmp.name),OUTPUT_DIR=Path(self.tmp.name)/'outputs',LOG_DIR=Path(self.tmp.name)/'logs')
        self.mods=patch.dict(sys.modules,{'config':module('config'),'config.settings':setting,'state':module('state',create_initial_state=lambda *a,**k:{}),
            'workflow':module('workflow',build_workflow=lambda **k:None),
            'langgraph.checkpoint.sqlite':module('langgraph.checkpoint.sqlite',SqliteSaver=object),'langgraph.types':module('langgraph.types',Command=lambda **k:k)})
        self.env=patch.dict(os.environ,{'KEDU_WEB_USER':'test-user','KEDU_WEB_PASSWORD':'test-password-long-enough','KEDU_PUBLIC_ORIGIN':'http://testserver','KEDU_ENABLE_AI':'0','KEDU_TEACHER_TOKEN':'test-teacher-key'})
        self.mods.start();self.env.start();sys.path.insert(0,str(self.root))
        spec=importlib.util.spec_from_file_location('kedu_host_under_test',self.root/'web/app.py');self.host=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.host)
        rubric=json.loads((self.root/'data/evaluation/02_tribble.json').read_text())
        self.values={'session_id':'12345678-1234-1234-1234-123456789abc','level':'3A','current_task':{'task_id':'old-task','items':[{'stimulus':'지난 일을 쓰세요.','instruction':'3문장으로 쓰세요.','response_format':'짧은 글','answer_key_or_rubric':rubric,'target_ids':[]}]},
            'evaluation_result':{'status':'completed','item_results':[{'learner_answer':'저는 공부했어요.','rubric':{'criteria':[{'criterion':x['id'],'score':1,'rationale':'이전 판단','quotes':['저는 공부했어요.']} for x in rubric['criteria']],'errors':[]}}]},'learner_response':{'unchanged':'yes'}}
        self.host.app.state.saver=types.SimpleNamespace(get_tuple=lambda _:True,list=lambda _:[])
        self.host.app.state.graph=types.SimpleNamespace(get_state=lambda _:types.SimpleNamespace(values=self.values,tasks=[],next=[]))
        self.client=TestClient(self.host.app)
    def tearDown(self):
        if not hasattr(self,'client'):return
        self.client.close();self.env.stop();self.mods.stop();sys.path.remove(str(self.root));self.tmp.cleanup()
    @property
    def auth(self):return ('test-user','test-password-long-enough')
    def test_mount_remains_behind_basic_auth(self):
        self.assertEqual(self.client.get('/coaching/api/config').status_code,401)
        self.assertEqual(self.client.get('/coaching/api/config',auth=self.auth).status_code,200)
        self.assertEqual(self.client.get('/',auth=self.auth).status_code,200)
        self.assertEqual(self.client.get('/assets-kedu/results.js',auth=self.auth).status_code,200)
    def test_original_origin_check_preserved(self):
        path='/api/sessions/'+self.values['session_id']+'/coaching'
        self.assertEqual(self.client.post(path,json={'text':'다시 써요.'},auth=self.auth).status_code,403)
        self.assertEqual(self.client.post(path,json={'text':'다시 써요.'},auth=self.auth,headers={'Origin':'https://other.example'}).status_code,403)
    def test_open_coaching_without_regrading(self):
        path='/api/sessions/'+self.values['session_id']+'/coaching'
        result=self.client.post(path,json={},auth=self.auth,headers={'Origin':'http://testserver'})
        self.assertEqual(result.status_code,200,result.text);out=result.json();report=out['report']
        self.assertEqual(report['phase'],'initial');self.assertFalse(report['audit']['api_called']);self.assertEqual(report['original_text'],'저는 공부했어요.')
        self.assertEqual(report['legacy_original']['evaluation'],self.values['evaluation_result'])

    def test_historical_task_bridge_is_lossless(self):
        path='/api/sessions/'+self.values['session_id']+'/coaching'
        result=self.client.post(path,json={'text':'다시 공부했어요.'},auth=self.auth,headers={'Origin':'http://testserver'})
        self.assertEqual(result.status_code,200,result.text)
        out=result.json();r=out['report'];self.assertIn('3문장으로 쓰세요.',r['task']['instruction']);self.assertNotIn('5문장',r['task']['instruction']);self.assertIsNone(r['task']['min_sentences'])
        h=self.client.get('/coaching/api/attempts/'+r['attempt_id']+'/history',auth=self.auth,headers={'X-KEDU-Owner-Token':out['owner_token']})
        self.assertEqual(h.status_code,200,h.text);baseline=h.json()['attempts'][0]
        self.assertEqual(baseline['legacy_original']['evaluation'],self.values['evaluation_result']);self.assertEqual(baseline['original_text'],'저는 공부했어요.');self.assertEqual(r['audit']['mode'],'checklist')


if __name__=='__main__':unittest.main()
