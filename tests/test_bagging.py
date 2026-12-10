import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from grass_yard.counter.service import Desk,example,hoppers,weights


def fields(**terms):
    return {'yard':'grass-yard',**terms}


def accept(bag, token='arrived', site='court-east'):
    return fields(receipt=token,bag=bag['request']['bag'],seal=bag['seal'],work='court-east',site=site)


class TestChecks(unittest.TestCase):
    def setUp(self):
        self.path=Path(self.enterContext(TemporaryDirectory()))/'bags.db'
        self.desk=Desk(self.path)
        self.desk.operate('register',example())
        self.desk.operate('sample',fields(delivery='parts',rows=hoppers()))
        self.desk.operate('weigh',fields(delivery='weights',rows=weights()))
        self.request=fields(bed='S10',work='court-east',bag='t1')

    def test_normal_stock_seals_by_exact_work_amount_and_provenance(self):
        before=self.desk.operate('ledger',fields(bed='S10'))
        self.assertEqual(before['free_kg'],100)
        sealed=self.desk.operate('seal',self.request)
        self.assertEqual(sealed['total_kg'],100)
        self.assertEqual(sealed['contents'],before['stock'])
        self.assertEqual(sealed['status'],'sealed')
        reopened=Desk(self.path)
        self.assertEqual(reopened.operate('seal',self.request),sealed)
        self.assertEqual(reopened.operate('ledger',fields(bed='S10'))['free_kg'],0)

    def test_a_bag_is_independent_of_hopper_revision_after_commit(self):
        bundle=self.desk.operate('seal',self.request)
        first=hoppers()[0]
        correction={**first,'edition':2,'gross_kg':19}
        self.desk.operate('sample',fields(delivery='changed',rows=[correction]))
        report=self.desk.operate('report',fields(bed='S10'))
        self.assertEqual(report['discrepancy_kg'],-4)
        self.assertEqual(Desk(self.path).operate('seal',self.request),bundle)
        arrived=self.desk.operate('receive',accept(bundle))
        self.assertEqual(arrived['contents'],bundle['contents'])
        self.assertEqual(arrived['evidence'],bundle['evidence'])

    def test_correct_receipt_checks_scope_and_cannot_double_deliver(self):
        sealed=self.desk.operate('seal',self.request)
        wrong=accept(sealed,site='court-west')
        self.assertFalse(self.desk.operate('ledger',fields(check=wrong))['accepted'])
        self.assertEqual(self.desk.operate('receive',wrong)['status'],'outside_delivery')
        original=self.desk.operate('receive',accept(sealed))
        self.assertEqual(original['status'],'received')
        self.assertEqual(Desk(self.path).operate('receive',accept(sealed)),original)
        self.assertEqual(self.desk.operate('receive',accept(sealed,'second')),{'status':'already_received','receipt':'arrived'})
        self.assertTrue(self.desk.operate('ledger',fields(receipt='arrived',verify=True))['verified'])

    def test_exact_recipe_limit_checks_fine_mass_against_work_total(self):
        edited=example()
        edited['yard']='second-yard'
        edited['work_orders'][0]['fine_max_pct']=9
        self.desk.operate('register',edited)
        where={'yard':'second-yard'}
        self.desk.operate('sample',{**where,'delivery':'screen','rows':hoppers()})
        self.desk.operate('weigh',{**where,'delivery':'weight','rows':weights()})
        choice=self.desk.operate('recipe',{**where,'bed':'S10','work':'court-east'})
        self.assertEqual(choice['status'],'outside_recipe')
        self.assertEqual(choice['fine_kg'],10)
        self.assertEqual(self.desk.operate('ledger',where)['bags'],[])

    def test_concurrent_pack_requests_commit_bed_stock_only_once(self):
        requests=[self.request,{**self.request,'bag':'t2'}]
        with ThreadPoolExecutor(max_workers=2) as pool:
            answers=list(pool.map(lambda body:self.desk.operate('seal',body),requests))
        self.assertEqual({row['status'] for row in answers},{'sealed','packing_committed'})
        self.assertEqual(len(self.desk.operate('ledger',fields())['bags']),1)
        status=self.desk.operate('ledger',fields(site='court-east'))
        self.assertEqual(len(status['awaiting']),1)
        self.assertEqual(status['received_kg'],0)

    def test_accepted_mass_groups_return_signed_components_not_new_evidence(self):
        sealed=self.desk.operate('seal',self.request)
        self.desk.operate('receive',accept(sealed))
        stock=self.desk.operate('ledger',fields(receipt='arrived',mass=True))
        self.assertEqual({grade:part['total_kg'] for grade,part in stock['mass_by_grade'].items()},
                         {'fine':10,'mid':30,'coarse':60})
        self.assertTrue(stock['matches_manifest'])
        self.assertEqual(stock['total_kg'],100)
        self.assertEqual(self.desk.operate('ledger',fields(site='court-east'))['received_kg'],100)
