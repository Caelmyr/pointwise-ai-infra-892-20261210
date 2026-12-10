from dataclasses import dataclass


@dataclass(frozen=True)
class Inspection:
    state: str
    inbound: dict
    screen: dict
    returns: tuple[dict,...]
    discrepancy: int | None

    def export(self):
        return {'state':self.state,'inbound':self.inbound,'screen':self.screen,'returns':list(self.returns),
                'discrepancy_kg':self.discrepancy}


@dataclass(frozen=True)
class Measure:
    grade: str
    kg: int
    origin: str
    evidence: str

    def export(self):
        return {'grade':self.grade,'kg':self.kg,'origin':self.origin,'evidence':self.evidence}
