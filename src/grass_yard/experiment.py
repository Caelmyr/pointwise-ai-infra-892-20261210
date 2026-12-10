from .counter.service import example, hoppers, weights
from .reconciliation.service import inspect
from .yard.service import read


def workload(size):
    samples = hoppers()
    base = weights()
    expanded = [dict(samples[index % len(samples)]) for index in range(max(6,size))]
    return read(example()), base, expanded


def measure(case):
    yard, tickets, samples = case
    results = [inspect(yard,bed,tickets,samples) for bed in yard.beds.values()]
    return [{'state':result.state,'discrepancy_kg':result.discrepancy,'screen':result.screen,
             'recovery':result.returns} for result in results]


def variation(case, prng):
    yard, tickets, samples = case
    shuffled = list(samples)
    prng.shuffle(shuffled)
    shifted = list(reversed(tickets))
    shifted.extend(prng.choices(tickets,k=prng.randint(0,8)))
    return measure((yard,shifted,shuffled))


def observations(result):
    return {'closed_states':[row['state'] for row in result],
            'discrepancies_kg':[row['discrepancy_kg'] for row in result]}
