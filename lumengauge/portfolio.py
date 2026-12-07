from . import optics, segments, channels, readings
from .values import records, text, unique
from .identity import digest


def normalize(data):
    if not isinstance(data, dict):
        raise ValueError('光路清单必须为对象')
    os = unique([optics.normalize(x) for x in records(data['optics'], '光模块')], 'id', '光模块')
    ss = unique([segments.normalize(x) for x in records(data['segments'], '器件')], 'id', '器件')
    cs = unique([channels.normalize(x, os, ss) for x in records(data['channels'], '光路')], 'id', '光路')
    rs = unique([readings.normalize(x, cs) for x in records(data['readings'], '读数', 5000)], 'id', '读数')
    if not cs:
        raise ValueError('至少需要一条光路')
    positions = {(r['channel'], r['session'], r['revision'], r['endpoint'], r['tick']) for r in rs.values()}
    if len(positions) != len(rs):
        raise ValueError('同组同刻端点读数重复')
    return {'name': text(data['name'], '清单名称'), 'revision': text(data['revision'], '配置标识'),
            **{k: sorted(v.values(), key=lambda r: r['id']) for k, v in [('optics', os), ('segments', ss), ('channels', cs), ('readings', rs)]}}


def identify(data):
    return digest(normalize(data))
