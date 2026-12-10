from dataclasses import dataclass

from ..yard.contracts import label


@dataclass(frozen=True)
class Bag:
    name: str
    bed: str
    work: str
    divert_recovery: bool = False

    @classmethod
    def read(cls, raw):
        diversion = raw.get('divert_recovery', False)
        if type(diversion) is not bool:
            raise ValueError('divert_recovery must be boolean')
        return cls(label(raw['bag']),label(raw['bed']),label(raw['work']),diversion)

    def export(self):
        return {'bag':self.name,'bed':self.bed,'work':self.work,'divert_recovery':self.divert_recovery}


@dataclass(frozen=True)
class Receipt:
    receipt: str
    bag: str
    seal: str
    work: str
    site: str

    @classmethod
    def read(cls, raw):
        return cls(*(label(raw[name]) for name in ('receipt','bag','seal','work','site')))

    def export(self):
        return {name:getattr(self,name) for name in ('receipt','bag','seal','work','site')}
