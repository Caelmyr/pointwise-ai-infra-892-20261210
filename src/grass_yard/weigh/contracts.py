from dataclasses import dataclass
from hashlib import sha256
import json

from ..yard.contracts import grade, label, units


def compact(raw):
    return json.dumps(raw, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def fingerprint(raw):
    return sha256(compact(raw).encode('utf-8')).hexdigest()


@dataclass(frozen=True)
class Ticket:
    identity: str
    kind: str
    scale: str
    minute: int
    gross: int
    tare: int
    edition: int
    bed: str | None
    run: str | None
    grade: str | None

    @property
    def kg(self):
        return self.gross-self.tare

    @classmethod
    def read(cls, raw):
        kind = raw['kind']
        if kind not in ('inbound','recovery','reserve'):
            raise ValueError('invalid weigh ticket kind')
        gross = units(raw['gross_kg'])
        tare = units(raw['tare_kg'],0,gross)
        bed = label(raw['bed']) if kind != 'reserve' else None
        run = label(raw['run']) if kind != 'reserve' else None
        mesh = grade(raw['grade']) if kind != 'inbound' else None
        if kind == 'reserve' and mesh != 'coarse':
            raise ValueError('reserve contains only approved coarse sand')
        return cls(label(raw['ticket']),kind,label(raw['scale']),units(raw['minute']),gross,tare,
                   units(raw['edition'],1),bed,run,mesh)

    def export(self):
        raw = {'ticket':self.identity,'kind':self.kind,'scale':self.scale,'minute':self.minute,
               'gross_kg':self.gross,'tare_kg':self.tare,'edition':self.edition}
        if self.grade is not None:
            raw['grade'] = self.grade
        if self.bed is not None:
            raw.update(bed=self.bed,run=self.run)
        return raw
