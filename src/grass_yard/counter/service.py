from ..bagging import service as bagging
from ..yard.contracts import label
from ..yard_book import service as book
from . import queries


class Desk:
    read = {'evidence':queries.evidence,'roster':queries.roster,'samples':queries.samples,
            'report':queries.report,'ledger':queries.ledger}
    mutations = {'register','weigh','sample','seal','receive'}
    routes = tuple(sorted(mutations | read.keys() | {'recipe'}))

    def __init__(self,path):
        self.store = book.YardBook(path)

    def operate(self,name,body):
        if name not in self.routes:
            raise ValueError('unknown yard action')
        if type(body) is not dict:
            raise ValueError('yard action needs an object')
        with self.store.transaction(name in self.mutations) as db:
            if name == 'register':
                return book.enroll(db,body)
            yard = book.station(db,label(body['yard']))
            if name in ('weigh','sample'):
                return book.ingest(db,yard,'weight' if name=='weigh' else 'screen',body)
            if name == 'seal':
                return bagging.seal(db,yard,body)
            if name == 'receive':
                return bagging.deliver(db,yard.name,body)
            if name == 'recipe':
                return bagging.check(db,yard,body['bed'],body['work'])
            return self.read[name](db,yard,body)


def example():
    scales = [{'scale':scale,'kind':kind,'calibrated':[10,30]} for scale,kind in
              [('gate','inbound'),('hopper','screen'),('collector','recovery'),('stock','reserve')]]
    beds = [{'bed':key,'run':run,'window':[15,25],'hopper_scale':'hopper'} for key,run in [('S10','r10'),('S12','r12')]]
    work = {'work':'court-east','site':'court-east','kg':100,'fine_max_pct':20,'extra_coarse_max_kg':20}
    return {'yard':'grass-yard','scales':scales,'beds':beds,'work_orders':[work]}


def weights(recovery_run='r12'):
    return [{'ticket':'g10','kind':'inbound','scale':'gate','bed':'S10','run':'r10','minute':16,'edition':1,
             'gross_kg':113,'tare_kg':13},
            {'ticket':'g12','kind':'inbound','scale':'gate','bed':'S12','run':'r12','minute':16,'edition':1,
             'gross_kg':133,'tare_kg':13},
            {'ticket':'recover-12','kind':'recovery','scale':'collector','bed':'S12','run':recovery_run,
             'grade':'fine','minute':22,'edition':1,'gross_kg':25,'tare_kg':5},
            {'ticket':'stock-20','kind':'reserve','scale':'stock','minute':21,'edition':1,
             'grade':'coarse','gross_kg':24,'tare_kg':4}]


def hoppers():
    return [{'bed':bed,'run':run,'grade':mesh,'scale':'hopper','edition':1,'minute':20,'gross_kg':mass+5,'tare_kg':5}
            for bed,run in [('S10','r10'),('S12','r12')] for mesh,mass in [('fine',10),('mid',30),('coarse',60)]]


def demo(desk):
    setup = example()
    desk.operate('register',setup)
    source = {'yard':setup['yard']}
    desk.operate('sample',{**source,'delivery':'hoppers','rows':hoppers()})
    desk.operate('weigh',{**source,'delivery':'tickets','rows':weights()})
    proof = desk.operate('report',{**source,'bed':'S10','against':'S12'})
    blocked = desk.operate('report',{**source,'bed':'S12'})
    sealed = desk.operate('seal',{**source,'bag':'east-one','bed':'S10','work':'court-east'})
    accepted = desk.operate('receive',{**source,'bag':'east-one','seal':sealed['seal'],'work':'court-east',
                                     'site':'court-east','receipt':'crew-east'})
    return {'comparison':proof,'fault':blocked,'sealed':sealed,'received':accepted}
