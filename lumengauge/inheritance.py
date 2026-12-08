"""按接收方向复核替换演练的证据继承（scope-evidence）。

保守演练中候选配置与旧读数配置标识不同，候选不继承任何旧读数。
directional 模式下，对每条受影响光路的每个接收方向逐项比对原配置与
候选配置的：

1. 实际端点光模块（甲/乙两端的编号、波长、功率区间、接收窗口与储备）；
2. 该方向真实经过的有序器件（甲→乙按路径正序，乙→甲逆序）；
3. 方向适用波长（发送端发送波长，且必须与接收端接收波长一致）；
4. 每个有序器件在该波长、该方向上的损耗闭区间（含缺谱）。

只有以上事实全部一致且原方向预算可计算时，该方向才判定为
``inherited``，允许把原同组配对中属于该接收方向的读数及其配置来源
带入候选预算复核。预算状态相同（例如仍是 ready）或预测数值接近都
不能替代参数级证明；任一端点、路径、波长、方向损耗谱变化，或任一
侧缺谱，都判定为变化/无法证明，该方向必须明确补测。
"""
from .identity import digest
from .measurement import reconcile
from .segments import profile

CONSERVATIVE = 'conservative'
DIRECTIONAL = 'directional'
MODES = (CONSERVATIVE, DIRECTIONAL)

# 方向继承结论
INHERITED = 'inherited'        # 完整证明未受影响，旧方向读数连同来源继承
CHANGED = 'changed'             # 方向物理事实/损耗谱改变，必须补测
UNPROVABLE = 'unprovable'       # 缺谱/波长不配等导致无法完成证明，必须补测
NO_READING = 'no_reading'       # 事实可比但原同组配对没有该方向读数

# 失效/阻断理由码（稳定英文键，前端映射中文说明）
REASON_LABELS = {
    'endpoint_changed': '实际端点光模块参数不一致',
    'path_changed': '有序器件路径或遍历顺序不一致',
    'wavelength_changed': '方向适用波长发生变化',
    'wavelength_mismatch': '发送波长与接收波长不匹配',
    'loss_profile_changed': '适用波长的方向损耗谱参数改变',
    'original_spectrum_missing': '原配置该方向缺少适用损耗谱',
    'candidate_spectrum_missing': '候选配置该方向缺少适用损耗谱',
    'no_old_pair': '原同组配对缺少该方向读数',
}

DIRECTIONS = ('ab', 'ba')
DIRECTION_LABELS = {'ab': '甲 → 乙', 'ba': '乙 → 甲'}
# 某方向的预算使用接收端读数：ab 的接收端是乙(endpoint b)，ba 是甲(endpoint a)
READING_ENDPOINT = {'ab': 'b', 'ba': 'a'}

HARD_BUDGET_STATES = ('wavelength', 'outside', 'partial')
CONFLICT_EVIDENCE_STATES = ('outside', 'deviation')


def validate_mode(mode):
    if mode not in MODES:
        raise ValueError('证据继承方式必须为 conservative（保守）或 directional（按方向证明）')
    return mode


def _endpoint_facts(context, channel, direction):
    transmitter, receiver = context.endpoints(channel, direction)
    source_endpoint = 'a' if direction == 'ab' else 'b'
    target_endpoint = 'b' if direction == 'ab' else 'a'
    return {'source_endpoint': source_endpoint, 'target_endpoint': target_endpoint,
            'transmitter': transmitter, 'receiver': receiver}


def _traversal(channel, direction):
    path = channel['path']
    return list(path) if direction == 'ab' else list(reversed(path))


