"""独立的器件损耗反推工具（loss-inference）。

面向“共用无源段拿不到完整厂家损耗谱、但已有现场读数”的复核场景：
选定一个器件、一个核对波长、一个方向以及观察截止条件，遍历所有引用该
器件的光路，复用 ``pairing.select`` 的同配置双端配对规则，再结合

* 该方向发射端光模块的发送功率闭区间 ``tx``；
* 接收端读数及其误差形成的读数闭区间 ``[power-error, power+error]``；
* 光路中其余已知器件在该波长、该方向的损耗闭区间之和 ``known``；

把目标器件的实际损耗 ``x``（十分之一 dB 整数、非负）作为未知量，由
“可能的接收功率区间与读数区间必须相交”反推每条光路的约束：

    发送可能区间          T = [t_lo, t_hi]
    其余段损耗可能区间    R = [r_lo, r_hi]
    读数误差区间          O = [o_lo, o_hi]
    固定 x 时接收功率区间 Y(x) = [t_lo - r_hi - x, t_hi - r_lo - x]

Y(x) 与 O 相交当且仅当

    x >= t_lo - r_hi - o_hi
    x <= t_hi - r_lo - o_lo

再与 ``x >= 0`` 取交，得到该条证据的非负可行区间。多条光路的约束逐段
取交得到共同可行区间；交集为空时返回冲突光路及各自约束。

本模块只读清单与读数，不修改清单、不写存储、不调用验收规则；反推区间
是“现场测得约束”，与清单中厂家声明谱（``declared_interval``）并列呈现，
任何情况下都不会自动改写清单或被当作验收通过。
"""
from .pairing import select as select_pair
from .segments import profile
from .intervals import add, intersect
from .values import integer

DIRECTIONS = ('ab', 'ba')
DIRECTION_LABEL = {'ab': '甲 → 乙（ab）', 'ba': '乙 → 甲（ba）'}
ENDPOINT_READING = {'ab': 'b', 'ba': 'a'}


def fmt_interval(value):
    """把十分之一单位的整数区间格式化为一位小数的人类可读区间。"""
    if value is None:
        return '—'
    return f'{value[0] / 10:.1f} ~ {value[1] / 10:.1f}'


def reading_brief(row):
    return {'id': row['id'], 'channel': row['channel'], 'endpoint': row['endpoint'],
            'session': row['session'], 'revision': row['revision'], 'nm': row['nm'],
            'tick': row['tick'], 'power': row['power'], 'error': row['error'],
            'observed': [row['power'] - row['error'], row['power'] + row['error']]}


def declared_relation(declared, common):
    """比较清单声明谱与反推共同区间的关系（只描述，不改写）。"""
    if declared is None:
        return 'missing'
    if common is None:
        return 'aggregate_conflict'
    if intersect(declared, common) is None:
        return 'disjoint'
    if common[0] >= declared[0] and common[1] <= declared[1]:
        return 'inferred_inside_declared'
    if declared[0] >= common[0] and declared[1] <= common[1]:
        return 'declared_inside_inferred'
    return 'overlap'


def conflict_pairs(usable):
    pairs = []
    for index, left in enumerate(usable):
        for right in usable[index + 1:]:
            if intersect(left['constraint'], right['constraint']) is None:
                pairs.append({'a': left['channel'], 'a_label': left['label'],
                              'a_constraint': left['constraint'],
                              'b': right['channel'], 'b_label': right['label'],
                              'b_constraint': right['constraint']})
    return pairs


