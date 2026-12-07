from .values import text


def normalize(row, optics, segments):
    a, b = text(row['a'], '甲端'), text(row['b'], '乙端')
    if a == b or a not in optics or b not in optics:
        raise ValueError('双端必须引用不同已知光模块')
    path = row['path']
    if not isinstance(path, list) or not path or len(path) > 50 or any(not isinstance(x, str) or x not in segments for x in path):
        raise ValueError('光路必须由已知器件组成')
    if len(set(path)) != len(path):
        raise ValueError('光路器件不可重复')
    return {'id': text(row['id'], '光路编号'), 'label': text(row['label'], '光路名称'),
            'a': a, 'b': b, 'path': path.copy()}
