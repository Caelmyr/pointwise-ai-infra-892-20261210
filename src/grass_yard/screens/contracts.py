from dataclasses import dataclass

from ..yard.contracts import grade,label,units


@dataclass(frozen=True)
class Sample:
    bed: str
    run: str
    mesh: str
    edition: int
    time: int
    scale: str
    gross: int | None
    tare: int | None

    @classmethod
    def read(cls, raw):
        blank = raw.get('blank',False)
        if type(blank) is not bool:
            raise ValueError('screen blank must be boolean')
        gross = None if blank else units(raw['gross_kg'])
        tare = None if blank else units(raw['tare_kg'],0,gross)
        return cls(label(raw['bed']),label(raw['run']),grade(raw['grade']),units(raw['edition'],1),
                   units(raw['minute']),label(raw['scale']),gross,tare)

    @property
    def weight(self):
        return None if self.gross is None else self.gross-self.tare

    def export(self):
        core = {'bed':self.bed,'run':self.run,'grade':self.mesh,'edition':self.edition,'minute':self.time,'scale':self.scale}
        return {**core,'blank':True} if self.gross is None else {**core,'gross_kg':self.gross,'tare_kg':self.tare}
