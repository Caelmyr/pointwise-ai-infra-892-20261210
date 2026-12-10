from ..screens.service import proportions, screen, screen_snapshot
from ..weigh.contracts import fingerprint
from ..weigh.service import inbound, ticket_rows
from ..yard.contracts import GRADES
from .contracts import Inspection, Measure


def inspect(yard, bed, weigh_data, screen_data):
    entry = inbound(yard,bed,weigh_data)
    hoppers = screen(yard,bed,screen_data)
    recovered = ticket_rows(yard,weigh_data,'recovery',bed)
    discrepancy = None
    if entry['status'] != 'weighed':
        state = 'needs_inbound'
    elif not hoppers['complete']:
        state = 'needs_screen'
    else:
        discrepancy = entry['kg']-hoppers['total_kg']
        if discrepancy < 0:
            state = 'overweight'
        elif discrepancy > 0:
            state = 'unreconciled'
        elif not entry['kg']:
            state = 'empty'
        elif any(row['status']=='conflict' for row in recovered):
            state = 'conflicting_recovery'
        elif any(row['status']=='eligible' and row['kg'] for row in recovered):
            state = 'extra_recovery'
        else:
            state = 'closed'
    return Inspection(state,entry,hoppers,tuple(recovered),discrepancy)


def audited(yard, bed, weigh_data, screen_data):
    checked = inspect(yard,bed,weigh_data,screen_data)
    result = checked.export()
    masses = screen_snapshot(checked.screen)
    result['screen_share'] = proportions(masses)
    result['weigh_return_summary'] = summarize_returns(checked)
    return result


def summarize_returns(checked):
    eligible = {name:0 for name in GRADES}
    rejected = {}
    for event in checked.returns:
        if event['status'] == 'eligible':
            eligible[event['grade']] += event['kg']
        else:
            status = event['status']
            rejected[status] = rejected.get(status,0)+1
    return {'eligible_by_grade':eligible,'excluded_by_status':rejected,'eligible_total_kg':sum(eligible.values())}


def certified_components(report):
    if report.state != 'closed':
        return []
    return [Measure(row['grade'],row['kg'],'screen',row['evidence_digest']) for row in report.screen['grades']]


def eligible_returns(report):
    return [row for row in report.returns if row['status']=='eligible' and row['kg']]


def recovery_settlement(report):
    """Explain an inbound-vs-screen gap with independently weighed recovery vouchers.

    The mass difference is never booked into a screen grade on its own. A gap is
    settled only when eligible, run-matched recovery tickets cover it grade by
    grade without exceeding the observed discrepancy.
    """
    gap = report.discrepancy
    if gap is None or gap <= 0:
        return {'settled':False,'gap_kg':gap,'explained_kg':0,'components':[],
                'conflict':any(row['status']=='conflict' for row in report.returns),
                'unexplained_kg':gap}
    components = []
    explained = 0
    for row in eligible_returns(report):
        remaining = gap-explained
        if remaining <= 0:
            break
        kg = min(row['kg'],remaining)
        components.append(Measure(row['grade'],kg,'recovery',row['digest']))
        explained += kg
    conflict = any(item['status']=='conflict' for item in report.returns)
    return {'settled':not conflict and explained==gap,'gap_kg':gap,'explained_kg':explained,
            'components':[item.export() for item in components],'conflict':conflict,
            'unexplained_kg':gap-explained}


def raw_composition(report):
    """Whole-bed inbound composition: screened bins plus vouched recovered material."""
    settlement = recovery_settlement(report)
    parts = [Measure(row['grade'],row['kg'],'screen',row['evidence_digest'])
             for row in report.screen['grades'] if row['status']=='screened']
    parts.extend(Measure(item['grade'],item['kg'],'recovery',item['evidence'])
                 for item in settlement['components'])
    totals = {name:0 for name in GRADES}
    for item in parts:
        totals[item.grade] += item.kg
    inbound = report.inbound.get('kg')
    return {'inbound_kg':inbound,'components':[item.export() for item in parts],
            'grade_totals_kg':totals,'accounted_kg':sum(totals.values()),
            'fully_accounted':inbound is not None and sum(totals.values())==inbound}


