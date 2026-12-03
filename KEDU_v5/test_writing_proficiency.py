import unittest
from utils.writing_proficiency import grade_result, topics_for, assess, GradeEstimate, AnalyticJudgment
class TestProficiency(unittest.TestCase):
    def test_boundaries(self):
        for n,expected in [(49,2),(50,3),(90,3),(91,4)]:
            self.assertEqual(grade_result(3,dict(content=30,structure=min(30,n-30),language=max(0,n-60)))['final_grade'],expected)
        self.assertEqual(grade_result(1,dict(content=0,structure=0,language=0))['final_grade'],1)
        self.assertEqual(grade_result(6,dict(content=30,structure=30,language=40))['final_grade'],6)
    def test_scale_conversion(self):
        r=grade_result(2,dict(content=24,structure=19,language=32))
        self.assertEqual(r['scales'],dict(content=4,structure=3,language=4))
        self.assertEqual(r['converted_score'],29)
    def test_topics(self):
        self.assertIn('올해의 계획',topics_for('1'))
        self.assertNotIn('올해의 계획',topics_for('3B'))
        self.assertIn('기후 위기와 해결 방안',topics_for('3B'))
    def test_invalid(self):
        with self.assertRaises(ValueError): grade_result(3,dict(content=31,structure=20,language=20))
    def test_assessment_mock(self):
        def ask(llm,schema,prompt,data):
            if schema is GradeEstimate:return schema(grade=3,rationale='근거',quotes=['한국'],limitations=[])
            return schema(criteria=[dict(criterion=k,score=v,rationale='근거',quotes=['한국']) for k,v in [('content',24),('structure',19),('language',32)]])
        self.assertEqual(assess(ask,None,{},'한국에 갔어요')['final_grade'],3)
        self.assertEqual(assess(ask,None,{},'')['status'],'not_assessable')
        self.assertEqual(assess(ask,None,{},'다른 답')['status'],'review_required')
if __name__=='__main__':unittest.main()
