import unittest
from contextlib import redirect_stderr,redirect_stdout
from io import StringIO
import json
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request,urlopen
from grass_yard.__main__ import main
from grass_yard.counter.service import Desk,example,hoppers,weights
from grass_yard.transport import make_server


def form(**items):
    return {'yard':'grass-yard',**items}


def cli(database,verb,values):
    output,errors=StringIO(),StringIO()
    with patch('sys.stdin',StringIO(json.dumps(values))),redirect_stdout(output),redirect_stderr(errors):
        status=main(['--db',str(database),'run',verb,'-'])
    return status,json.loads(output.getvalue() or errors.getvalue())


def post(address,route,body=None):
    data=json.dumps(body).encode() if body is not None else None
    with urlopen(Request(f'{address}/{route}',data,{'Content-Type':'application/json'}),timeout=2) as response:
        return json.load(response)


class TestChecks(unittest.TestCase):
    def setUp(self):
        self.database=Path(self.enterContext(TemporaryDirectory()))/'journey.db'
        self.desk=Desk(self.database)

    def test_site_uses_http_bag_with_same_provenance_in_new_cli_request(self):
        server=make_server('127.0.0.1',0,self.desk)
        thread=Thread(target=server.serve_forever,kwargs={'poll_interval':0.01},daemon=True)
        thread.start()
        address=f'http://127.0.0.1:{server.server_port}'
        try:
            self.assertEqual(post(address,'healthz'),{'status':'ok'})
            self.assertIn('/api/receive',post(address,'routes')['post'])
            self.assertTrue(post(address,'api/register',example())['registered'])
            post(address,'api/weigh',form(delivery='gate-sheets',rows=weights()))
            invalid={**hoppers()[0],'gross_kg':2}
            with self.assertRaises(HTTPError) as error:
                post(address,'api/sample',form(delivery='invalid',rows=[invalid,*hoppers()]))
            self.assertEqual(error.exception.code,400)
            error.exception.close()
            self.assertEqual(len(post(address,'api/evidence',form())['deliveries']),1)
            post(address,'api/sample',form(delivery='screens',rows=hoppers()))
            seed=form(bag='field-t1',bed='S10',work='court-east')
            fixed=post(address,'api/seal',seed)
            request=form(bag='field-t1',work='court-east',site='court-east',seal=fixed['seal'],receipt='new-home')
            accepted=post(address,'api/receive',request)
        finally:
            server.shutdown()
            thread.join(2)
            server.server_close()
        self.assertEqual(accepted['kg'],100)
        self.assertEqual(cli(self.database,'receive',request),(0,accepted))
        self.assertEqual(cli(self.database,'seal',seed),(0,fixed))
        self.assertEqual(cli(self.database,'ledger',form(site='court-east'))[1]['received_kg'],100)

    def test_same_logged_quantities_differ_by_recovery_source_in_ordinary_operations(self):
        for run, status in [('r12','eligible'),('r10','different_run')]:
            desk=Desk(self.database.with_name(run+'.db'))
            desk.operate('register',example())
            desk.operate('weigh',form(delivery='tickets',rows=weights(run)))
            desk.operate('sample',form(delivery='hoppers',rows=hoppers()))
            spot=desk.operate('report',form(bed='S12'))
            self.assertEqual(spot['inbound']['kg'],120)
            self.assertEqual(spot['screen']['total_kg'],100)
            self.assertEqual(spot['screen_share'],{'fine':'1/10','mid':'3/10','coarse':'3/5'})
            self.assertEqual(spot['returns'][0]['kg'],20)
            self.assertEqual(spot['returns'][0]['status'],status)
            different=desk.operate('report',form(bed='S10',against='S12',detail=True))
            self.assertTrue(different['only_normalized_equal'])
            if run=='r10':
                denied=desk.operate('seal',form(bag='unsupported',bed='S12',work='court-east'))
                self.assertEqual(denied['status'],'bed_unavailable')
                self.assertEqual(desk.operate('ledger',form())['bags'],[])

    def test_inconsistent_inbound_totals_never_become_automatic_fine_mass(self):
        self.desk.operate('register',example())
        rows=weights()
        wrong={**rows[1],'gross_kg':999}
        self.desk.operate('weigh',form(delivery='changed-inbound',rows=[*rows,wrong]))
        self.desk.operate('sample',form(delivery='captured',rows=hoppers()))
        report=self.desk.operate('report',form(bed='S12'))
        self.assertEqual(report['state'],'needs_inbound')
        self.assertIsNone(report['discrepancy_kg'])
        self.assertEqual(report['inbound']['tickets'][0]['status'],'conflict')
        self.assertEqual(self.desk.operate('evidence',form(scales=['gate']))['scales'][0]['conflicting_tickets'],['g12'])
        result=self.desk.operate('report',form(bed='S10',against='S12',detail=True))
        self.assertEqual(result['status'],'not_comparable')
        self.assertEqual(self.desk.operate('ledger',form(bed='S12'))['free_kg'],0)
        fixed={**rows[1],'edition':2}
        self.desk.operate('weigh',form(delivery='new-edition',rows=[fixed]))
        reopened=Desk(self.database)
        latest=reopened.operate('report',form(bed='S12'))
        self.assertEqual(latest['discrepancy_kg'],20)
        self.assertEqual(latest['inbound']['kg'],120)

    def test_stable_closed_evidence_and_bag_token_are_invariant_under_sharding(self):
        second=Desk(self.database.with_name('separate.db'))
        for service in [self.desk,second]:
            service.operate('register',example())
        self.desk.operate('weigh',form(delivery='weight',rows=weights()))
        self.desk.operate('sample',form(delivery='screen',rows=hoppers()))
        for kind, documents in [('weigh',weights()),('sample',hoppers())]:
            ranked=list(enumerate(documents))
            Random(1311).shuffle(ranked)
            for num,row in ranked:
                second.operate(kind,form(delivery=f'packet-{num}',rows=[row,row]))
        for subject in ['S10','S12']:
            requested=form(bed=subject,fingerprints=True)
            self.assertEqual(self.desk.operate('report',requested),second.operate('report',requested))
        request=form(bed='S10',work='court-east',bag='stable')
        seal=self.desk.operate('seal',request)
        self.assertEqual(seal,second.operate('seal',request))

    def test_wrong_contract_bag_seal_and_crew_leave_work_available_for_receipt(self):
        self.desk.operate('register',example())
        self.desk.operate('weigh',form(delivery='weights',rows=weights()))
        self.desk.operate('sample',form(delivery='screens',rows=hoppers()))
        bag=self.desk.operate('seal',form(bed='S10',work='court-east',bag='east'))
        original=form(bag='east',seal=bag['seal'],work='court-east',site='court-east',receipt='collected')
        for errors in [{'seal':'012345'},{'work':'court-west'},{'site':'court-west'}]:
            rejected=cli(self.database,'receive',{**original,**errors})[1]
            trial=self.desk.operate('ledger',form(check={**original,**errors}))
            self.assertEqual(rejected['status'],'outside_delivery')
            self.assertFalse(trial['accepted'])
            self.assertEqual(trial['mismatches'],list(errors))
        self.assertEqual(self.desk.operate('ledger',form(site='court-east'))['received_kg'],0)
        accepted=cli(self.database,'receive',original)[1]
        self.assertEqual(accepted['kg'],100)
        self.assertEqual(self.desk.operate('ledger',form(site='court-east'))['received_kg'],100)

    def test_recovery_added_to_a_closed_bed_is_extra_mass_requiring_review(self):
        self.desk.operate('register',example())
        self.desk.operate('sample',form(delivery='screened',rows=hoppers()))
        items=weights()
        extra={**items[2],'ticket':'other','bed':'S10','run':'r10'}
        self.desk.operate('weigh',form(delivery='tickets',rows=[*items,extra]))
        report=self.desk.operate('report',form(bed='S10'))
        self.assertEqual(report['discrepancy_kg'],0)
        self.assertEqual(report['state'],'extra_recovery')
        checks=self.desk.operate('report',form(bed='S10',checks=True))
        self.assertEqual(checks['skew']['unexplained_kg'],-20)
        self.assertEqual(self.desk.operate('recipe',form(bed='S10',work='court-east'))['status'],'bed_unavailable')

    def test_a_mixed_calibration_file_preserves_raw_data_without_claiming_recovery(self):
        raw=example()
        next(scale for scale in raw['scales'] if scale['scale']=='collector')['calibrated']=[15,22]
        self.desk.operate('register',raw)
        measured=weights()
        self.desk.operate('weigh',form(delivery='amended-instruments',rows=measured))
        self.desk.operate('sample',form(delivery='screen',rows=hoppers()))
        before=self.desk.operate('report',form(bed='S12'))
        self.assertEqual(before['returns'][0]['status'],'outside_calibration')
        self.assertEqual(before['weigh_return_summary']['eligible_total_kg'],0)
        corrected={**measured[2],'edition':2,'minute':21}
        self.desk.operate('weigh',form(delivery='clock-correction',rows=[corrected]))
        latest=self.desk.operate('report',form(bed='S12'))
        self.assertEqual(latest['returns'][0]['status'],'eligible')
        self.assertEqual(latest['weigh_return_summary']['eligible_total_kg'],20)
        earlier=self.desk.operate('evidence',form(delivery='amended-instruments',kind='weight'))
        self.assertEqual(earlier['rows'][2]['minute'],22)

    def test_site_delivery_totals_report_only_bags_physically_received_in_that_site(self):
        raw=example()
        raw['work_orders'].append({'work':'court-west','site':'court-west','kg':100,'fine_max_pct':20})
        self.desk.operate('register',raw)
        updated=weights()
        updated[1]={**updated[1],'gross_kg':113}
        self.desk.operate('weigh',form(delivery='all',rows=[updated[0],updated[1],updated[3]]))
        self.desk.operate('sample',form(delivery='all',rows=hoppers()))
        west=self.desk.operate('seal',form(bed='S10',work='court-west',bag='west'))
        east=self.desk.operate('seal',form(bed='S12',work='court-east',bag='east'))
        self.desk.operate('receive',form(bag='west',work='court-west',site='court-west',seal=west['seal'],receipt='west-done'))
        self.assertEqual(self.desk.operate('ledger',form(site='court-west'))['received_kg'],100)
        waiting=self.desk.operate('ledger',form(site='court-east'))
        self.assertEqual(waiting['received_kg'],0)
        self.assertEqual(waiting['awaiting'],[{'bag':'east','work':'court-east','kg':east['total_kg']}])
