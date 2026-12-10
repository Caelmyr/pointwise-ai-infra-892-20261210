import json

from ..reconciliation.service import closed_profile, inspect
from ..weigh.contracts import compact, fingerprint
from ..yard.service import bed_of, work_of
from ..yard_book.service import records
from .contracts import Bag, Receipt


def lookup(db, yard, name):
    item = db.execute('SELECT record FROM bags WHERE yard=? AND bag=?',(yard,name)).fetchone()
    return json.loads(item['record']) if item else None


def check(db, yard, bed_id, work_id):
    bed = bed_of(yard,bed_id)
    work = work_of(yard,work_id)
    balance = inspect(yard,bed,records(db,yard.name,'weight'),records(db,yard.name,'screen'))
    stock = closed_profile(balance)
    if stock['state'] != 'closed':
        return {'status':'bed_unavailable','reason':stock['state'],'bed':bed.name,'work':work.name}
    fine = next(item['kg'] for item in stock['components'] if item['grade']=='fine')
    if stock['total_kg'] != work.mass or 100*fine > work.fine_pct*work.mass:
        return {'status':'outside_recipe','bed':bed.name,'work':work.name,'available_kg':stock['total_kg'],
                'requested_kg':work.mass,'fine_kg':fine,'fine_limit_pct':work.fine_pct}
    return {'status':'ready','stock':stock,'bed':bed.name,'work':work.export()}


def seal(db, yard, raw):
    request = Bag.read(raw)
    saved = lookup(db,yard.name,request.name)
    if saved:
        if saved['request'] != request.export():
            raise ValueError('bag already tied to other packing terms')
        return saved
    locked = db.execute('SELECT bag FROM bags WHERE yard=? AND (bed=? OR work=?) ORDER BY bag',
                        (yard.name,request.bed,request.work)).fetchone()
    if locked:
        return {'status':'packing_committed','bag':locked['bag']}
    draft = check(db,yard,request.bed,request.work)
    if draft['status']!='ready':
        return draft
    content = {'yard':yard.name,'request':request.export(),'site':draft['work']['site'],
               'contents':draft['stock']['components'],'total_kg':draft['stock']['total_kg'],
               'evidence':draft['stock']['evidence']}
    result = {'status':'sealed','seal':fingerprint(content)[:32],**content}
    db.execute('INSERT INTO bags VALUES(?,?,?,?,?,?)',
               (yard.name,request.name,request.bed,request.work,result['seal'],compact(result)))
    return result


def deliver(db, yard, raw):
    request = Receipt.read(raw)
    bag = lookup(db,yard,request.bag)
    if bag is None:
        raise ValueError('unknown sealed bag')
    if (request.seal,request.work,request.site)!=(bag['seal'],bag['request']['work'],bag['site']):
        return {'status':'outside_delivery','bag':request.bag}
    exists = db.execute('SELECT record FROM sites WHERE yard=? AND bag=?',(yard,request.bag)).fetchone()
    if exists:
        old = json.loads(exists['record'])
        if old['request'] == request.export():
            return old
        return {'status':'already_received','receipt':old['request']['receipt']}
    used = db.execute('SELECT 1 FROM sites WHERE yard=? AND receipt=?',(yard,request.receipt)).fetchone()
    if used:
        raise ValueError('site receipt already assigned')
    output = {'status':'received','request':request.export(),'kg':bag['total_kg'],
              'contents':bag['contents'],'evidence':bag['evidence']}
    db.execute('INSERT INTO sites VALUES(?,?,?,?)',(yard,request.bag,request.receipt,compact(output)))
    return output


def bags(db, yard):
    rows = db.execute('''SELECT b.bag,b.bed,b.work,b.seal,s.receipt FROM bags b LEFT JOIN sites s
                         ON b.yard=s.yard AND b.bag=s.bag WHERE b.yard=? ORDER BY b.bag''',(yard,))
    return [dict(row) for row in rows]


def receipt(db, yard, tag):
    row = db.execute('SELECT record FROM sites WHERE yard=? AND receipt=?',(yard,tag)).fetchone()
    return json.loads(row['record']) if row else None


def inventory(db, yard, bed_id):
    bed = bed_of(yard,bed_id)
    row = db.execute('SELECT record FROM bags WHERE yard=? AND bed=?',(yard.name,bed_id)).fetchone()
    if row:
        commitment = json.loads(row['record'])
        return {'state':'committed','bed':bed_id,'bag':commitment['request']['bag'],'free_kg':0,
                'sealed_kg':commitment['total_kg']}
    stock = closed_profile(inspect(yard,bed,records(db,yard.name,'weight'),records(db,yard.name,'screen')))
    return {'state':stock['state'],'bed':bed_id,'free_kg':stock['total_kg'],'stock':stock['components']}


def verify_receipt(db, yard, reference):
    proof = receipt(db,yard,reference)
    if proof is None:
        return {'verified':False,'status':'missing_receipt'}
    saved = lookup(db,yard,proof['request']['bag'])
    verified = (proof['request']['seal']==saved['seal'] and proof['contents']==saved['contents']
                and proof['evidence']==saved['evidence'] and proof['kg']==saved['total_kg'])
    return {'verified':verified,'bag':saved['request']['bag'],'receipt':reference,'kg':proof['kg']}


def dispatch_summary(db, yard, site):
    received=[]
    waiting=[]
    for row in bags(db,yard):
        bag=lookup(db,yard,row['bag'])
        if bag['site']!=site:
            continue
        parcel={'bag':row['bag'],'work':row['work'],'kg':bag['total_kg']}
        if row['receipt']:
            received.append({**parcel,'receipt':row['receipt']})
        else:
            waiting.append(parcel)
    return {'site':site,'awaiting':waiting,'received':received,'received_kg':sum(row['kg'] for row in received)}


def delivery_terms(db, yard, raw):
    requested=Receipt.read(raw)
    bag=lookup(db,yard,requested.bag)
    if bag is None:
        return {'status':'missing_bag','accepted':False}
    mismatches=[]
    candidates={'seal':bag['seal'],'work':bag['request']['work'],'site':bag['site']}
    for key,value in candidates.items():
        if getattr(requested,key)!=value:
            mismatches.append(key)
    already=db.execute('SELECT receipt FROM sites WHERE yard=? AND bag=?',(yard,requested.bag)).fetchone()
    status='different_terms' if mismatches else 'received' if already else 'eligible'
    return {'status':status,'accepted':status=='eligible','mismatches':mismatches,
            'existing_receipt':already['receipt'] if already else None}


def receipted_mass(db, yard, reference):
    document=receipt(db,yard,reference)
    if document is None:
        return {'receipt':reference,'status':'missing','mass_by_grade':{}}
    details={}
    for row in document['contents']:
        entry=details.setdefault(row['grade'],{'total_kg':0,'evidence':[]})
        entry['total_kg']+=row['kg']
        entry['evidence'].append(row['evidence'])
    amount=sum(entry['total_kg'] for entry in details.values())
    return {'receipt':reference,'status':'received','mass_by_grade':details,'total_kg':amount,
            'matches_manifest':amount==document['kg']}
