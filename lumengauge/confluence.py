"""合流复核：多份独立交接件各自复算、内容相容性核对、现场读数合并与再封存。"""
from .batch import summarize
from .portfolio import normalize
from .receipt import seal, verify
from .values import integer

ENTITY_KINDS = (('optics', '光模块'), ('segments', '器件'), ('channels', '光路'))
POSITION_FIELDS = ('channel', 'session', 'revision', 'endpoint', 'tick')
MAX_SOURCES = 20


def source_info(receipt):
    portfolio = receipt['body']['portfolio']
    return {'digest': receipt['digest'], 'name': portfolio['name'], 'revision': portfolio['revision'],
            'channels': len(portfolio['channels']), 'readings': len(portfolio['readings'])}


def merge(receipts, as_of, max_skew):
    """复核两份及以上交接件并尝试合流；结果状态为 merged / incompatible / conflict / unverified。"""
    integer(as_of, '观察截止', 0, 10**9)
    integer(max_skew, '允许时间差', 0, 3600)
    if not isinstance(receipts, list) or not 2 <= len(receipts) <= MAX_SOURCES:
        raise ValueError(f'合流需要 2 至 {MAX_SOURCES} 份独立交接件')
    sources, failures = [], []
    for index, item in enumerate(receipts, 1):
        try:
            sources.append(verify(item))
        except (ValueError, KeyError, TypeError) as exc:
            failures.append({'index': index, 'error': str(exc)})
    if failures:
        return {'state': 'unverified', 'as_of': as_of, 'max_skew': max_skew, 'failures': failures}
    sources.sort(key=lambda row: row['digest'])
    if len({row['digest'] for row in sources}) != len(sources):
        raise ValueError('同一份交接件重复提交')
    portfolios = [normalize(row['body']['portfolio']) for row in sources]
    info = [source_info(row) for row in sources]
    differences = find_differences(sources, portfolios)
    if differences:
        return {'state': 'incompatible', 'as_of': as_of, 'max_skew': max_skew,
                'sources': info, 'differences': differences}
    merged_readings, duplicates, conflicts = merge_readings(sources, portfolios)
    if conflicts:
        return {'state': 'conflict', 'as_of': as_of, 'max_skew': max_skew,
                'sources': info, 'duplicates': duplicates, 'conflicts': conflicts}
    portfolio = merge_portfolio(sources, portfolios, merged_readings)
    report = summarize(portfolio, as_of, max_skew)
    transitions = compare(sources, portfolios, report, as_of, max_skew)
    body = {'version': 2, 'sources': sources, 'portfolio': portfolio,
            'as_of': as_of, 'max_skew': max_skew, 'report': report}
    return {'state': 'merged', 'as_of': as_of, 'max_skew': max_skew, 'sources': info,
            'duplicates': duplicates, 'portfolio': portfolio, 'report': report,
            'transitions': transitions, 'receipt': seal(body)}


def regenerate(body):
    """独立复算版本 2 合流交接件：递归复算来源后重走相同合流。"""
    if not isinstance(body.get('sources'), list):
        raise ValueError('合流交接件缺少来源')
    result = merge(body['sources'], body['as_of'], body['max_skew'])
    if result['state'] != 'merged':
        raise ValueError('交接件与独立复算结果不一致')
    return result['receipt']


def find_differences(sources, portfolios):
    """按实际内容核对配置标识与光模块、器件、光路定义；同名同号也要逐项一致。"""
    differences = []
    revisions = {}
    for source, portfolio in zip(sources, portfolios):
        revisions.setdefault(portfolio['revision'], []).append(source['digest'])
    if len(revisions) > 1:
        differences.append({'kind': '配置标识', 'id': 'revision', 'field': 'revision',
                            'values': [{'source': key, 'value': revision}
                                       for revision, keys in revisions.items() for key in keys]})
    for kind, label in ENTITY_KINDS:
        groups = {}
        for source, portfolio in zip(sources, portfolios):
            for row in portfolio[kind]:
                groups.setdefault(row['id'], []).append((source['digest'], row))
        for identity, entries in sorted(groups.items()):
            first = entries[0][1]
            if all(row == first for _, row in entries):
                continue
            for field in first:
                if field == 'id':
                    continue
                if any(row[field] != first[field] for _, row in entries):
                    differences.append({'kind': label, 'id': identity, 'field': field,
                                        'values': [{'source': key, 'value': row[field]}
                                                   for key, row in entries]})
    return differences


def merge_readings(sources, portfolios):
    """合并各来源读数；编号或同组同刻同端点的不同观测列为冲突，相同内容记为重复一致证据。"""
    readings, positions, duplicates, conflicts = {}, {}, [], []
    for source, portfolio in zip(sources, portfolios):
        for row in portfolio['readings']:
            existing = readings.get(row['id'])
            if existing is not None:
                if existing['reading'] == row:
                    existing['sources'].append(source['digest'])
                    duplicates.append({'id': row['id'], 'sources': existing['sources'].copy()})
                else:
                    conflicts.append({'kind': '重复读数编号', 'id': row['id'], 'occurrences': [
                        *[{'source': key, 'reading': existing['reading']} for key in existing['sources']],
                        {'source': source['digest'], 'reading': row}]})
                continue
            key = tuple(row[field] for field in POSITION_FIELDS)
            other = positions.get(key)
            if other is not None:
                conflicts.append({'kind': '同组同刻同端点',
                                  'position': dict(zip(POSITION_FIELDS, key)),
                                  'occurrences': [
                                      *[{'source': src, 'reading': other['reading']} for src in other['sources']],
                                      {'source': source['digest'], 'reading': row}]})
                continue
            entry = {'reading': row, 'sources': [source['digest']]}
            readings[row['id']] = entry
            positions[key] = entry
    return [entry['reading'] for entry in readings.values()], duplicates, conflicts


def merge_portfolio(sources, portfolios, readings):
    names = {portfolio['name'] for portfolio in portfolios}
    revision = portfolios[0]['revision']
    merged = {'name': names.pop() if len(names) == 1 else f'合流·{revision}', 'revision': revision,
              'readings': readings}
    for kind, _ in ENTITY_KINDS:
        seen = {}
        for portfolio in portfolios:
            for row in portfolio[kind]:
                seen.setdefault(row['id'], row)
        merged[kind] = list(seen.values())
    return normalize(merged)


def compare(sources, portfolios, report, as_of, max_skew):
    """同一观察截止与允许时差下，对照各来源单独判定与合流判定。"""
    summaries = [summarize(portfolio, as_of, max_skew) for portfolio in portfolios]
    transitions = []
    for row in report['results']:
        before = []
        for source, summary in zip(sources, summaries):
            found = next((item for item in summary['results'] if item['channel'] == row['channel']), None)
            before.append({'source': source['digest'],
                           'state': found['qualification']['state'] if found else 'absent',
                           'evidence': found['evidence']['state'] if found else None})
        after = {'state': row['qualification']['state'], 'evidence': row['evidence']['state']}
        if after['state'] == 'accept':
            shift = 'kept' if any(item['state'] == 'accept' for item in before) else 'completed'
        else:
            shift = 'pending'
        transitions.append({'channel': row['channel'], 'before': before, 'after': after, 'shift': shift})
    return transitions
