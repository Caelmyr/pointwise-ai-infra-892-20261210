import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from grass_yard.counter.service import Desk, example, hoppers, weights


def fields(**terms):
    return {'yard': 'grass-yard', **terms}


class TestRecoveryDiversion(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / 'divert.db'
        self.desk = Desk(self.path)
        self.desk.operate('register', example())
        self.desk.operate('sample', fields(delivery='hoppers', rows=hoppers()))

    def settle(self, run='r12'):
        self.desk.operate('weigh', fields(delivery='tickets', rows=weights(run)))

    def test_raw_composition_keeps_recovered_fine_distinct_from_screen_fine(self):
        self.settle()
        raw = self.desk.operate('report', fields(bed='S12', raw=True))
        self.assertTrue(raw['fully_accounted'])
        self.assertEqual(raw['inbound_kg'], 120)
        # Real raw bed is 25% fine: 10kg screened + 20kg recovered, never merged silently.
        self.assertEqual(raw['grade_totals_kg'], {'fine': 30, 'mid': 30, 'coarse': 60})
        origins = {(c['grade'], c['origin']): c['kg'] for c in raw['components']}
        self.assertEqual(origins[('fine', 'screen')], 10)
        self.assertEqual(origins[('fine', 'recovery')], 20)

    def test_unvouched_gap_is_not_auto_booked_as_fine_and_blocks_sealing(self):
        self.settle('r10')  # same 20kg voucher but it belongs to the neighboring run
        settlement = self.desk.operate('report', fields(bed='S12', settlement=True))
        self.assertFalse(settlement['settled'])
        self.assertEqual(settlement['unexplained_kg'], 20)
        denied = self.desk.operate('seal', fields(bag='no-proof', bed='S12', work='court-east',
                                                  divert_recovery=True))
        self.assertEqual(denied['status'], 'bed_unavailable')
        self.assertEqual(denied['reason'], 'unsettled_recovery')
        self.assertEqual(self.desk.operate('ledger', fields())['bags'], [])

    def test_diversion_bags_screen_material_and_retains_vouched_fine_in_yard(self):
        self.settle()
        sealed = self.desk.operate('seal', fields(bag='east-divert', bed='S12', work='court-east',
                                                  divert_recovery=True))
        self.assertEqual(sealed['status'], 'sealed')
        self.assertEqual(sealed['total_kg'], 100)
        # Only the screened bins enter the bag: fine is now 10% (<= 20% limit).
        self.assertEqual([(c['grade'], c['kg'], c['origin']) for c in sealed['contents']],
                         [('fine', 10, 'screen'), ('mid', 30, 'screen'), ('coarse', 60, 'screen')])
        # The 20kg recovered fine stays in the yard, with its own recovery evidence.
        self.assertEqual(sealed['retained_in_yard'],
                         [{'grade': 'fine', 'kg': 20, 'origin': 'recovery',
                           'evidence': sealed['retained_in_yard'][0]['evidence']}])
        account = self.desk.operate('ledger', fields(bed='S12', stock=True))
        self.assertEqual(account['bagged_kg'], 100)
        self.assertEqual(account['retained_kg'], 20)
        self.assertEqual(account['accounted_kg'], 120)
        # A kilogram cannot be both dispatched and retained.
        dispatched = sum(c['kg'] for c in account['bagged'])
        kept = sum(c['kg'] for c in account['retained_in_yard'])
        self.assertEqual((dispatched, kept), (100, 20))
        self.assertTrue(all(c['origin'] == 'screen' for c in account['bagged']))
        self.assertTrue(all(c['origin'] == 'recovery' for c in account['retained_in_yard']))

    def test_plain_seal_still_refuses_the_unreconciled_bed(self):
        self.settle()
        self.assertEqual(self.desk.operate('seal', fields(bag='plain', bed='S12', work='court-east'))['status'],
                         'bed_unavailable')

    def test_diversion_request_terms_are_part_of_the_stable_seal(self):
        self.settle()
        request = fields(bag='terms', bed='S12', work='court-east', divert_recovery=True)
        first = self.desk.operate('seal', request)
        # Idempotent replay after reopening the database returns the identical seal.
        self.assertEqual(Desk(self.path).operate('seal', request), first)
        changed = {**request, 'divert_recovery': False}
        with self.assertRaisesRegex(ValueError, 'other packing terms'):
            self.desk.operate('seal', changed)

    def test_diverted_bag_receives_once_with_exact_terms(self):
        self.settle()
        sealed = self.desk.operate('seal', fields(bag='east-d', bed='S12', work='court-east',
                                                  divert_recovery=True))
        receipt = fields(receipt='crew-east', bag='east-d', seal=sealed['seal'],
                         work='court-east', site='court-east')
        accepted = self.desk.operate('receive', receipt)
        self.assertEqual(accepted['status'], 'received')
        self.assertEqual(accepted['kg'], 100)
        # Replay is idempotent; a second receipt label cannot claim the same bag.
        self.assertEqual(self.desk.operate('receive', receipt), accepted)
        self.assertEqual(self.desk.operate('receive', {**receipt, 'receipt': 'crew-other'})['status'],
                         'already_received')


if __name__ == '__main__':
    unittest.main()