def closed_profile(report):
    components = [entry.export() for entry in certified_components(report)]
    total = sum(row['kg'] for row in components)
    return {'state':report.state,'total_kg':total,'components':components,
            'evidence':fingerprint({'weigh':report.inbound.get('weight_digest'),'components':components}) if components else None}


def contrast(first, second):
    one = screen_snapshot(first.screen)
    two = screen_snapshot(second.screen)
    return {'same_screen_shares':proportions(one)==proportions(two),
            'left_state':first.state,'right_state':second.state,
            'left_discrepancy_kg':first.discrepancy,'right_discrepancy_kg':second.discrepancy,
            'differences':[{'grade':name,'left_kg':one.get(name),'right_kg':two.get(name)} for name in GRADES]}


def weigh_skew(report):
    rejected = [item for item in report.returns if item['status']!='eligible']
    recovery_conflicts = [item['ticket'] for item in rejected if item['status']=='conflict']
    confirmed = summarize_returns(report)['eligible_total_kg']
    return {'observed_discrepancy_kg':report.discrepancy,'return_kg':confirmed,
            'unexplained_kg':report.discrepancy-confirmed if report.discrepancy is not None else None,
            'conflicting_tickets':recovery_conflicts}


def meter_audit(report):
    stages = [('inbound', report.inbound.get('kg')), ('screens', report.screen['total_kg']),
              ('eligible_return', summarize_returns(report)['eligible_total_kg'])]
    return [{'stage':stage,'kg':weight,'available':weight is not None} for stage,weight in stages]


def ready_members(report):
    counts = {name:0 for name in ('screened','conflict','missing')}
    for row in report.screen['grades']:
        counts[row['status']] += 1
    return {'state':report.state,'grades':counts,'usable_inbound':report.inbound['status']=='weighed',
            'any_return':bool(report.returns)}


def context_evidence(report):
    result=[]
    for label, rows in [('inbound',report.inbound['tickets']),('recovery',report.returns)]:
        for row in rows:
            result.append({'type':label,'ticket':row['ticket'],'status':row['status'],'kg':row.get('kg'),
                           'digest':row.get('digest')})
    for row in report.screen['grades']:
        result.append({'type':'screen','grade':row['grade'],'status':row['status'],'kg':row['kg'],
                       'digest':row.get('evidence_digest')})
    return result


def range_completeness(report):
    masses=screen_snapshot(report.screen)
    missing=[key for key in GRADES if key not in masses]
    mass=sum(masses.values())
    inbound=report.inbound.get('kg')
    maximum=max(0,inbound-mass) if inbound is not None else None
    return {'measured_kg':mass,'unmeasured_grades':missing,'inbound_kg':inbound,
            'maximum_unclassified_kg':maximum,'consistency':mass<=inbound if inbound is not None else None}


def retained_evidence(report):
    data={}
    for entry in report.screen['grades']:
        if entry['status']=='screened':
            data[entry['grade']]={'kg':entry['kg'],'source':entry['evidence_digest']}
    return {'state':report.state,'inbound_evidence':report.inbound.get('weight_digest'),
            'screen_evidence':data,'frontier_kg':report.discrepancy}


def compare_discrepancy(left, right):
    if left.discrepancy is None or right.discrepancy is None:
        return {'status':'not_comparable','left':left.state,'right':right.state}
    split=contrast(left,right)
    return {'status':'comparable','report':split,'increment_kg':right.discrepancy-left.discrepancy,
            'only_normalized_equal':split['same_screen_shares'] and left.discrepancy!=right.discrepancy}


def verified_coverage(report):
    net=report.inbound.get('kg')
    observed=report.screen['total_kg']
    known=screen_snapshot(report.screen)
    unknown=[name for name in GRADES if name not in known]
    if net is None:
        status='unknown_input'
    elif net<observed:
        status='over_observed'
    elif unknown:
        status='partial_hoppers'
    else:
        status='complete_hoppers'
    return {'status':status,'inbound_kg':net,'screened_kg':observed,'known_grades':known,'unknown_grades':unknown,
            'headroom_kg':net-observed if net is not None else None,'screen_only_closes':report.state=='closed'}
