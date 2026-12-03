"""Stateful learning actions must never change the original assessment."""
from copy import deepcopy
import uuid
import unittest
import test_coaching as core
from kedu_coaching.storage import Store

class LearningActions(unittest.TestCase):
    setUp=core.API.setUp
    tearDown=core.API.tearDown
    assess=core.API.assess

    def setup_report(self):
        out=self.assess();r=out['report']
        return r,{'X-KEDU-Owner-Token':out['owner_token']},'/api/attempts/'+r['attempt_id']

    def event(self,r):
        return {'event_id':str(uuid.uuid4()),'kind':'example_opened','target_kind':'correction','target_id':r['analysis']['corrections'][0]['id']}

    def test_event_ownership_targets_and_retry(self):
        r,h,path=self.setup_report();body=self.event(r)
        self.assertEqual(self.client.post(path+'/events',json=body).status_code,403)
        for _ in range(2):self.assertEqual(self.client.post(path+'/events',headers=h,json=body).status_code,200)
        got=self.client.get(path,headers=h).json();self.assertEqual(len(got['activity']['events']),1);self.assertEqual(got['report'],r)
        invalid={**body,'event_id':str(uuid.uuid4()),'target_id':'invented'}
        self.assertEqual(self.client.post(path+'/events',headers=h,json=invalid).status_code,422)
        conflict={**body,'kind':'hint_acknowledged'}
        self.assertEqual(self.client.post(path+'/events',headers=h,json=conflict).status_code,409)

    def test_activity_ids_cannot_cross_owners(self):
        r,h,path=self.setup_report();body=self.event(r);self.client.post(path+'/events',headers=h,json=body)
        _,h2,path2=self.setup_report()
        self.assertEqual(self.client.post(path2+'/events',headers=h2,json=body).status_code,409)
        self.assertEqual(self.client.get(path,headers=h2).status_code,403)

    def test_toggle_requires_setting_and_no_arbitrary_payload(self):
        r,h,path=self.setup_report();body={'event_id':str(uuid.uuid4()),'kind':'english_toggled','target_kind':'report','target_id':r['attempt_id']}
        self.assertEqual(self.client.post(path+'/events',headers=h,json=body).status_code,422)
        self.assertEqual(self.client.post(path+'/events',headers=h,json={**body,'enabled':False}).status_code,200)
        self.assertEqual(self.client.post(path+'/events',headers=h,json={**self.event(r),'full_text':'do not log arbitrary text'}).status_code,422)

    def test_clarification_requires_teacher_resolution_and_preserves_original(self):
        r,h,path=self.setup_report();cid=r['analysis']['corrections'][0]['id'];request_id=str(uuid.uuid4())
        body={'request_id':request_id,'correction_id':cid,'message':'장소를 말하려고 했어요.'}
        for _ in range(2):self.assertEqual(self.client.post(path+'/clarifications',headers=h,json=body).status_code,200)
        teacher={'X-KEDU-Teacher-Token':'test-teacher-key'}
        queue=self.client.get('/api/teacher/queue',headers=teacher).json()['items'];self.assertEqual(queue[0]['pending_clarifications'],1)
        review={'reviewer':'R1','decision':'approved','goal_reviews':[{'goal_id':g['id'],'result':'확인 필요'} for g in r['task']['goals']],
                'correction_reviews':[{'correction_id':c['id'],'decision':'accept'} for c in r['analysis']['corrections']]}
        endpoint='/api/teacher/attempts/'+r['attempt_id']+'/reviews'
        self.assertEqual(self.client.post(endpoint,headers=teacher,json=review).status_code,422)
        review['clarification_reviews']=[{'request_id':request_id,'status':'resolved','response':'장소라면 ‘에서’를 쓰면 됩니다.'}]
        self.assertEqual(self.client.post(endpoint,headers=teacher,json=review).status_code,200)
        got=self.client.get(path,headers=h).json();self.assertEqual(got['report'],r);self.assertEqual(got['activity']['clarifications'][0]['resolution']['status'],'resolved')

    def test_unrelated_clarification_and_teacher_ids_rejected(self):
        r,h,path=self.setup_report()
        body={'request_id':str(uuid.uuid4()),'correction_id':'missing','message':'설명'}
        self.assertEqual(self.client.post(path+'/clarifications',headers=h,json=body).status_code,422)
        review={'reviewer':'R1','decision':'changes_requested','clarification_reviews':[{'request_id':'missing','status':'resolved','response':'답변'}]}
        self.assertEqual(self.client.post('/api/teacher/attempts/'+r['attempt_id']+'/reviews',headers={'X-KEDU-Teacher-Token':'test-teacher-key'},json=review).status_code,422)

    def test_optional_practice_separate_from_attempts_and_idempotent(self):
        r,h,path=self.setup_report();concept=r['analysis']['concepts'][0]
        body={'submission_id':str(uuid.uuid4()),'term':concept['term'],'text':concept['examples'][0]['sentence']}
        for _ in range(2):
            out=self.client.post(path+'/practice',headers=h,json=body);self.assertEqual(out.status_code,200,out.text)
        data=out.json();p=data['activity']['payload']['report']
        self.assertEqual(p['analysis']['checks'][0]['result'],'확인 필요');self.assertFalse(p['audit']['api_called']);self.assertTrue(p['practice_context']['matches_shown_example'])
        self.assertIsNone(p['task']['min_sentences']);self.assertIsNone(p['rubric']);self.assertEqual(len(data['bundle']['practices']),1)
        hist=self.client.get(path+'/history',headers=h).json();self.assertEqual(hist['attempts'],[r]);self.assertEqual(len(hist['activity_history'][0]['activity']['practices']),1)
        self.assertEqual(self.provider.calls,[])

    def test_practice_term_and_access_validated(self):
        r,h,path=self.setup_report();body={'submission_id':str(uuid.uuid4()),'term':'새로 지어낸 단어','text':'저는 공부해요.'}
        self.assertEqual(self.client.post(path+'/practice',json=body).status_code,403)
        self.assertEqual(self.client.post(path+'/practice',headers=h,json=body).status_code,422)
        self.assertFalse(self.app.state.store.activity_bundle(r['attempt_id'])['practices'])

    def test_practice_teacher_feedback_does_not_regrade_parent(self):
        r,h,path=self.setup_report();body={'submission_id':str(uuid.uuid4()),'term':r['analysis']['concepts'][0]['term'],'text':'규칙적으로 공부해요.'}
        self.client.post(path+'/practice',headers=h,json=body)
        review={'reviewer':'R1','decision':'changes_requested','practice_reviews':[{'practice_id':body['submission_id'],'result':'O','feedback':'생활 습관을 나타내는 뜻으로 적절해요.'}]}
        result=self.client.post('/api/teacher/attempts/'+r['attempt_id']+'/reviews',headers={'X-KEDU-Teacher-Token':'test-teacher-key'},json=review);self.assertEqual(result.status_code,200,result.text)
        got=self.client.get(path,headers=h).json();self.assertEqual(got['report'],r);self.assertEqual(got['activity']['practices'][0]['teacher_review']['result'],'O')

    def test_rewrite_captures_support_and_intent_without_new_conditions(self):
        seen=[]
        async def provider(payload,repair=None):
            seen.append(deepcopy(payload));key='initial' if len(seen)==1 else 'revision';raw=deepcopy(core.FIXTURE[key]['analysis'])
            for item in [*raw['checks'],*raw['corrections'],*raw['concepts']]:item['source_ids']=[]
            return raw,{'provider_model':'fixture-test'}
        self.provider.analyze=provider
        out=self.assess('ai');r=out['report'];h={'X-KEDU-Owner-Token':out['owner_token'],'X-KEDU-App-Token':'test-class-key'};path='/api/attempts/'+r['attempt_id']
        self.client.post(path+'/events',headers=h,json=self.event(r))
        self.client.post(path+'/clarifications',headers=h,json={'request_id':str(uuid.uuid4()),'correction_id':r['analysis']['corrections'][0]['id'],'message':'책을 읽는 장소를 말했어요.'})
        response=self.client.post('/api/rewrite',headers=h,json={'parent_attempt_id':r['attempt_id'],'text':core.FIXTURE['revision']['text']});self.assertEqual(response.status_code,200,response.text)
        new=response.json()['report'];self.assertEqual(new['task'],r['task']);self.assertEqual(len(seen[1]['learner_intent_notes']),1);self.assertEqual(len(new['audit']['support_before_rewrite']['events']),1)
        self.assertTrue(all(not x['improved'] for x in new['comparison']['changes']));self.assertIn('미해결',new['comparison']['note'])
        later=self.client.post('/api/rewrite',headers=h,json={'parent_attempt_id':new['attempt_id'],'text':core.FIXTURE['revision']['text']});self.assertEqual(later.status_code,200,later.text);self.assertEqual(len(seen[-1]['learner_intent_notes']),1);self.assertTrue(all(not x['improved'] for x in later.json()['report']['comparison']['changes']))

    def test_ai_practice_is_a_separate_model_request_and_needs_access_code(self):
        async def provider(payload,repair=None):
            self.provider.calls.append(deepcopy(payload))
            if payload['task']['id'].startswith('PRACTICE-'):
                return {'summary_lines':['선택 연습을 확인했어요.'],'checks':[{'goal_id':'practice.usage','result':'O','evidence':[payload['learner_original']],'feedback':'문맥에 맞는 사용입니다.'}]},{'provider_model':'test'}
            raw=deepcopy(core.FIXTURE['initial']['analysis'])
            for item in [*raw['checks'],*raw['corrections'],*raw['concepts']]:item['source_ids']=[]
            return raw,{'provider_model':'test'}
        self.provider.analyze=provider;out=self.assess('ai');r=out['report'];path='/api/attempts/'+r['attempt_id'];h={'X-KEDU-Owner-Token':out['owner_token']}
        body={'submission_id':str(uuid.uuid4()),'term':'규칙적','text':'저는 규칙적으로 공부해요.'}
        self.assertEqual(self.client.post(path+'/practice',headers=h,json=body).status_code,403)
        h['X-KEDU-App-Token']='test-class-key'
        for _ in range(2):response=self.client.post(path+'/practice',headers=h,json=body);self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(len(self.provider.calls),2);practice=response.json()['activity']['payload']['report'];self.assertTrue(practice['audit']['api_called']);self.assertEqual(practice['analysis']['checks'][0]['result'],'O')
        self.assertEqual(self.client.get(path+'/history',headers=h).json()['attempts'],[r])

    def test_database_reopen_preserves_attempts_and_activities(self):
        r,h,path=self.setup_report();self.client.post(path+'/events',headers=h,json=self.event(r));reopened=Store(self.settings.database)
        self.assertEqual(reopened.get_attempt(r['attempt_id']),r);self.assertEqual(len(reopened.activity_bundle(r['attempt_id'])['events']),1)
