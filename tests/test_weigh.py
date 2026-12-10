import unittest
from grass_yard.counter.service import example,weights
from grass_yard.weigh.contracts import Ticket,fingerprint
from grass_yard.weigh.service import conflicting_editions, inbound, load_cycles, reserve_book, ticket_history, ticket_rows, weigh_window
from grass_yard.yard.service import read


class TestChecks(unittest.TestCase):
    def setUp(self):
        self.yard=read(example())
        self.bed=self.yard.beds['S12']
        self.rows=weights()

    def test_gross_and_tare_yield_exact_net_and_zero_is_known(self):
        received=inbound(self.yard,self.bed,self.rows)
        self.assertEqual((received['status'],received['kg']),('weighed',120))
        self.assertEqual(received['weight_digest'],fingerprint(self.rows[1]))
        zero=Ticket.read({**self.rows[1],'gross_kg':13})
        self.assertEqual(zero.kg,0)
        with self.assertRaises(ValueError):
            Ticket.read({**self.rows[1],'tare_kg':134})

    def test_same_mass_wrong_run_does_not_count_as_recovered(self):
        one=ticket_rows(self.yard,self.rows,'recovery',self.bed)[0]
        two=ticket_rows(self.yard,weights('r10'),'recovery',self.bed)[0]
        self.assertEqual(one['kg'],two['kg'])
        self.assertEqual((one['status'],two['status']),('eligible','different_run'))
        report=weigh_window(self.yard,weights('r10'),'recovery',self.bed,21,23)
        self.assertEqual(report['kg'],0)
        self.assertEqual(report['discarded'],[{'ticket':'recover-12','kg':20,'status':'different_run'}])

    def test_repeated_exact_ticket_counts_once_across_deliveries(self):
        extra=self.rows + [self.rows[1],self.rows[2],self.rows[2],self.rows[3]]
        self.assertEqual(inbound(self.yard,self.bed,extra)['kg'],120)
        self.assertEqual(ticket_rows(self.yard,extra,'recovery',self.bed),ticket_rows(self.yard,self.rows,'recovery',self.bed))
        self.assertEqual(reserve_book(self.yard,extra)['eligible_kg'],20)
        self.assertEqual(load_cycles(self.yard,extra,self.bed),[
            {'minute':16,'inbound_kg':120,'recovery_kg':0,'proofs':['g12']},
            {'minute':22,'inbound_kg':0,'recovery_kg':20,'proofs':['recover-12']},
        ])

    def test_corrupted_active_edition_retains_conflict_and_can_be_superseded(self):
        wrong={**self.rows[1],'gross_kg':140}
        conflict=[*self.rows,wrong]
        self.assertEqual(inbound(self.yard,self.bed,conflict)['status'],'conflict')
        self.assertEqual(conflicting_editions(conflict),[{'ticket':'g12','edition':1,'effective':True,'unique':2}])
        fixed=[{**self.rows[1],'edition':2},*conflict]
        self.assertEqual(inbound(self.yard,self.bed,fixed)['kg'],120)
        self.assertEqual(conflicting_editions(fixed)[0]['effective'],False)
        self.assertEqual([row['variants'] for row in ticket_history(fixed,'g12')],[2,1])

    def test_single_ticket_cannot_be_eligible_in_two_beds_at_one_edition(self):
        bad={**self.rows[2],'bed':'S10','run':'r10'}
        rows=[*self.rows,bad]
        for bed in self.yard.beds.values():
            found=ticket_rows(self.yard,rows,'recovery',bed)
            self.assertEqual(found[0]['status'],'conflict')
            self.assertEqual(len(found[0]['choices']),2)

    def test_timestamp_and_instrument_are_independent_eligibility_constraints(self):
        for body, reason in [({'minute':25},'outside_run'),({'minute':30},'outside_calibration'),
                             ({'scale':'hopper'},'wrong_station'),({'scale':'hidden'},'unknown_scale')]:
            with self.subTest(body=body):
                row={**self.rows[2],**body}
                self.assertEqual(ticket_rows(self.yard,[row],'recovery',self.bed)[0]['status'],reason)
        with self.assertRaisesRegex(ValueError,'only approved coarse'):
            Ticket.read({**self.rows[3],'grade':'fine'})
