import unittest
from grass_yard.counter.service import example
from grass_yard.yard.service import bay_assignments, compatible_scales, operating_windows, read, schedule, witnessed, work_of


class TestChecks(unittest.TestCase):
    def test_read_uses_canonical_label_order_and_work_scope(self):
        raw = example()
        parsed = read(raw)
        raw['beds'].reverse()
        raw['scales'].reverse()
        self.assertEqual(read(raw),parsed)
        self.assertEqual(parsed,read(parsed.export()))
        self.assertEqual(work_of(parsed,'court-east').mass,100)
        self.assertEqual(bay_assignments(parsed,'court-east'),[{'work':'court-east','kg':100,'fine_limit':20}])

    def test_recorded_run_and_calibration_use_half_open_boundaries(self):
        model = read(example())
        self.assertEqual(len(schedule(model,15)['beds']),2)
        self.assertEqual(schedule(model,25)['beds'],[])
        self.assertEqual(witnessed(model,'gate',10,'inbound'),'calibrated')
        self.assertEqual(witnessed(model,'gate',30,'inbound'),'outside_calibration')
        self.assertEqual(witnessed(model,'gate',15,'recovery'),'wrong_station')

    def test_partial_calibration_reports_precise_uncovered_intervals(self):
        raw = example()
        next(scale for scale in raw['scales'] if scale['scale']=='hopper')['calibrated'] = [16,24]
        next(scale for scale in raw['scales'] if scale['scale']=='collector')['calibrated'] = [20,35]
        yard = read(raw)
        status = operating_windows(yard,'S10')
        self.assertEqual(status['calibrated'],[16,24])
        self.assertEqual(status['unsupported'],[[15,16],[24,25]])
        self.assertEqual(compatible_scales(yard,'S12','recovery')['scales'],[{'scale':'collector','window':[20,25]}])

    def test_absent_overlap_preserves_full_span_as_unavailable(self):
        raw = example()
        next(scale for scale in raw['scales'] if scale['scale']=='hopper')['calibrated'] = [9,15]
        model = read(raw)
        self.assertEqual(operating_windows(model,'S12'),{'bed':'S12','screen_window':[15,25],'calibrated':None,
                                                         'unsupported':[[15,25]]})
        self.assertEqual(compatible_scales(model,'S12','screen')['scales'],[])

    def test_repeated_beds_and_shared_run_labels_are_rejected(self):
        base = example()
        base['beds'][1]['run'] = base['beds'][0]['run']
        with self.assertRaisesRegex(ValueError,'multiple beds'):
            read(base)
        base['beds'][1]['bed'] = base['beds'][0]['bed']
        with self.assertRaisesRegex(ValueError,'repeated'):
            read(base)

    def test_invalid_station_and_tranche_quantities_do_not_register(self):
        cases = [('beds','hopper_scale','collector'),('work_orders','fine_max_pct',101),
                 ('work_orders','extra_coarse_max_kg',110),('work_orders','kg',True),('scales','calibrated',[10,10])]
        for family,field,value in cases:
            wrong=example()
            wrong[family][0][field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):
                read(wrong)
