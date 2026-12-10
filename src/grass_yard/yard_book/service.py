import json

from ..screens.contracts import Sample
from ..weigh.contracts import Ticket, compact, fingerprint
from ..yard.contracts import label
from ..yard.service import bed_of, read
from .storage import YardBook


READERS = {'weight':Ticket,'screen':Sample}


def enroll(db, raw):
    yard = read(raw)
    snapshot = compact(yard.export())
    current = db.execute('SELECT configuration FROM yards WHERE name=?',(yard.name,)).fetchone()
    if current and current['configuration'] != snapshot:
        raise ValueError('yard already registered under another contract')
    if current is None:
        db.execute('INSERT INTO yards VALUES (?,?)',(yard.name,snapshot))
    return {'yard':yard.name,'registered':current is None,'beds':len(yard.beds)}


def station(db, name):
    result = db.execute('SELECT configuration FROM yards WHERE name=?',(name,)).fetchone()
    if not result:
        raise ValueError('yard is not registered')
    return read(json.loads(result['configuration']))


def ingest(db, yard, kind, raw):
    delivery = label(raw['delivery'])
    supplied = raw['rows']
    if type(supplied) is not list or not 1 <= len(supplied) <= 3000:
        raise ValueError('expected a bounded evidence delivery')
    entries = [READERS[kind].read(item).export() for item in supplied]
    for entry in entries:
        if 'bed' in entry:
            bed_of(yard,entry['bed'])
    value = compact(entries)
    existing = db.execute('SELECT record FROM documents WHERE yard=? AND kind=? AND delivery=?',
                          (yard.name,kind,delivery)).fetchone()
    if existing and existing['record'] != value:
        raise ValueError('delivery identifier used with different readings')
    if not existing:
        db.execute('INSERT INTO documents VALUES(?,?,?,?)',(yard.name,kind,delivery,value))
    return {'delivery':delivery,'kind':kind,'replay':existing is not None,'count':len(entries),'sha256':fingerprint(entries)}


def records(db, yard, kind):
    rows = db.execute('SELECT record FROM documents WHERE yard=? AND kind=? ORDER BY delivery',(yard,kind))
    return [document for row in rows for document in json.loads(row['record'])]


def manifests(db, yard):
    docs = db.execute('SELECT kind,delivery,record FROM documents WHERE yard=? ORDER BY kind,delivery',(yard,))
    results = []
    for row in docs:
        data = json.loads(row['record'])
        results.append({'kind':row['kind'],'delivery':row['delivery'],'count':len(data),
                        'beds':sorted({entry['bed'] for entry in data if 'bed' in entry}),'sha256':fingerprint(data)})
    return results


def delivery(db, yard, kind, name):
    row = db.execute('SELECT record FROM documents WHERE yard=? AND kind=? AND delivery=?',(yard,kind,name)).fetchone()
    if not row:
        raise ValueError('unknown evidence delivery')
    content = json.loads(row['record'])
    return {'kind':kind,'delivery':name,'rows':content,'sha256':fingerprint(content)}


def delivery_compare(db, yard, kind, original, later):
    first=delivery(db,yard,kind,original)
    second=delivery(db,yard,kind,later)
    left={compact(row):row for row in first['rows']}
    right={compact(row):row for row in second['rows']}
    return {'first':original,'second':later,'same_content':first['sha256']==second['sha256'],
            'removed':[left[key] for key in sorted(left.keys()-right.keys())],
            'added':[right[key] for key in sorted(right.keys()-left.keys())]}


def evidence_extent(db, yard):
    documents=manifests(db,yard)
    state={}
    for doc in documents:
        for bed in doc['beds']:
            kinds=state.setdefault(bed,{'screen':[],'weight':[]})
            kinds[doc['kind']].append(doc['delivery'])
    return [{'bed':bed,'deliveries':value} for bed,value in sorted(state.items())]


def verify_copy(db, yard, kind, name, rows):
    held=delivery(db,yard,kind,name)
    if type(rows) is not list:
        raise ValueError('copy must be the delivered array')
    normalized=[READERS[kind].read(item).export() for item in rows]
    return {'delivery':name,'matches':fingerprint(normalized)==held['sha256'],'sha256':held['sha256']}
