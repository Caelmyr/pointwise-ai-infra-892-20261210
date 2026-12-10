import unittest
from grass_yard.counter.service import example,hoppers
from grass_yard.screens.service import histogram, percentile_at, precise_scale_contribution, proportions, screen, screen_changes, series_by_grade, source_timeline
from grass_yard.yard.service import read


class TestChecks(unittest.TestCase):
    def setUp(self):
        self.yard=read(example())
        self.bed=self.yard.beds['S10']
        self.rows=hoppers()[:3]

    def test_normal_weights_show_known_three_bin_shape(self):
        actual=screen(self.yard,self.bed,self.rows)
        self.assertTrue(actual['complete'])
        self.assertEqual(actual['total_kg'],100)
        shape=histogram(actual)['histogram']
        self.assertEqual([item['share'] for item in shape],['1/10','3/10','3/5'])
        self.assertEqual([item['through'] for item in shape],['1/10','2/5','1'])

    def test_known_zero_and_blank_bins_have_distinct_evidence_states(self):
        known={**self.rows[0],'gross_kg':self.rows[0]['tare_kg']}
        blank={**self.rows[0],'edition':3,'blank':True}
        accepted=screen(self.yard,self.bed,[known,blank,*self.rows[1:]])
        self.assertEqual(accepted['grades'][0]['kg'],0)
        self.assertTrue(accepted['complete'])
        self.assertEqual(accepted['rejected'][0]['status'],'blank')
        unknown=screen(self.yard,self.bed,[blank,*self.rows[1:]])
        self.assertFalse(unknown['complete'])
        self.assertIsNone(unknown['grades'][0]['kg'])

    def test_higher_revision_conflict_is_never_resolved_by_arrival_order(self):
        modified={**self.rows[0],'edition':2,'gross_kg':19}
        conflict={**modified,'gross_kg':20}
        rows=[modified,*self.rows,conflict]
        actual=screen(self.yard,self.bed,rows)
        self.assertEqual(actual,screen(self.yard,self.bed,reversed(rows)))
        self.assertEqual(actual['grades'][0]['status'],'conflict')
        self.assertIsNone(actual['grades'][0]['kg'])
        trace=screen_changes(self.yard,self.bed,rows,1,2)['changes'][0]
        self.assertEqual(trace['before']['kg'],10)
        self.assertEqual(trace['after']['status'],'conflict')

    def test_grade_revisions_record_distinct_calibrated_sources_only(self):
        first=self.rows[0]
        rows=[first,dict(first),{**first,'edition':2,'run':'r12'},{**first,'edition':3,'minute':25}]
        series=series_by_grade(self.yard,self.bed,rows,'fine')
        self.assertEqual([row['edition'] for row in series['revisions']],[1])
        self.assertEqual(len(series['revisions'][0]['proofs']),1)
        self.assertEqual({row['status'] for row in series['rejected']},{'wrong_run','outside_run'})
        self.assertEqual(source_timeline(self.yard,self.bed,rows)['editions'][0]['evidence_count'],1)

    def test_extreme_scale_and_empty_bins_are_handled_exactly(self):
        profile=screen(self.yard,self.bed,self.rows)
        res=precise_scale_contribution(profile,10**11+5)
        self.assertTrue(res['invariant'])
        self.assertEqual(res['scaled_total_kg'],100*(10**11+5))
        self.assertEqual(proportions({'fine':0}),{'fine':None,'mid':None,'coarse':None})
        self.assertIsNone(percentile_at({},'mid'))

    def test_translated_gross_and_tare_preserve_absolute_net_mass(self):
        shifted=[{**row,'gross_kg':row['gross_kg']+10**10,'tare_kg':row['tare_kg']+10**10} for row in self.rows]
        reference=screen(self.yard,self.bed,self.rows)
        translated=screen(self.yard,self.bed,shifted)
        self.assertEqual(histogram(reference),histogram(translated))
        self.assertNotEqual(reference['grades'][0]['evidence_digest'],translated['grades'][0]['evidence_digest'])
