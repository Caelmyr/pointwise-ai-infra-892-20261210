import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from grass_yard.counter.service import Desk,demo,example,hoppers,weights
from grass_yard.diagnostics import replay


def fields(**terms):
    return {'yard':'grass-yard',**terms}


class TestChecks(unittest.TestCase):
    def setUp(self):
        self.path=Path(self.enterContext(TemporaryDirectory()))/'counter.db'
        self.service=Desk(self.path)

    def test_normal_demo_gives_receipt_and_separate_incident_report(self):
        observed=demo(self.service)
        self.assertEqual(observed['received']['kg'],100)
        self.assertEqual(observed['received']['status'],'received')
        self.assertTrue(observed['comparison']['same_screen_shares'])
        self.assertEqual(observed['fault']['discrepancy_kg'],20)
        self.assertEqual(observed['fault']['weigh_return_summary']['eligible_total_kg'],20)
        self.assertEqual(Desk(self.path).operate('ledger',fields(receipt='crew-east'))['receipt'],observed['received'])

    def test_source_comparison_reads_raw_and_selected_grades_independently(self):
        demo(self.service)
        returns=self.service.operate('evidence',fields(bed='S12',kind='recovery',window=[21,23]))
        self.assertEqual(returns['kg'],20)
        screens=self.service.operate('samples',fields(bed='S12',through='mid'))
        self.assertEqual(screens['fraction'],'2/5')
        manifest=self.service.operate('evidence',fields(delivery='tickets',kind='weight'))
        self.assertTrue(self.service.operate('evidence',fields(delivery='tickets',kind='weight',copy=manifest['rows']))['matches'])
        self.assertEqual(self.service.operate('evidence',fields(ticket='g12'))['history'][0]['variants'],1)

    def test_weighted_limit_evidence_is_visible_through_public_diagnostics(self):
        demo(self.service)
        actual=self.service.operate('report',fields(bed='S12',coverage=True))
        self.assertEqual(actual['headroom_kg'],20)
        self.assertFalse(actual['screen_only_closes'])
        self.assertEqual(actual['known_grades'],{'fine':10,'mid':30,'coarse':60})
        ratio=self.service.operate('samples',fields(bed='S12',ratio=['fine','coarse']))
        self.assertEqual(ratio['ratio'],'1/6')
        self.assertEqual(self.service.operate('evidence',fields(reserve=True))['eligible_kg'],20)

    def test_roster_separates_site_validation_from_scale_exposure(self):
        demo(self.service)
        scale=self.service.operate('roster',fields(bed='S12',kind='recovery'))
        self.assertEqual(scale['scales'],[{'scale':'collector','window':[15,25]}])
        work=self.service.operate('roster',fields(site='court-east'))
        self.assertEqual(work['work_orders'][0]['kg'],100)
        self.assertEqual(self.service.operate('roster',fields(site='unknown'))['work_orders'],[])

    def test_active_digest_is_unchanged_by_evidence_reordering(self):
        result=replay(11,15)
        self.assertEqual(result['checks'],15)
        self.assertEqual(result['observations']['discrepancies_kg'],[0,20])

    def test_empty_or_invalid_payload_does_not_open_untyped_routes(self):
        with self.assertRaisesRegex(ValueError,'unknown yard action'):
            self.service.operate('not-valid',{})
        with self.assertRaisesRegex(ValueError,'needs an object'):
            self.service.operate('register',[])
        with self.assertRaisesRegex(ValueError,'not registered'):
            self.service.operate('evidence',fields())
