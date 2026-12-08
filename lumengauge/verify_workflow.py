"""使用内置交付批次实际执行指定工作流，并输出交付证据。"""
import argparse
import json
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from .service import Workspace
from .storage import Store
from .identity import digest

EXAMPLE = Path(__file__).resolve().parents[1] / 'examples' / 'commission.json'


def set_profile_cell(segment, nm, direction, bounds):
    """在候选器件谱中把指定波长的方向损耗改成给定闭区间。"""
    profile = next(p for p in segment['profiles'] if p['nm'] == nm)
    profile[direction] = list(bounds)


def find_trial_row(result, channel):
    return next(row for row in result['affected'] if row['channel'] == channel)


def check_inheritance(work, identity, data, directory):
    """方向证据继承对照：单改 1310 正向 vs 两方向谱同改，外加缺谱与不可改写核对。"""
    import hashlib
    example_bytes = EXAMPLE.read_bytes()
    example_hash_before = hashlib.sha256(example_bytes).hexdigest()
    record = work.issue(identity, 120, 10)

    tr = next(x for x in data['segments'] if x['id'] == 'TR')

    # 对照 A：共享段 TR 只改 1310 nm 的甲→乙（ab）正向谱；
    # 数值取 [14,19]，北路 ab 候选预算仍为 ready（储备充足）。
    control_a = deepcopy(tr)
    set_profile_cell(control_a, 1310, 'ab', [14, 19])
    trial_a = work.trial(identity, 'TR', control_a, 120, 10, mode='directional')
    assert trial_a['mode'] == 'directional'
    assert [r['channel'] for r in trial_a['affected']] == ['N-17', 'W-04']
    assert trial_a['untouched'] == ['E-28']

    north_a = find_trial_row(trial_a, 'N-17')
    inh_a = north_a['inheritance']
    ab_a, ba_a = inh_a['directions']['ab'], inh_a['directions']['ba']

    # 被改的 1310 正向：预算状态仍是 ready，但参数级证明不通过 → 必须补测，旧读数不继承。
    assert ab_a['status'] == 'changed'
    assert 'loss_profile_changed' in ab_a['reason_codes']
    tr_entry_ab = next(e for e in ab_a['proof_entries'] if e['segment'] == 'TR')
    assert tr_entry_ab['old_loss'] == [28, 36] and tr_entry_ab['candidate_loss'] == [14, 19]
    assert tr_entry_ab['loss_changed'] is True
    assert ab_a['candidate_budget_state'] == 'ready'
    assert north_a['after']['budget']['ab']['prediction'] == [-77, -44]
    assert ab_a['old_reading_identity'] == 'N-b-1'
    assert ab_a['source_revision'] == 'BN-R3'
    assert ab_a['inherited_evidence'] is None
    assert ab_a['requires_remeasure'] is True

    # 未被触及的 1490 乙→甲方向：端点/顺序/波长/各段 ba 损耗逐项一致 → 证明继承。
    assert ba_a['status'] == 'inherited' and ba_a['reason_codes'] == []
    assert ba_a['inheritance_allowed'] is True
    assert ba_a['old_reading_identity'] == 'N-a-1'
    assert ba_a['source_revision'] == 'BN-R3'
    assert ba_a['pair_session'] == 'rack-main'
    assert ba_a['inherited_evidence']['state'] == 'consistent'
    assert ba_a['inherited_evidence']['reading'] == 'N-a-1'
    assert ba_a['inherited_evidence']['lineage']['source_config_revision'] == 'BN-R3'
    assert ba_a['inherited_evidence']['lineage']['reading_id'] == 'N-a-1'
    assert north_a['after']['budget']['ba']['prediction'] == [-92, -54]
    assert inh_a['decision']['state'] == 'review'
    assert [item['direction'] for item in inh_a['decision']['required_measurements']] == ['ab']
    assert trial_a['inheritance_summary']['decisions'] == {'accept': 0, 'review': 1, 'reject': 1}

    # 西路同受 TR 影响：ab 候选预算仍 partial，完整重算保留明确不通过；
    # 其 ba 方向同样可证明继承旧读数 W-a-1，但不能救回光路结论。
    west_a = find_trial_row(trial_a, 'W-04')
    w_ab_a, w_ba_a = west_a['inheritance']['directions']['ab'], west_a['inheritance']['directions']['ba']
    assert w_ab_a['status'] == 'changed' and w_ab_a['old_reading_identity'] == 'W-b-1'
    assert west_a['after']['budget']['ab']['state'] == 'partial'
    assert west_a['after']['qualification']['state'] == 'reject'
    assert west_a['inheritance']['decision']['state'] == 'reject'
    assert 'candidate_budget_partial' in west_a['inheritance']['decision']['reasons']
    assert w_ba_a['status'] == 'inherited'
    assert w_ba_a['old_reading_identity'] == 'W-a-1'
    assert w_ba_a['inherited_evidence']['state'] == 'consistent'

    # 保守模式原样可用：默认调用不带 inheritance 审计，delta 行为与既有约定一致。
    conservative = work.trial(identity, 'TR', control_a, 120, 10)
    assert conservative['mode'] == 'conservative'
    assert 'inheritance' not in find_trial_row(conservative, 'N-17')
    assert find_trial_row(conservative, 'N-17')['delta']['directions']['ab']['power_change'] == [17, 14]
    conservative_explicit = work.trial(identity, 'TR', control_a, 120, 10, mode='conservative')
    assert 'inheritance' not in find_trial_row(conservative_explicit, 'W-04')
    try:
        work.trial(identity, 'TR', control_a, 120, 10, mode='guess')
    except ValueError:
        pass
    else:
        raise AssertionError('未知继承方式未拒绝')

    # 对照 B：同时改两个承载方向的谱——1310 ab 与 1490 ba 都改，
    # 其中北路 ba 的改动很小，候选预算状态仍是 ready，但谱参数已变。
    control_b = deepcopy(tr)
    set_profile_cell(control_b, 1310, 'ab', [14, 19])
    set_profile_cell(control_b, 1490, 'ba', [20, 30])
    trial_b = work.trial(identity, 'TR', control_b, 120, 10, mode='directional')
    north_b = find_trial_row(trial_b, 'N-17')
    inh_b = north_b['inheritance']
    ab_b, ba_b = inh_b['directions']['ab'], inh_b['directions']['ba']
    assert ab_b['status'] == 'changed'
    assert ba_b['status'] == 'changed'
    tr_ba_b = next(e for e in ba_b['proof_entries'] if e['segment'] == 'TR')
    assert tr_ba_b['old_loss'] == [23, 33] and tr_ba_b['candidate_loss'] == [20, 30]
    assert north_b['after']['budget']['ba']['prediction'] == [-89, -51]
    assert ba_b['candidate_budget_state'] == 'ready'
    assert ba_b['inherited_evidence'] is None and ba_b['old_reading_identity'] == 'N-a-1'
    assert inh_b['decision']['state'] == 'review'
    assert sorted(item['direction'] for item in inh_b['decision']['required_measurements']) == ['ab', 'ba']

    # 核心对照：同样是北路乙→甲方向、预算状态同样 ready，
    # 谱未变的对照 A 得到 inherited，谱已变的对照 B 得到 changed。
    contrast = {
        'control_A_ba': {'budget_state': ba_a['candidate_budget_state'],
                         'spectrum_changed': False, 'verdict': ba_a['status'],
                         'old_reading': ba_a['old_reading_identity']},
        'control_B_ba': {'budget_state': ba_b['candidate_budget_state'],
                         'spectrum_changed': True, 'verdict': ba_b['status'],
                         'old_reading': ba_b['old_reading_identity']},
        'control_A_ab_trap': {'budget_state': ab_a['candidate_budget_state'],
                              'spectrum_changed': True, 'verdict': ab_a['status'],
                              'old_reading': ab_a['old_reading_identity']},
    }
    assert contrast['control_A_ba']['budget_state'] == contrast['control_B_ba']['budget_state'] == 'ready'
    assert contrast['control_A_ba']['verdict'] == 'inherited'
    assert contrast['control_B_ba']['verdict'] == 'changed'
    assert contrast['control_A_ab_trap']['verdict'] == 'changed'

    # 缺谱情形一：原清单该方向就缺 1490 谱 → 不算有证明，显示旧读数身份但不得继承。
    gap_old = deepcopy(data)
    tr_gap = next(x for x in gap_old['segments'] if x['id'] == 'TR')
    tr_gap['profiles'] = [p for p in tr_gap['profiles'] if p['nm'] == 1310]
    gap_identity = work.import_portfolio(gap_old)['id']
    gap_candidate = deepcopy(tr_gap)
    set_profile_cell(gap_candidate, 1310, 'ab', [14, 19])
    trial_gap_old = work.trial(gap_identity, 'TR', gap_candidate, 120, 10, mode='directional')
    gap_ba = find_trial_row(trial_gap_old, 'N-17')['inheritance']['directions']['ba']
    assert gap_ba['status'] == 'unprovable'
    assert 'original_spectrum_missing' in gap_ba['reason_codes']
    assert gap_ba['inheritance_allowed'] is False
    assert gap_ba['inherited_evidence'] is None
    assert gap_ba['old_reading_identity'] == 'N-a-1'
    assert find_trial_row(trial_gap_old, 'N-17')['inheritance']['decision']['state'] == 'review'

    # 缺谱情形二：原谱完整但候选删掉 1490 谱 → 候选方向未知，同样不能证明继承。
    gap_cand = deepcopy(tr)
    gap_cand['profiles'] = [p for p in gap_cand['profiles'] if p['nm'] == 1310]
    set_profile_cell(gap_cand, 1310, 'ab', [14, 19])
    trial_gap_new = work.trial(identity, 'TR', gap_cand, 120, 10, mode='directional')
    gap_new_ba = find_trial_row(trial_gap_new, 'N-17')['inheritance']['directions']['ba']
    assert gap_new_ba['status'] == 'unprovable'
    assert 'candidate_spectrum_missing' in gap_new_ba['reason_codes']
    assert gap_new_ba['inheritance_allowed'] is False

    # 原清单与旧交接件未被改写：源文件哈希不变、库内规范清单仍是 BN-R3 原谱、
    # 原光路验收仍为 accept，封存的旧交接件在独立实例中仍复算一致。
    assert hashlib.sha256(EXAMPLE.read_bytes()).hexdigest() == example_hash_before
    stored = work.get_portfolio(identity)
    assert stored['revision'] == 'BN-R3'
    stored_tr = next(s for s in stored['segments'] if s['id'] == 'TR')
    assert next(p for p in stored_tr['profiles'] if p['nm'] == 1310)['ab'] == [28, 36]
    assert next(p for p in stored_tr['profiles'] if p['nm'] == 1490)['ba'] == [23, 33]
    assert work.inspect(identity, 'N-17', 120, 10)['qualification']['state'] == 'accept'
    assert work.store.get('receipts', record['digest']) == record
    other = Workspace(Store(Path(directory) / 'inherit-other.sqlite'))
    assert other.verify(record) == record
    assert not other.list_portfolios()

    return {
        'control_A': {'north_ab': ab_a['status'], 'north_ba': ba_a['status'],
                     'north_decision': inh_a['decision']['state'],
                     'west_decision': west_a['inheritance']['decision']['state'],
                     'summary': trial_a['inheritance_summary']['decisions']},
        'control_B': {'north_ab': ab_b['status'], 'north_ba': ba_b['status'],
                      'north_ba_budget_state': ba_b['candidate_budget_state'],
                      'north_decision': inh_b['decision']['state'],
                      'required': inh_b['decision']['required_measurements']},
        'contrast': contrast,
        'spectrum_gap': {'original_missing': gap_ba['status'],
                        'candidate_missing': gap_new_ba['status']},
        'conservative_mode': 'preserved',
        'source_untouched': example_hash_before[:16],
        'receipt_digest': record['digest'],
    }


