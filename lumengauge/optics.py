from .values import text, integer
from .intervals import bounds


def normalize(row):
    return {
        'id': text(row['id'], '光模块编号'),
        'tx_nm': integer(row['tx_nm'], '发送波长', 800, 1800),
        'rx_nm': integer(row['rx_nm'], '接收波长', 800, 1800),
        'tx': bounds(row['tx'], '发送功率'),
        'rx': bounds(row['rx'], '接收允许区间'),
        'reserve': integer(row['reserve'], '验收储备', 0, 100),
    }