def audit_direction(old_context, new_context, channel_id, direction, before, after):
    """审计单条光路的单个方向，返回可复核的证明记录。"""
    old_channel = old_context.channel(channel_id)
    new_channel = new_context.channel(channel_id)
    old_budget = before['budget'][direction]
    new_budget = after['budget'][direction]
    pair = before['pair']

    old_ep = _endpoint_facts(old_context, old_channel, direction)
    new_ep = _endpoint_facts(new_context, new_channel, direction)
    old_sequence = _traversal(old_channel, direction)
    new_sequence = _traversal(new_channel, direction)
    nm = old_budget['nm']

    entries = []
    for position in range(max(len(old_sequence), len(new_sequence))):
        old_id = old_sequence[position] if position < len(old_sequence) else None
        new_id = new_sequence[position] if position < len(new_sequence) else None
        old_segment = old_context.segments.get(old_id) if old_id else None
        new_segment = new_context.segments.get(new_id) if new_id else None
        old_loss = profile(old_segment, nm, direction) if old_segment is not None else None
        candidate_loss = profile(new_segment, nm, direction) if new_segment is not None else None
        entries.append({
            'position': position,
            'segment': old_id or new_id,
            'old_segment_id': old_id,
            'candidate_segment_id': new_id,
            'label': (old_segment or new_segment)['label'],
            'nm': nm,
            'direction': direction,
            'old_loss': old_loss,
            'candidate_loss': candidate_loss,
            'loss_changed': old_loss != candidate_loss,
        })

    reasons = []
    endpoints_unchanged = (old_ep['transmitter'] == new_ep['transmitter']
                           and old_ep['receiver'] == new_ep['receiver'])
    if not endpoints_unchanged:
        reasons.append('endpoint_changed')
    if old_sequence != new_sequence:
        reasons.append('path_changed')
    if old_budget['nm'] != new_budget['nm']:
        reasons.append('wavelength_changed')
    if old_budget['state'] == 'wavelength' or new_budget['state'] == 'wavelength':
        reasons.append('wavelength_mismatch')
    if old_budget['state'] == 'unknown':
        reasons.append('original_spectrum_missing')
    if new_budget['state'] == 'unknown':
        reasons.append('candidate_spectrum_missing')
    if any(entry['loss_changed'] for entry in entries):
        reasons.append('loss_profile_changed')

    # 原同组配对中属于本接收方向的读数身份（配对结果同时含 a/b 两端读数）
    reading = None
    if pair.get('state') == 'paired':
        reading = pair[READING_ENDPOINT[direction]]
    else:
        reasons.append('no_old_pair')

    spectrum_blocked = any(code in reasons for code in
                           ('wavelength_mismatch', 'original_spectrum_missing',
                            'candidate_spectrum_missing'))
    physical_changed = any(code in reasons for code in
                            ('endpoint_changed', 'path_changed', 'wavelength_changed',
                             'loss_profile_changed'))

    if reading is None:
        status = NO_READING
    elif spectrum_blocked:
        status = UNPROVABLE
    elif physical_changed:
        status = CHANGED
    else:
        status = INHERITED

    inherited_evidence = None
    if status == INHERITED:
        # 证明通过后，用候选预算（此处与原预算逐项相同）复算旧方向读数，
        # 读数本身不被改写，只附加继承谱系。
        reconciled = reconcile(new_budget, reading)
        inherited_evidence = {
            **reconciled,
            'lineage': {
                'kind': 'directional_inheritance',
                'reading_id': reading['id'],
                'endpoint': reading['endpoint'],
                'session': pair['session'],
                'pair_skew': pair['skew'],
                'reading_revision': reading['revision'],
                'source_config_revision': before.get('portfolio_revision'),
            },
        }

    proof_facts = {
        'channel': channel_id,
        'direction': direction,
        'nm': nm,
        'endpoints': {
            'old': {'source_endpoint': old_ep['source_endpoint'],
                    'target_endpoint': old_ep['target_endpoint'],
                    'transmitter': old_ep['transmitter']['id'],
                    'receiver': old_ep['receiver']['id']},
            'candidate': {'source_endpoint': new_ep['source_endpoint'],
                          'target_endpoint': new_ep['target_endpoint'],
                          'transmitter': new_ep['transmitter']['id'],
                          'receiver': new_ep['receiver']['id']},
        },
        'traversal': {'old': old_sequence, 'candidate': new_sequence},
        'losses': [{'segment': e['segment'], 'nm': e['nm'], 'direction': direction,
                    'old_loss': e['old_loss'], 'candidate_loss': e['candidate_loss']}
                   for e in entries],
    }

    return {
        'direction': direction,
        'label': DIRECTION_LABELS[direction],
        'status': status,
        'status_text': {'inherited': '证明未受影响，读数可继承',
                        'changed': '方向参数已变化，必须补测',
                        'unprovable': '证据不完整，无法证明，必须补测',
                        'no_reading': '原同组配对无该方向读数'}[status],
        'inheritance_allowed': status == INHERITED,
        'requires_remeasure': status != INHERITED,
        'reason_codes': reasons,
        'reasons': [REASON_LABELS[code] for code in reasons],
        'wavelength': nm,
        'wavelength_match': old_budget['state'] != 'wavelength'
                             and new_budget['state'] != 'wavelength',
        'old_budget_state': old_budget['state'],
        'candidate_budget_state': new_budget['state'],
        'endpoints': {'old': old_ep, 'candidate': new_ep, 'unchanged': endpoints_unchanged},
        'traversal': {'old': old_sequence, 'candidate': new_sequence},
        'proof_entries': entries,
        'old_reading': reading,
        'old_reading_identity': reading['id'] if reading is not None else None,
        'source_revision': reading['revision'] if reading is not None else None,
        'pair_session': pair.get('session'),
        'inherited_evidence': inherited_evidence,
        'proof_digest': digest(proof_facts),
    }


