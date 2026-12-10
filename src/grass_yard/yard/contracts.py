from dataclasses import dataclass
import re


GRADES = ('fine', 'mid', 'coarse')
BOUND = 10**12
ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,47}\Z')


def label(value):
    if not isinstance(value, str) or not ID.fullmatch(value):
        raise ValueError('expected a yard label')
    return value


def units(value, lower=0, upper=BOUND):
    if type(value) is not int or not lower <= value <= upper:
        raise ValueError(f'expected an integer in [{lower}, {upper}]')
    return value


def grade(value):
    if value not in GRADES:
        raise ValueError('unknown screen grade')
    return value


def span(raw):
    if type(raw) is not list or len(raw) != 2:
        raise ValueError('two window boundaries required')
    first = units(raw[0], 0, BOUND-1)
    return first, units(raw[1], first+1)


@dataclass(frozen=True)
class Bed:
    name: str
    run: str
    start: int
    stop: int
    hopper_scale: str

    def covers(self, time):
        return self.start <= time < self.stop

    def export(self):
        return {'bed': self.name, 'run': self.run, 'window': [self.start,self.stop],
                'hopper_scale': self.hopper_scale}


@dataclass(frozen=True)
class Scale:
    name: str
    role: str
    start: int
    stop: int

    def export(self):
        return {'scale':self.name,'kind':self.role,'calibrated':[self.start,self.stop]}


@dataclass(frozen=True)
class Work:
    name: str
    site: str
    mass: int
    fine_pct: int
    reserve: int

    def export(self):
        return {'work':self.name,'site':self.site,'kg':self.mass,'fine_max_pct':self.fine_pct,
                'extra_coarse_max_kg':self.reserve}


@dataclass(frozen=True)
class Yard:
    name: str
    beds: dict[str,Bed]
    scales: dict[str,Scale]
    works: dict[str,Work]

    def export(self):
        return {'yard':self.name,'beds':[bed.export() for bed in self.beds.values()],
                'scales':[scale.export() for scale in self.scales.values()],
                'work_orders':[work.export() for work in self.works.values()]}
