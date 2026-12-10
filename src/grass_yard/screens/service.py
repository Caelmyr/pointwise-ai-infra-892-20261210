from collections import defaultdict
from fractions import Fraction

from ..weigh.contracts import compact,fingerprint
from ..yard.contracts import GRADES
from ..yard.service import witnessed
from .contracts import Sample


def screen_reason(yard, bed, item):
    if bed.run != item.run:
        return 'wrong_run'
    if item.scale != bed.hopper_scale:
        return 'wrong_hopper'
    if not bed.covers(item.time):
        return 'outside_run'
    reason = witnessed(yard,item.scale,item.time,'screen')
    if reason != 'calibrated':
        return reason
    return 'blank' if item.weight is None else 'eligible'


def collect(yard, bed, documents):
    observations = defaultdict(lambda:defaultdict(dict))
    excluded = []
    for source in documents:
        if source['bed'] != bed.name:
            continue
        item = Sample.read(source)
        reason = screen_reason(yard,bed,item)
        if reason != 'eligible':
            excluded.append({**item.export(),'status':reason})
            continue
        observations[item.mesh][item.edition][compact(item.export())]=item
    return observations, sorted(excluded,key=compact)


def screen(yard, bed, documents):
    groups, rejected = collect(yard,bed,documents)
    result = []
    for name in GRADES:
        editions = groups[name]
        if not editions:
            result.append({'grade':name,'status':'missing','kg':None})
            continue
        active = max(editions)
        chosen = sorted(editions[active].items())
        if len(chosen) > 1:
            result.append({'grade':name,'status':'conflict','edition':active,'kg':None,
                           'candidates':[item.export() for _,item in chosen]})
        else:
            item = chosen[0][1]
            result.append({'grade':name,'status':'screened','edition':active,'kg':item.weight,
                           'evidence_digest':fingerprint(item.export())})
    net = sum(row['kg'] for row in result if row['kg'] is not None)
    return {'grades':result,'total_kg':net,'rejected':rejected,'complete':all(row['kg'] is not None for row in result)}


def proportions(weights):
    net = sum(weights.values())
    return {name: str(Fraction(weights.get(name,0),net)) if net else None for name in GRADES}


def screen_snapshot(report):
    return {row['grade']:row['kg'] for row in report['grades'] if row['kg'] is not None}


def source_timeline(yard,bed,documents):
    groups, excluded = collect(yard,bed,documents)
    rows = []
    for name in GRADES:
        for edition, candidates in sorted(groups[name].items()):
            rows.append({'grade':name,'edition':edition,'weights':sorted({value.weight for value in candidates.values()}),
                         'evidence_count':len(candidates)})
    return {'bed':bed.name,'run':bed.run,'editions':rows,'excluded':excluded}


def percentile_at(weights, boundary):
    if boundary not in GRADES:
        raise ValueError('unknown screen boundary')
    net = sum(weights.values())
    if not net:
        return None
    smaller = sum(weights.get(grade,0) for grade in GRADES[:GRADES.index(boundary)+1])
    return str(Fraction(smaller,net))


def series_by_grade(yard, bed, documents, grade):
    groups, rejected = collect(yard,bed,documents)
    rows=[]
    for edition, values in sorted(groups[grade].items()):
        rows.append({'edition':edition,'net_weights':sorted({row.weight for row in values.values()}),
                     'proofs':sorted(fingerprint(item.export()) for item in values.values())})
    return {'grade':grade,'revisions':rows,'rejected':[row for row in rejected if row['grade']==grade]}


def histogram(report):
    amounts=screen_snapshot(report)
    profile=proportions(amounts)
    rows=[]
    for name in GRADES:
        rows.append({'grade':name,'kg':amounts.get(name),'share':profile[name],'through':percentile_at(amounts,name)})
    return {'complete':report['complete'],'total_kg':report['total_kg'],'histogram':rows}


def screen_changes(yard, bed, documents, from_edition, through):
    with_earlier=[row for row in documents if row['edition']<=from_edition]
    with_later=[row for row in documents if row['edition']<=through]
    earlier=screen(yard,bed,with_earlier)
    current=screen(yard,bed,with_later)
    fields=('status','kg','edition')
    differences=[]
    for first,second in zip(earlier['grades'],current['grades']):
        before={key:first.get(key) for key in fields}
        after={key:second.get(key) for key in fields}
        if before!=after:
            differences.append({'grade':first['grade'],'before':before,'after':after})
    return {'from':from_edition,'through':through,'changes':differences}


def precise_scale_contribution(report, factor):
    masses=screen_snapshot(report)
    transformed={name:mass*factor for name,mass in masses.items()}
    return {'invariant':proportions(masses)==proportions(transformed),'original':proportions(masses),
            'scaled':proportions(transformed),'scale':factor,'scaled_total_kg':sum(transformed.values())}


def small_large_ratio(report, left, right):
    masses=screen_snapshot(report)
    if left not in GRADES or right not in GRADES:
        raise ValueError('unknown screen grade')
    first=masses.get(left)
    second=masses.get(right)
    if first is None or second is None:
        status='incomplete'
    elif second==0:
        status='zero_denominator'
    else:
        status='supported'
    return {'numerator':left,'denominator':right,'kg':[first,second],'status':status,
            'ratio':str(Fraction(first,second)) if status=='supported' else None}