def decide_channel(directions, after):
    """汇总一条光路的方向继承复核结论。

    候选预算始终以候选配置完整重算的结果为准：预算出现波长不配、部分
    或完全超窗，或继承读数与候选预算冲突，直接不通过；只要存在任一
    未获证明的方向，候选就只能是待补测（review），绝不能因另一方向
    读数一致而签成通过；全部方向证明继承且证据一致、预算皆有储备时
    才给出 accept。
    """
    budget_state = after['qualification']['budget']
    hard_budget = budget_state in HARD_BUDGET_STATES
    conflict_directions = [d for d in directions.values()
                           if d['inherited_evidence'] is not None
                           and d['inherited_evidence']['state'] in CONFLICT_EVIDENCE_STATES]
    non_inherited = [d for d in directions.values() if d['status'] != INHERITED]
    all_consistent = all(d['inherited_evidence'] is not None
                         and d['inherited_evidence']['state'] == 'consistent'
                         for d in directions.values())

    if hard_budget or conflict_directions:
        decision = 'reject'
    elif not non_inherited and budget_state == 'ready' and all_consistent:
        decision = 'accept'
    else:
        decision = 'review'

    required = []
    for direction in DIRECTIONS:
        item = directions[direction]
        if item['status'] != INHERITED:
            required.append({
                'direction': direction,
                'label': item['label'],
                'status': item['status'],
                'reason_codes': item['reason_codes'],
                'reasons': item['reasons'],
                'old_reading_id': item['old_reading_identity'],
                'source_revision': item['source_revision'],
            })

    reasons = []
    if hard_budget:
        reasons.append(f'candidate_budget_{budget_state}')
    for item in conflict_directions:
        reasons.append(f"inherited_conflict:{item['direction']}:"
                       f"{item['inherited_evidence']['state']}")
    for item in non_inherited:
        for code in item['reason_codes']:
            reasons.append(f"{item['direction']}:{code}")

    return {
        'state': decision,
        'budget_state': budget_state,
        'inherited_count': sum(d['status'] == INHERITED for d in directions.values()),
        'remeasure_count': len(required),
        'required_measurements': required,
        'reasons': reasons,
    }


def audit_channel(old_portfolio, new_portfolio, old_context, new_context,
                  channel_id, before, after):
    """对一条受影响光路执行双向证明审计并给出候选复核结论。"""
    before = {**before, 'portfolio_revision': old_portfolio['revision']}
    after = {**after, 'portfolio_revision': new_portfolio['revision']}
    directions = {
        direction: audit_direction(old_context, new_context, channel_id,
                                   direction, before, after)
        for direction in DIRECTIONS
    }
    return {'channel': channel_id, 'mode': DIRECTIONAL,
            'directions': directions, 'decision': decide_channel(directions, after)}


def summarize(results):
    """汇总整次演练所有受影响光路的方向继承结论与补测要求。"""
    channel_rows = []
    required_measurements = []
    counts = {'accept': 0, 'review': 0, 'reject': 0}
    for row in results:
        inheritance = row.get('inheritance')
        if inheritance is None:
            continue
        decision = inheritance['decision']
        counts[decision['state']] += 1
        channel_rows.append({
            'channel': row['channel'],
            'decision': decision['state'],
            'budget_state': decision['budget_state'],
            'inherited': decision['inherited_count'],
            'remeasure_required': decision['remeasure_count'],
        })
        for item in decision['required_measurements']:
            required_measurements.append({'channel': row['channel'], **item})
    return {'decisions': counts, 'channels': channel_rows,
            'required_measurements': required_measurements}
