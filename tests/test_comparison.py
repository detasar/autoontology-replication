import copy
import unittest
from aobench.compare import compare, paired


def outcome(arm, scores, ids=None):
    ids = ids or [str(i) for i in range(len(scores))]
    return {'summary':{'arm':arm,'planned':len(ids),'cohort_sha256':'same','metric':'AMA_binary','ids':ids},
            'items':[{'id':key,'cluster':'c'+str(i//2),'status':'graded' if v is not None else 'missing_grade','score':v}
                     for i,(key,v) in enumerate(zip(ids,scores))]}


class ComparisonTests(unittest.TestCase):
    def test_full_language_assignment_primary_and_diagnostic_denominators(self):
        ids = [f'MultiSpider:{i}:es' for i in range(1034)] + [f'MultiSpider:{i}:en' for i in range(156)]
        a = outcome('raw', [0]*1034+[1]*156, ids)
        b = outcome('ontology', [1]*1034+[0]*156, ids)
        assignment = [{'id':key, 'cluster':'db'} for key in ids]
        for source in (a,b):
            for row in source['items']:
                row['cluster'] = 'db'
        result = compare(a,b,assignment)
        self.assertEqual(result['assignment_total'],1190)
        self.assertEqual(result['nominal'],1034)
        self.assertEqual(result['paired']['n'],1034)
        self.assertEqual(result['paired']['delta'],1)
        self.assertEqual(result['arms']['raw']['accuracy_assigned'],0)
        self.assertEqual(result['arms']['raw']['statuses'],{'graded':1034})
        self.assertEqual(result['english_diagnostics']['nominal'],156)
        self.assertEqual(result['english_diagnostics']['paired']['delta'],-1)
        self.assertEqual(result['spanish_minus_english_intervention']['n'],156)
        b['summary']['ids'] = ids[:-1]
        with self.assertRaisesRegex(ValueError,'assignment mismatch'):
            compare(a,b,assignment)

    def test_sql_unobserved_failures_and_observed_invalid(self):
        statuses = ['generation_error','missing','unknown_outcome','invalid_sql','result_mismatch','correct']
        a,b = outcome('raw',[0]*6),outcome('ontology',[0]*6)
        for source in (a,b):
            source['summary']['metric'] = 'single_DB_unordered_set_execution_match'
            for row,status in zip(source['items'],statuses):
                row.pop('score')
                row.update(status=status, correct=status=='correct')
        assignment = [{'id':str(i),'cluster':'c'+str(i//2)} for i in range(6)]
        result = compare(a,b,assignment)
        self.assertEqual(result['status'],'PARTIAL')
        self.assertEqual(result['arms']['raw']['n'],3)
        self.assertEqual(result['arms']['raw']['coverage'],.5)
        self.assertAlmostEqual(result['arms']['raw']['accuracy_assigned'],1/6,places=7)
        self.assertEqual(result['binary_transitions']['0->0'],5)
        a['items'][0]['correct'] = True
        with self.assertRaises(ValueError):
            compare(a,b,assignment)

    def test_sql_prediction_evaluator_error_is_unobserved(self):
        a, b = outcome('raw', [0, 0, 0]), outcome('ontology', [0, 0, 0])
        for source in (a, b):
            source['summary'].update(metric='single_DB_unordered_set_execution_match', generated=3)
            for row, status in zip(source['items'], ('evaluator_error', 'invalid_sql', 'correct')):
                row.pop('score')
                row.update(status=status, correct=status == 'correct')
        result = compare(a, b, [{'id':str(i), 'cluster':'c'+str(i//2)} for i in range(3)])
        self.assertEqual(result['status'], 'PARTIAL')
        self.assertEqual(result['arms']['raw']['n'], 2)
        self.assertEqual(result['arms']['raw']['accuracy_observed'], .5)
        self.assertAlmostEqual(result['arms']['raw']['accuracy_assigned'], 1/3, places=7)
        self.assertEqual(result['arms']['raw']['statuses']['evaluator_error'], 1)
        self.assertEqual(a['summary']['generated'], 3)
        self.assertEqual(result['evaluator_invalid_ids'], [])

    def test_paired_failures_and_all_transitions(self):
        a,b = outcome('raw',[0,0,1,1]),outcome('ontology',[None,1,0,1])
        assignment = [{'id':str(i),'cluster':'c'+str(i//2)} for i in range(4)]
        result = compare(a,b,assignment)
        self.assertEqual(result['nominal'],4)
        self.assertEqual(result['arms']['ontology']['n'],3)
        self.assertEqual(result['arms']['ontology']['accuracy_assigned'],.5)
        self.assertEqual(result['binary_transitions'],{'0->0':1,'0->1':1,'1->0':1,'1->1':1})
        self.assertEqual(result['paired']['delta'],0)
        self.assertEqual(result['status'],'PARTIAL')
        self.assertEqual(result,compare(a,b,assignment))
        self.assertEqual(result['paired']['bootstrap_replicates'],10000)
        self.assertEqual(result['paired']['seed'],20261127)
        self.assertEqual(result['paired']['leave_one_cluster_out'],[-.5,.5])

    def test_assignment_mismatch_and_nonfinite(self):
        a,b = outcome('raw',[0]),outcome('ontology',[1])
        assigned = [{'id':'0','cluster':'c0'}]
        for bad in ('foreign','duplicate','nan','cluster','metric'):
            changed = copy.deepcopy(b)
            if bad=='foreign': changed['items'][0]['id']='other'
            if bad=='duplicate': changed['items']*=2
            if bad=='nan': changed['items'][0]['score']=float('nan')
            if bad=='cluster': changed['items'][0]['cluster']='other'
            if bad=='metric': changed['summary']['metric']='BEAM_atomic_credit'
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                compare(a,changed,assigned)

    def test_absent_items_remain_in_assigned_denominator(self):
        a,b = outcome('raw',[1,1]),outcome('ontology',[0,1])
        b['items'].pop()
        result = compare(a,b,[{'id':str(i),'cluster':'c0'} for i in range(2)])
        self.assertEqual(result['paired']['n'],2)
        self.assertEqual(result['paired']['delta'],-1)
        self.assertEqual(result['arms']['ontology']['n'],1)

    def test_spanish_english_underlying_id_alignment(self):
        ids = ['MultiSpider:7:es','MultiSpider:7:en','MultiSpider:8:es']
        a,b = outcome('raw',[0,1,0],ids),outcome('ontology',[1,0,1],ids)
        assignment = [{'id':key,'cluster':'db'} for key in ids]
        for obj in (a,b):
            for row in obj['items']: row['cluster']='db'
        result = compare(a,b,assignment)
        self.assertEqual(result['spanish_minus_english_intervention']['n'],1)
        self.assertEqual(result['spanish_minus_english_intervention']['delta'],2)
        self.assertEqual(result['language_effects']['es']['n'],2)

    def test_beam_fractional_and_invalid_gold(self):
        a,b = outcome('raw',[.5,1]),outcome('ontology',[1,.5])
        for obj in (a,b): obj['summary']['metric']='BEAM_atomic_credit'
        result = compare(a,b,[{'id':str(i),'cluster':'c0'} for i in range(2)])
        self.assertIsNone(result['binary_transitions'])
        for obj in (a,b):
            obj['items'][0].update(status='evaluator_invalid_timeout',score=None)
        result = compare(a,b,[{'id':str(i),'cluster':'c0'} for i in range(2)])
        self.assertEqual(result['valid_assigned'],1)
        self.assertEqual(result['evaluator_invalid_ids'],['0'])
