from collections import defaultdict

from ..yard.service import witnessed
from .contracts import Ticket, compact, fingerprint


def best(documents):
    grouped = defaultdict(lambda:defaultdict(dict))
    for raw in documents:
        row = Ticket.read(raw)
        grouped[row.identity][row.edition][compact(row.export())] = row
    for identity, editions in sorted(grouped.items()):
        edition = max(editions)
        variants = sorted(editions[edition].items())
        yield identity, edition, [record for _,record in variants]


def qualify(yard, ticket, bed=None):
    status = witnessed(yard,ticket.scale,ticket.minute,ticket.kind)
    if status != 'calibrated':
        return status
    if ticket.kind == 'reserve':
        return 'eligible' if ticket.kg else 'empty_reserve'
    if bed is None or ticket.bed != bed.name or ticket.run != bed.run:
        return 'different_run'
    if not bed.covers(ticket.minute):
        return 'outside_run'
    if ticket.scale == bed.hopper_scale:
        return 'screen_scale'
    return 'eligible'


def ticket_rows(yard, documents, kind, bed=None):
    output = []
    for identity, edition, choices in best(documents):
        if not any(item.kind==kind and (kind=='reserve' or item.bed==bed.name) for item in choices):
            continue
        if len(choices) != 1:
            output.append({'ticket':identity,'edition':edition,'status':'conflict','choices':[row.export() for row in choices]})
            continue
        item = choices[0]
        valid = qualify(yard,item,bed)
        output.append({**item.export(),'kg':item.kg,'status':valid,'digest':fingerprint(item.export())})
    return output


def inbound(yard, bed, documents):
    seen = ticket_rows(yard,documents,'inbound',bed)
    ready = [row for row in seen if row['status']=='eligible']
    if any(row['status']=='conflict' for row in seen):
        return {'status':'conflict','tickets':seen,'kg':None}
    if len(ready) != 1:
        return {'status':'missing' if not ready else 'multiple','tickets':seen,'kg':None}
    return {'status':'weighed','ticket':ready[0]['ticket'],'kg':ready[0]['kg'],'tickets':seen,
            'weight_digest':ready[0]['digest']}


def ticket_history(documents, item):
    matches = defaultdict(set)
    for raw in documents:
        if raw['ticket'] == item:
            chosen = Ticket.read(raw)
            matches[chosen.edition].add(fingerprint(chosen.export()))
    return [{'edition':edition,'variants':len(copies),'digests':sorted(copies)}
            for edition,copies in sorted(matches.items())]


def reserve_book(yard, documents):
    seen = ticket_rows(yard,documents,'reserve')
    return {'tickets':seen,'eligible_kg':sum(row['kg'] for row in seen if row['status']=='eligible')}


def conflicting_editions(documents):
    groups = defaultdict(lambda: defaultdict(set))
    for raw in documents:
        ticket=Ticket.read(raw)
        groups[ticket.identity][ticket.edition].add(fingerprint(ticket.export()))
    report=[]
    for key, revisions in sorted(groups.items()):
        live=max(revisions)
        for edition, variants in sorted(revisions.items()):
            if len(variants)>1:
                report.append({'ticket':key,'edition':edition,'effective':edition==live,'unique':len(variants)})
    return report


def weigh_window(yard, documents, kind, bed, start, stop):
    ready=[]
    discarded=[]
    for row in ticket_rows(yard,documents,kind,bed):
        if row['status']=='conflict':
            discarded.append({'ticket':row['ticket'],'status':'conflict'})
        elif start<=row['minute']<stop:
            destination=ready if row['status']=='eligible' else discarded
            destination.append({'ticket':row['ticket'],'kg':row['kg'],'status':row['status']})
    return {'eligible':ready,'discarded':discarded,'kg':sum(row['kg'] for row in ready)}


def load_cycles(yard, documents, bed):
    observed=ticket_rows(yard,documents,'inbound',bed)
    partition=ticket_rows(yard,documents,'recovery',bed)
    combined={}
    for kind, records in [('inbound',observed),('recovery',partition)]:
        for row in records:
            if row['status']=='eligible':
                minute=row['minute']
                timeline=combined.setdefault(minute,{'inbound_kg':0,'recovery_kg':0,'proofs':[]})
                timeline[kind+'_kg']+=row['kg']
                timeline['proofs'].append(row['ticket'])
    return [{'minute':minute,**report} for minute,report in sorted(combined.items())]


def readings_by_scale(yard, documents, scope):
    sources={}
    for ticket,edition,choices in best(documents):
        for item in choices:
            if item.scale not in scope:
                continue
            row=sources.setdefault(item.scale,{'eligible':0,'rejected':0,'conflicting':set()})
            if len(choices)>1:
                row['conflicting'].add(ticket)
            else:
                collection='eligible' if witnessed(yard,item.scale,item.minute,item.kind)=='calibrated' else 'rejected'
                row[collection]+=1
    return [{'scale':name,'eligible_records':counts['eligible'],'rejected_records':counts['rejected'],
             'conflicting_tickets':sorted(counts['conflicting'])} for name,counts in sorted(sources.items())]