def build_evidence(context, channel, target_id, nm, direction, as_of, max_skew):
    """为一条引用目标器件的光路构造逐条可核对的证据记录。"""
    portfolio = context.portfolio
    pair = select_pair(portfolio, channel, max_skew, as_of)
    tx_module, rx_module = context.endpoints(channel, direction)
    target_segment = context.segments[target_id]

    evidence = {
        'channel': channel['id'], 'label': channel['label'],
        'path': channel['path'].copy(), 'direction': direction, 'nm': nm,
        'transmitter': tx_module['id'], 'receiver': rx_module['id'],
        'tx_interval': tx_module['tx'], 'rx_window': rx_module['rx'],
        'pair_state': pair['state'], 'pair': None, 'receive_reading': None,
        'declared_target': profile(target_segment, nm, direction),
        'status': 'excluded', 'reason_codes': [], 'reasons': [],
        'observed': None, 'known_loss': None, 'partial_known_loss': None,
        'segment_trace': [], 'missing_segments': [],
        'raw_bounds': None, 'constraint': None,
    }

    def exclude(code, message):
        evidence['reason_codes'].append(code)
        evidence['reasons'].append(message)
        return evidence

    if pair['state'] != 'paired':
        sessions = '、'.join(pair.get('sessions', [])) or '无测量组'
        return exclude(
            'no_pair',
            f'观察截止 {as_of} 刻度、双端允许时间差 {max_skew} 内，光路 {channel["id"]} 没有有效的'
            f'同配置双端配对（清单中可见测量组：{sessions}），该条证据无法参与。')

    evidence['pair'] = {'session': pair['session'], 'skew': pair['skew'],
                        'a': reading_brief(pair['a']), 'b': reading_brief(pair['b'])}
    receive = pair[ENDPOINT_READING[direction]]
    evidence['receive_reading'] = reading_brief(receive)

    if tx_module['tx_nm'] != nm:
        return exclude(
            'tx_wavelength',
            f'该方向由光模块 {tx_module["id"]} 发送，其发送波长为 {tx_module["tx_nm"]} nm，'
            f'与核对波长 {nm} nm 不一致，无法按此波长反推 {target_id} 的损耗，该条证据无法参与。')

    if receive['nm'] != nm:
        return exclude(
            'reading_wave',
            f'接收端读数 {receive["id"]} 的波长为 {receive["nm"]} nm，与核对波长 {nm} nm 不符'
            f'（读数功率 {receive["power"] / 10:.1f} dBm、误差 {receive["error"] / 10:.1f} dB），'
            f'该条证据无法参与。')

    sequence = channel['path'] if direction == 'ab' else reversed(channel['path'])
    partial = [0, 0]
    missing = []
    trace = []
    for key in sequence:
        if key == target_id:
            continue
        segment = context.segments[key]
        loss = profile(segment, nm, direction)
        trace.append({'id': key, 'label': segment['label'], 'loss': loss})
        if loss is None:
            missing.append(key)
        else:
            partial = add(partial, loss)

    evidence['partial_known_loss'] = partial
    evidence['segment_trace'] = trace
    evidence['missing_segments'] = missing

    if missing:
        names = '、'.join(f'{key}（{context.segments[key]["label"]}）' for key in missing)
        return exclude(
            'missing_profile',
            f'其余已知段 {names} 在 {nm} nm {DIRECTION_LABEL[direction]} 缺少损耗谱，'
            f'其余段损耗只能归集到 {fmt_interval(partial)} dB，无法形成完整反推，该条证据无法参与。')

    known = partial
    observed = [receive['power'] - receive['error'], receive['power'] + receive['error']]
    tx = tx_module['tx']
    lower_raw = tx[0] - known[1] - observed[1]
    upper_raw = tx[1] - known[0] - observed[0]
    lower = max(0, lower_raw)
    upper = upper_raw
    evidence['known_loss'] = known
    evidence['observed'] = observed
    evidence['raw_bounds'] = [lower_raw, upper_raw]

    if lower > upper:
        evidence['status'] = 'self_conflict'
        evidence['constraint'] = [lower, upper]
        evidence['reason_codes'].append('empty_constraint')
        evidence['reasons'].append(
            f'按发送规格 {fmt_interval(tx)} dBm、其余段损耗 {fmt_interval(known)} dB、'
            f'读数误差区间 {fmt_interval(observed)} dBm 推算，目标损耗不存在非负可行值'
            f'（原始下界 {lower_raw / 10:.1f}、上界 {upper_raw / 10:.1f} dB；非负裁剪后 '
            f'{lower / 10:.1f} > {upper / 10:.1f}），该光路自身约束矛盾。')
        return evidence

    evidence['status'] = 'usable'
    evidence['constraint'] = [lower, upper]
    evidence['reasons'].append(
        f'该光路给出约束：{target_id} 在 {nm} nm {DIRECTION_LABEL[direction]} 的非负损耗 '
        f'x ∈ [{lower / 10:.1f}, {upper / 10:.1f}] dB（整数边界 [{lower}, {upper}]，单位 0.1 dB）。')
    return evidence


