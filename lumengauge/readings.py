from .values import integer, text


def normalize(row, channels):
    channel = text(row['channel'], '光路')
    endpoint = row['endpoint']
    if channel not in channels or endpoint not in ('a', 'b'):
        raise ValueError('读数必须对应已知光路端点')
    return {'id': text(row['id'], '读数编号'), 'channel': channel, 'endpoint': endpoint,
            'session': text(row['session'], '测量组'), 'revision': text(row['revision'], '现场配置'),
            'nm': integer(row['nm'], '读数波长', 800, 1800),
            'tick': integer(row['tick'], '测量刻度', 0, 10**9),
            'power': integer(row['power'], '功率读数', -1000, 1000),
            'error': integer(row['error'], '测量误差', 0, 100)}
