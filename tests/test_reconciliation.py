import unittest
from grass_yard.counter.service import example,hoppers,weights
from grass_yard.reconciliation.service import audited, closed_profile, compare_discrepancy, context_evidence, inspect, range_completeness, retained_evidence, weigh_skew
from grass_yard.yard.service import read


class TestChecks(unittest.TestCase):
    def setUp(self):
        self.yard=read(example())
        self.normal=self.yard.beds['S10']
        self.fault=self.yard.beds['S12']
        self.screen=hoppers()
        self.weights=weights()

    def test_same_screen_histogram_hides_change_in_absolute_discrepancy(self):
        one=inspect(self.yard,self.normal,self.weights,self.screen)
        two=inspect(self.yard,self.fault,self.weights,self.screen)
        report=compare_discrepancy(one,two)
        self.assertTrue(report['only_normalized_equal'])
        self.assertEqual(report['increment_kg'],20)
        self.assertEqual(one.state,'closed')
        self.assertEqual(one.discrepancy,0)
        self.assertEqual(two.discrepancy,20)

    def test_equal_recovery_magnitude_has_different_provenance(self):
        verified=audited(self.yard,self.fault,self.weights,self.screen)
        misplaced=audited(self.yard,self.fault,weights('r10'),self.screen)
        self.assertEqual(verified['screen_share'],misplaced['screen_share'])
        self.assertEqual(verified['discrepancy_kg'],misplaced['discrepancy_kg'])
        self.assertEqual(verified['weigh_return_summary']['eligible_by_grade']['fine'],20)
        self.assertEqual(misplaced['weigh_return_summary']['eligible_total_kg'],0)
        self.assertEqual(misplaced['returns'][0]['status'],'different_run')

    def test_incomplete_grades_remain_unknown_instead_of_assigned_to_fine(self):
        partial=[row for row in self.screen if row['bed']!=self.fault.name or row['grade']!='fine']
        current=inspect(self.yard,self.fault,self.weights,partial)
        self.assertEqual(current.state,'needs_screen')
        self.assertEqual(range_completeness(current),{'measured_kg':90,'unmeasured_grades':['fine'],'inbound_kg':120,
                                                        'maximum_unclassified_kg':30,'consistency':True})
        self.assertEqual(weigh_skew(current)['unexplained_kg'],None)

    def test_source_trace_preserves_independent_weight_and_screen_signatures(self):
        verified=inspect(self.yard,self.normal,self.weights,self.screen)
        report=closed_profile(verified)
        self.assertEqual(report['total_kg'],100)
        self.assertEqual([item['kg'] for item in report['components']],[10,30,60])
        known=retained_evidence(verified)
        self.assertIn('inbound_evidence',known)
        self.assertNotEqual(known['inbound_evidence'],known['screen_evidence']['fine']['source'])
        source=context_evidence(verified)
        self.assertEqual([row['type'] for row in source],['inbound','screen','screen','screen'])

    def test_zero_totals_and_negative_mass_balance_do_not_create_certified_stock(self):
        zero={**self.weights[0],'gross_kg':13}
        hoppers=[{**row,'gross_kg':row['tare_kg']} for row in self.screen]
        empty=inspect(self.yard,self.normal,[zero],hoppers)
        self.assertEqual(empty.state,'empty')
        self.assertEqual(closed_profile(empty)['components'],[])
        over=inspect(self.yard,self.normal,[zero],self.screen)
        self.assertEqual(over.state,'overweight')
        self.assertEqual(over.discrepancy,-100)

    def test_active_conflict_is_independent_of_the_apparent_amount(self):
        new={**self.weights[2],'grade':'mid'}
        result=inspect(self.yard,self.fault,[new,*self.weights],self.screen)
        self.assertEqual(weigh_skew(result)['conflicting_tickets'],['recover-12'])
        self.assertEqual(weigh_skew(result)['return_kg'],0)
        self.assertEqual(weigh_skew(result)['unexplained_kg'],20)