def infer_loss(context, target_id, nm, direction, as_of, max_skew):
    """执行一次独立反推，返回结构化、可逐条核对的结果。

    参数中的功率/损耗边界均为十分之一单位整数；返回值全部为 JSON 友好的
    普通字典/列表。
    """
    integer(nm, '核对波长', 800, 1800)
    if direction not in DIRECTIONS:
        raise ValueError('方向必须为 ab（甲→乙）或 ba（乙→甲）')
    integer(as_of, '观察截止', 0, 10**9)
    integer(max_skew, '允许时间差', 0, 3600)

    target = context.segments.get(target_id)
    if target is None:
        raise ValueError('未知器件')

    declared = profile(target, nm, direction)
    referencing = [cid for cid in sorted(context.channels)
                   if target_id in context.channels[cid]['path']]
    evidences = [build_evidence(context, context.channels[cid], target_id,
                                 nm, direction, as_of, max_skew)
                 for cid in referencing]
    usable = [row for row in evidences if row['status'] == 'usable']

    result = {
        'tool': 'loss-inference',
        'method': '复用同配置双端配对；由发送规格、读数误差区间与其余已知段损耗区间反解目标器件非负损耗；多条光路约束取交。',
        'target': target_id, 'target_label': target['label'],
        'nm': nm, 'direction': direction, 'direction_label': DIRECTION_LABEL[direction],
        'as_of': as_of, 'max_skew': max_skew,
        'portfolio_name': context.portfolio['name'], 'revision': context.portfolio['revision'],
        'declared_interval': declared,
        'counts': {
            'referencing': len(referencing),
            'usable': len(usable),
            'excluded': sum(row['status'] == 'excluded' for row in evidences),
            'self_conflict': sum(row['status'] == 'self_conflict' for row in evidences),
        },
        'evidences': evidences,
        'overall': None, 'headline': '', 'common_interval': None, 'conflict': None,
        'declared_relation': 'not_applicable',
        'notice': '本结果是现场读数与模块/谱规格导出的“测得约束”，不是清单厂家声明谱；'
                  '工具不修改清单、不写入验收，也不构成验收通过。验收仍按原有预算与观测规则执行。',
    }

    if not referencing:
        result['overall'] = 'no_reference'
        result['declared_relation'] = 'declared_only' if declared is not None else 'missing'
        declared_text = (f'清单中该器件在 {nm} nm {DIRECTION_LABEL[direction]} 的声明范围为 '
                         f'{fmt_interval(declared)} dB。' if declared is not None
                         else f'清单中该器件在 {nm} nm {DIRECTION_LABEL[direction]} 也没有声明损耗谱。')
        result['headline'] = (
            f'器件 {target_id}（{target["label"]}）没有被任何光路引用，不存在可用于反推的光路证据；'
            + declared_text)
        return result

    if not usable:
        result['overall'] = 'no_evidence'
        result['declared_relation'] = 'declared_only' if declared is not None else 'missing'
        declared_text = (f'清单声明范围为 {fmt_interval(declared)} dB，' if declared is not None
                         else '清单在该波长方向没有声明目标器件损耗谱，')
        result['headline'] = (
            f'共有 {len(referencing)} 条光路引用 {target_id}，但在当前波长、方向与观测条件下'
            f'没有一条形成有效反推证据；请逐条查看下方排除原因（缺配对、波长不符或缺其他段谱）。'
            + declared_text + '反推不会补写清单谱。')
        return result

    common = usable[0]['constraint'].copy()
    for row in usable[1:]:
        common = intersect(common, row['constraint'])

    if len(usable) == 1:
        only = usable[0]
        result['overall'] = 'single'
        result['common_interval'] = only['constraint']
        result['declared_relation'] = declared_relation(declared, only['constraint'])
        result['headline'] = (
            f'只有光路 {only["channel"]}（{only["label"]}）一条有效证据，'
            f'{target_id} 在 {nm} nm {DIRECTION_LABEL[direction]} 的非负损耗约束为 '
            f'{fmt_interval(only["constraint"])} dB；该区间尚未经多条光路交集核对，不能作为共同结论。')
        return result

    if common is not None:
        result['overall'] = 'feasible'
        result['common_interval'] = common
        result['declared_relation'] = declared_relation(declared, common)
        result['headline'] = (
            f'{len(usable)} 条可用光路的约束存在重叠：{target_id} 在 {nm} nm '
            f'{DIRECTION_LABEL[direction]} 的非负损耗共同可行区间为 '
            f'{fmt_interval(common)} dB（整数边界 [{common[0]}, {common[1]}]，单位 0.1 dB）。')
        return result

    lower_row = max(usable, key=lambda row: row['constraint'][0])
    upper_row = min(usable, key=lambda row: row['constraint'][1])
    gap = lower_row['constraint'][0] - upper_row['constraint'][1]
    result['overall'] = 'conflict'
    result['conflict'] = {
        'gap': gap, 'gap_text': f'{gap / 10:.1f} dB',
        'lower_from': lower_row['channel'], 'lower_from_label': lower_row['label'],
        'lower_bound': lower_row['constraint'][0],
        'upper_from': upper_row['channel'], 'upper_from_label': upper_row['label'],
        'upper_bound': upper_row['constraint'][1],
        'pairs': conflict_pairs(usable),
    }
    result['declared_relation'] = 'aggregate_conflict'
    result['headline'] = (
        f'{len(usable)} 条可用光路的约束没有交集：光路 {lower_row["channel"]} 要求损耗不低于 '
        f'{lower_row["constraint"][0] / 10:.1f} dB，而光路 {upper_row["channel"]} 给出的上界为 '
        f'{upper_row["constraint"][1] / 10:.1f} dB，相差 {gap / 10:.1f} dB。'
        f'请核对冲突光路的读数、配对与其余段谱；工具不会替任何一条约束改写清单。')
    return result