def verify(workflow):
    data = json.loads(EXAMPLE.read_text(encoding='utf-8'))
    with TemporaryDirectory(prefix='lumen-check-') as directory:
        work = Workspace(Store(Path(directory) / 'data.sqlite'))
        imported = work.import_portfolio(data)
        identity = imported['id']
        def detail(channel='N-17', tick=120, skew=10):
            return work.inspect(identity, channel, tick, skew)
        if workflow == 'intake':
            shuffled = deepcopy(data)
            shuffled['channels'].reverse()
            assert work.import_portfolio(shuffled)['id'] == identity
            bad = deepcopy(data)
            bad['channels'][0]['path'].append('不存在')
            try:
                work.import_portfolio(bad)
            except ValueError:
                pass
            else:
                raise AssertionError('未知器件未拒绝')
            assert len(work.list_portfolios()) == 1
            return {'identity': identity, 'channels': len(imported['portfolio']['channels']), 'unknown_reference': 'rejected'}
        if workflow == 'budget':
            result = detail()['budget']['ab']
            assert result['prediction'] == [-94, -58] and result['state'] == 'ready'
            assert detail('W-04')['budget']['ab']['state'] == 'partial'
            return result
        if workflow == 'direction':
            result = detail()['budget']
            assert result['ab']['nm'] == 1310 and result['ba']['nm'] == 1490
            assert result['ab']['loss_trace']['entries'][0]['id'] == 'PX' and result['ba']['loss_trace']['entries'][0]['id'] == 'N-end'
            bad = deepcopy(data)
            next(x for x in bad['optics'] if x['id'] == 'N-B')['rx_nm'] = 1550
            added = work.import_portfolio(bad)
            assert work.inspect(added['id'], 'N-17', 120, 10)['budget']['ab']['state'] == 'wavelength'
            return {key: row['prediction'] for key, row in result.items()}
        if workflow == 'pair':
            pair = detail()['pair']
            assert pair['session'] == 'rack-main' and pair['skew'] == 3
            assert detail(skew=2)['pair']['state'] == 'unpaired'
            assert detail(tick=150, skew=30)['pair']['session'] == 'rack-late'
            return pair
        if workflow == 'reconcile':
            good, bad = detail()['evidence'], detail('W-04')['evidence']
            assert good['state'] == 'consistent' and bad['state'] == 'conflict'
            return {'north': good, 'west': bad}
        if workflow == 'qualification':
            result = work.summary(identity, 120, 10)
            assert result['counts'] == {'accept': 1, 'review': 0, 'reject': 2}
            assert detail(skew=2)['qualification']['state'] == 'review'
            return {'counts': result['counts'], 'tight_window': detail(skew=2)['qualification']}
        if workflow == 'segments':
            loss_trace = detail()['budget']['ab']['loss_trace']
            assert loss_trace['total'] == [48, 64]
            missing = deepcopy(data)
            next(x for x in missing['segments'] if x['id'] == 'TR')['profiles'].pop(0)
            added = work.import_portfolio(missing)
            unknown = work.inspect(added['id'], 'N-17', 120, 10)['budget']['ab']['loss_trace']
            assert unknown['total'] is None and unknown['missing'] == ['TR']
            return {'complete': loss_trace, 'missing': unknown}
        if workflow in ('trial', 'compare'):
            candidate = deepcopy(next(x for x in data['segments'] if x['id'] == 'TR'))
            candidate['profiles'][0]['ab'] = [14, 19]
            result = work.trial(identity, 'TR', candidate, 120, 10)
            assert len(result['affected']) == 2 and result['untouched'] == ['E-28']
            north = next(x for x in result['affected'] if x['channel'] == 'N-17')
            assert north['delta']['directions']['ab']['power_change'] == [17, 14]
            assert north['delta']['observations_invalidated']
            assert detail()['qualification']['state'] == 'accept'
            if workflow == 'trial':
                return {'affected': [x['channel'] for x in result['affected']], 'untouched': result['untouched']}
            return {'north': north['delta'], 'west': next(x for x in result['affected'] if x['channel'] == 'W-04')['delta']}
        if workflow == 'inheritance':
            return check_inheritance(work, identity, data, directory)
        if workflow in ('receipt', 'verify'):
            record = work.issue(identity, 120, 10)
            assert work.store.get('receipts', record['digest']) == record
            other = Workspace(Store(Path(directory) / 'another.sqlite'))
            assert other.verify(record) == record and not other.list_portfolios()
            false = deepcopy(record)
            false['body']['report']['counts']['accept'] += 1
            false['digest'] = digest(false['body'])
            try:
                other.verify(false)
            except ValueError:
                pass
            else:
                raise AssertionError('复算不一致未拒绝')
            assert len(other.store.list('receipts')) == 1
            return {'digest': record['digest'], 'counts': record['body']['report']['counts'], 'tampered': 'rejected'}
        raise ValueError('未知工作流')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workflow')
    args = parser.parse_args()
    print(json.dumps(verify(args.workflow), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
