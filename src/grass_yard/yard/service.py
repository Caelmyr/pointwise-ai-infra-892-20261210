from .contracts import Bed, Scale, Work, Yard, label, span, units


def indexed(rows, read):
    if type(rows) is not list or not 1 <= len(rows) <= 1000:
        raise ValueError('yard roster must contain 1 to 1000 entries')
    result = {}
    for raw in rows:
        entry = read(raw)
        if entry.name in result:
            raise ValueError('repeated yard roster label')
        result[entry.name] = entry
    return dict(sorted(result.items()))


def decode_scale(raw):
    role = raw['kind']
    if role not in ('inbound','screen','recovery','reserve'):
        raise ValueError('unknown weighing station kind')
    return Scale(label(raw['scale']),role,*span(raw['calibrated']))


def decode_work(raw):
    mass = units(raw['kg'],1)
    return Work(label(raw['work']),label(raw['site']),mass,units(raw['fine_max_pct'],0,100),
                units(raw.get('extra_coarse_max_kg',0),0,mass))


def read(raw):
    name = label(raw['yard'])
    scales = indexed(raw['scales'],decode_scale)
    works = indexed(raw['work_orders'],decode_work)

    def read_bed(row):
        hopper = label(row['hopper_scale'])
        if hopper not in scales or scales[hopper].role != 'screen':
            raise ValueError('bed must reference a screen scale')
        first,stop = span(row['window'])
        return Bed(label(row['bed']),label(row['run']),first,stop,hopper)

    beds = indexed(raw['beds'],read_bed)
    runs = [item.run for item in beds.values()]
    if len(runs) != len(set(runs)):
        raise ValueError('screening run assigned to multiple beds')
    return Yard(name,beds,scales,works)


def find(items, key, name):
    key = label(key)
    if key not in items:
        raise ValueError(f'unknown {name}')
    return items[key]


def bed_of(yard, name):
    return find(yard.beds,name,'sand bed')


def work_of(yard, name):
    return find(yard.works,name,'work order')


def witnessed(yard, scale_name, time, role):
    scale = yard.scales.get(scale_name)
    if scale is None:
        return 'unknown_scale'
    if scale.role != role:
        return 'wrong_station'
    if not scale.start <= time < scale.stop:
        return 'outside_calibration'
    return 'calibrated'


def schedule(yard, time):
    units(time)
    return {'minute':time,'beds':[bed.export() for bed in yard.beds.values() if bed.covers(time)],
            'scales':[scale.export() for scale in yard.scales.values() if scale.start <= time < scale.stop]}


def bay_assignments(yard, site):
    label(site)
    return [{'work':row.name,'kg':row.mass,'fine_limit':row.fine_pct}
            for row in yard.works.values() if row.site == site]


def operating_windows(yard, name):
    bed=bed_of(yard,name)
    current=yard.scales[bed.hopper_scale]
    first=max(current.start,bed.start)
    stop=min(current.stop,bed.stop)
    missing=[]
    if first<stop:
        if first>bed.start:
            missing.append([bed.start,first])
        if stop<bed.stop:
            missing.append([stop,bed.stop])
        eligible=[first,stop]
    else:
        missing.append([bed.start,bed.stop])
        eligible=None
    return {'bed':name,'screen_window':[bed.start,bed.stop],'calibrated':eligible,'unsupported':missing}


def compatible_scales(yard, bed_id, role):
    bed=bed_of(yard,bed_id)
    scopes=[]
    for scale in yard.scales.values():
        if scale.role!=role:
            continue
        first,stop=max(scale.start,bed.start),min(scale.stop,bed.stop)
        if first<stop:
            scopes.append({'scale':scale.name,'window':[first,stop]})
    return {'bed':bed.name,'kind':role,'scales':scopes}
