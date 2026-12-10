import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from grass_yard.counter.service import example,hoppers,weights
from grass_yard.yard_book.service import YardBook,delivery,delivery_compare,enroll,evidence_extent,ingest,manifests,records,station,verify_copy


class TestChecks(unittest.TestCase):
    def setUp(self):
        self.database=Path(self.enterContext(TemporaryDirectory()))/'yard.db'
        self.book=YardBook(self.database)
        with self.book.transaction(True) as db:
            enroll(db,example())

    def test_evidence_ingest_is_atomic_and_replays_exact_rows(self):
        with self.book.transaction(True) as db:
            model=station(db,'grass-yard')
            source={'delivery':'weights-one','rows':weights()}
            first=ingest(db,model,'weight',source)
            after=ingest(db,model,'weight',source)
            self.assertFalse(first['replay'])
            self.assertTrue(after['replay'])
            self.assertEqual(first['sha256'],after['sha256'])
        with YardBook(self.database).transaction(False) as db:
            self.assertEqual(records(db,'grass-yard','weight'),weights())
            self.assertEqual(len(manifests(db,'grass-yard')),1)

    def test_interrupted_write_does_not_leave_usable_evidence(self):
        with self.assertRaises(RuntimeError),self.book.transaction(True) as db:
            yard=station(db,'grass-yard')
            ingest(db,yard,'weight',{'delivery':'should-rollback','rows':weights()})
            ingest(db,yard,'screen',{'delivery':'also','rows':hoppers()})
            raise RuntimeError('aborted delivery')
        with self.book.transaction(False) as db:
            self.assertEqual(manifests(db,'grass-yard'),[])
            self.assertEqual(evidence_extent(db,'grass-yard'),[])

    def test_invalid_input_cannot_partially_admit_a_manifest(self):
        with self.book.transaction(True) as db:
            yard=station(db,'grass-yard')
            source=hoppers()
            strange={**source[0],'bed':'ghost'}
            with self.assertRaisesRegex(ValueError,'unknown sand bed'):
                ingest(db,yard,'screen',{'delivery':'strange','rows':[*source,strange]})
            self.assertEqual(records(db,'grass-yard','screen'),[])
            self.assertEqual(manifests(db,'grass-yard'),[])

    def test_copies_verify_complete_order_sensitive_source_without_recomputing_statistics(self):
        with self.book.transaction(True) as db:
            yard=station(db,'grass-yard')
            source=weights()
            saved=ingest(db,yard,'weight',{'delivery':'r1','rows':source})
            self.assertTrue(verify_copy(db,yard.name,'weight','r1',source)['matches'])
            self.assertFalse(verify_copy(db,yard.name,'weight','r1',list(reversed(source)))['matches'])
            as_sent=delivery(db,yard.name,'weight','r1')
            self.assertEqual(saved['sha256'],as_sent['sha256'])
            self.assertEqual(as_sent['rows'],source)

    def test_revisions_update_delivery_trace_and_preserve_other_beds(self):
        with self.book.transaction(True) as db:
            yard=station(db,'grass-yard')
            source=hoppers()
            later={**source[0],'edition':2,'gross_kg':30}
            ingest(db,yard,'screen',{'delivery':'first','rows':source})
            ingest(db,yard,'screen',{'delivery':'second','rows':[later]})
            changed=delivery_compare(db,yard.name,'screen','first','second')
            self.assertFalse(changed['same_content'])
            self.assertEqual(changed['added'],[later])
            self.assertEqual(len(changed['removed']),6)
            extent=evidence_extent(db,yard.name)
            self.assertEqual(extent[0]['deliveries']['screen'],['first','second'])
            self.assertEqual(extent[1]['deliveries']['screen'],['first'])

    def test_roster_and_manifest_identities_cannot_be_bound_to_other_content(self):
        with self.book.transaction(True) as db:
            self.assertFalse(enroll(db,example())['registered'])
            yard=station(db,'grass-yard')
            altered=example()
            altered['work_orders'][0]['kg']=120
            with self.assertRaisesRegex(ValueError,'another contract'):
                enroll(db,altered)
            ingest(db,yard,'screen',{'delivery':'P21','rows':hoppers()})
            with self.assertRaisesRegex(ValueError,'different readings'):
                ingest(db,yard,'screen',{'delivery':'P21','rows':hoppers()[:2]})
            self.assertEqual(manifests(db,yard.name)[0]['count'],6)
