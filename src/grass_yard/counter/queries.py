from ..bagging import service as bagging
from ..reconciliation.service import (audited, compare_discrepancy, context_evidence, contrast, inspect,
                                      meter_audit, range_completeness, raw_composition, ready_members,
                                      retained_evidence, recovery_settlement, verified_coverage, weigh_skew)
from ..screens.service import (histogram, percentile_at, precise_scale_contribution, screen, screen_changes,
                               screen_snapshot, series_by_grade, small_large_ratio, source_timeline)
from ..weigh.service import conflicting_editions, load_cycles, readings_by_scale, reserve_book, ticket_history, weigh_window
from ..yard.contracts import grade, label, span, units
from ..yard.service import bay_assignments, bed_of, compatible_scales, operating_windows, schedule
from ..yard_book import service as book


def roster(db, yard, body):
    if 'bed' in body and 'kind' in body:
        return compatible_scales(yard,body['bed'],body['kind'])
    if 'bed' in body:
        return operating_windows(yard,body['bed'])
    if 'minute' in body:
        return schedule(yard,body['minute'])
    if 'site' in body:
        return {'work_orders':bay_assignments(yard,body['site'])}
    return yard.export()


def evidence(db, yard, body):
    if 'compare' in body:
        before, after = body['compare']
        return book.delivery_compare(db,yard.name,label(body['kind']),label(before),label(after))
    if 'copy' in body:
        return book.verify_copy(db,yard.name,label(body['kind']),label(body['delivery']),body['copy'])
    if body.get('extent') is True:
        return {'beds':book.evidence_extent(db,yard.name)}
    if 'scales' in body:
        scope={label(value) for value in body['scales']}
        return {'scales':readings_by_scale(yard,book.records(db,yard.name,'weight'),scope)}
    if body.get('conflicts') is True:
        return {'conflicts':conflicting_editions(book.records(db,yard.name,'weight'))}
    if 'bed' in body:
        bed=bed_of(yard,body['bed'])
        readings=book.records(db,yard.name,'weight')
        if 'window' in body:
            kind=body['kind']
            if kind not in ('recovery','inbound'):
                raise ValueError('weigh window belongs to an inbound or recovery scale')
            return weigh_window(yard,readings,kind,bed,*span(body['window']))
        return {'timeline':load_cycles(yard,readings,bed)}
    if 'delivery' in body:
        return book.delivery(db,yard.name,label(body['kind']),label(body['delivery']))
    if 'ticket' in body:
        return {'history':ticket_history(book.records(db,yard.name,'weight'),label(body['ticket']))}
    if body.get('reserve') is True:
        return reserve_book(yard,book.records(db,yard.name,'weight'))
    return {'deliveries':book.manifests(db,yard.name)}


def samples(db, yard, body):
    bed = bed_of(yard,body['bed'])
    reports = book.records(db,yard.name,'screen')
    if body.get('timeline') is True:
        return source_timeline(yard,bed,reports)
    if 'grade' in body:
        return series_by_grade(yard,bed,reports,grade(body['grade']))
    if 'revisions' in body:
        first,latest=body['revisions']
        first=units(first,1)
        return screen_changes(yard,bed,reports,first,units(latest,first))
    hoppers = screen(yard,bed,reports)
    if 'ratio' in body:
        return small_large_ratio(hoppers,*body['ratio'])
    if 'scale_factor' in body:
        return precise_scale_contribution(hoppers,units(body['scale_factor'],1))
    if body.get('histogram') is True:
        return histogram(hoppers)
    if 'through' in body:
        return {'bed':bed.name,'through':body['through'],'fraction':percentile_at(screen_snapshot(hoppers),body['through']),
                'complete':hoppers['complete']}
    return hoppers


def report(db, yard, body):
    bed = bed_of(yard,body['bed'])
    weights = book.records(db,yard.name,'weight')
    samples = book.records(db,yard.name,'screen')
    if 'against' in body:
        second = bed_of(yard,body['against'])
        left=inspect(yard,bed,weights,samples)
        right=inspect(yard,second,weights,samples)
        return compare_discrepancy(left,right) if body.get('detail') is True else contrast(left,right)
    if body.get('sources') is True:
        return {'sources':context_evidence(inspect(yard,bed,weights,samples))}
    if body.get('coverage') is True:
        return verified_coverage(inspect(yard,bed,weights,samples))
    if body.get('bounds') is True:
        return range_completeness(inspect(yard,bed,weights,samples))
    if body.get('fingerprints') is True:
        return retained_evidence(inspect(yard,bed,weights,samples))
    if body.get('raw') is True:
        return raw_composition(inspect(yard,bed,weights,samples))
    if body.get('settlement') is True:
        return recovery_settlement(inspect(yard,bed,weights,samples))
    if body.get('checks') is True:
        resolved = inspect(yard,bed,weights,samples)
        return {'trust':ready_members(resolved),'skew':weigh_skew(resolved),'audit':meter_audit(resolved)}
    return audited(yard,bed,weights,samples)


def ledger(db, yard, body):
    if 'site' in body:
        return bagging.dispatch_summary(db,yard.name,label(body['site']))
    if 'check' in body:
        return bagging.delivery_terms(db,yard.name,body['check'])
    if 'receipt' in body and body.get('mass') is True:
        return bagging.receipted_mass(db,yard.name,label(body['receipt']))
    if 'receipt' in body and body.get('verify') is True:
        return bagging.verify_receipt(db,yard.name,label(body['receipt']))
    if 'receipt' in body:
        return {'receipt':bagging.receipt(db,yard.name,label(body['receipt']))}
    if 'bed' in body:
        if body.get('stock') is True:
            return bagging.stock_summary(db,yard,label(body['bed']))
        return bagging.inventory(db,yard,label(body['bed']))
    if 'bag' in body:
        return {'bag':bagging.lookup(db,yard.name,label(body['bag']))}
    return {'bags':bagging.bags(db,yard.name)}
