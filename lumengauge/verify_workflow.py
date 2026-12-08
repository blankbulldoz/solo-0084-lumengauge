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
        if workflow == 'selection':
            case = {
                'name': '选型共用段验证', 'revision': 'SEL-R1',
                'optics': [
                    {'id': 'A1', 'tx_nm': 1310, 'rx_nm': 1490, 'tx': [-20, -10], 'rx': [-200, -50], 'reserve': 10},
                    {'id': 'B1', 'tx_nm': 1490, 'rx_nm': 1310, 'tx': [-20, -10], 'rx': [-200, -50], 'reserve': 10},
                    {'id': 'A2', 'tx_nm': 1310, 'rx_nm': 1490, 'tx': [-20, -10], 'rx': [-200, -50], 'reserve': 10},
                    {'id': 'B2', 'tx_nm': 1490, 'rx_nm': 1310, 'tx': [-20, -10], 'rx': [-200, -50], 'reserve': 10}],
                'segments': [
                    {'id': 'SH', 'label': '共用段', 'profiles': [
                        {'nm': 1310, 'ab': [40, 50], 'ba': [40, 50]},
                        {'nm': 1490, 'ab': [40, 50], 'ba': [40, 50]}]},
                    {'id': 'X1', 'label': '支线一', 'profiles': [
                        {'nm': 1310, 'ab': [135, 150], 'ba': [135, 150]},
                        {'nm': 1490, 'ab': [135, 150], 'ba': [135, 150]}]},
                    {'id': 'X2', 'label': '支线二', 'profiles': [
                        {'nm': 1310, 'ab': [45, 55], 'ba': [40, 50]},
                        {'nm': 1490, 'ab': [40, 50], 'ba': [38, 48]}]}],
                'channels': [
                    {'id': 'C1', 'label': '北路', 'a': 'A1', 'b': 'B1', 'path': ['SH', 'X1']},
                    {'id': 'C2', 'label': '西路', 'a': 'A2', 'b': 'B2', 'path': ['SH', 'X2']}],
                'readings': []}
            sid = work.import_portfolio(case)['id']
            before = work.get_portfolio(sid)
            positions = [
                {'target': 'SH', 'candidates': [
                    {'key': 'cut', 'label': '共用段·低损', 'cost': 20, 'profiles': [
                        {'nm': 1310, 'ab': [10, 14], 'ba': [0, 2]},
                        {'nm': 1490, 'ab': [10, 14], 'ba': [0, 2]}]},
                    {'key': 'mid', 'label': '共用段·中损', 'cost': 45, 'profiles': [
                        {'nm': 1310, 'ab': [25, 30], 'ba': [25, 30]},
                        {'nm': 1490, 'ab': [25, 30], 'ba': [25, 30]}]}]},
                {'target': 'X1', 'candidates': [
                    {'key': 'trim', 'label': '支线一·整治', 'cost': 30, 'profiles': [
                        {'nm': 1310, 'ab': [30, 40], 'ba': [30, 40]},
                        {'nm': 1490, 'ab': [30, 40], 'ba': [30, 40]}]}]},
                {'target': 'X2', 'candidates': [
                    {'key': 'trim', 'label': '支线二·整治', 'cost': 15, 'profiles': [
                        {'nm': 1310, 'ab': [20, 25], 'ba': [20, 25]},
                        {'nm': 1490, 'ab': [20, 25], 'ba': [20, 25]}]}]}]
            result = work.select(sid, ['C1', 'C2'], 100, 15, positions)
            assert result['status'] == 'feasible' and result['combinations'] == 12
            assert result['solution']['cost'] == 30 and result['solution']['replacements'] == 1
            assert {c['target']: c['key'] for c in result['solution']['choices']} == {'SH': 'keep', 'X1': 'trim', 'X2': 'keep'}
            assert result['cheaper_rejected'] == 3
            north = next(r for r in result['required'] if r['channel'] == 'C1')
            assert north['directions']['ab']['state'] == 'ready'
            assert (north['directions']['ab']['low_margin'], north['directions']['ab']['high_margin']) == (90, 30)
            base = next(r for r in result['baseline'] if r['channel'] == 'C1')
            assert base['directions']['ab']['state'] == 'partial' and base['directions']['ab']['violations'] == ['low_window']
            # 最便宜的单项修复（共用段低损，费用 20）因共用段使西路乙→甲方向高出接收上窗
            tight = work.select(sid, ['C1', 'C2'], 20, 15, positions)
            assert tight['status'] == 'infeasible' and tight['blocker'] == 'cost'
            assert tight['analysis']['cheapest_power_ok_cost'] == 30
            assert tight['nearest'][0]['cost'] == 30 and tight['nearest'][0]['over_cost']
            assert not tight['nearest'][0]['violations']
            trap = next(n for n in tight['nearest']
                        if {c['target']: c['key'] for c in n['choices']}['SH'] == 'cut')
            assert trap['cost'] == 20 and not trap['over_cost']
            assert [(v['channel'], v['direction'], v['constraint']) for v in trap['violations']] == [
                ('C2', 'ba', 'high_window')]
            # 任何费用下都无法满足方向功率约束
            powerless = work.select(sid, ['C1', 'C2'], 1000, 15, [positions[0], positions[2]])
            assert powerless['status'] == 'infeasible' and powerless['blocker'] == 'power'
            assert powerless['analysis']['power_ok'] == 0
            # 只要求北路时共用段低损可行，但须展示西路风险升高
            risk = work.select(sid, ['C1'], 100, 15, positions)
            assert risk['status'] == 'feasible' and risk['solution']['cost'] == 20
            assert {c['target']: c['key'] for c in risk['solution']['choices']}['SH'] == 'cut'
            assert len(risk['affected']) == 1 and risk['affected'][0]['channel'] == 'C2'
            assert risk['affected'][0]['risk'] == 'degraded'
            assert risk['affected'][0]['directions']['ba']['before'] == 'ready'
            assert risk['affected'][0]['directions']['ba']['after'] == 'partial'
            assert risk['untouched'] == []
            tie = {
                'name': '选型次序验证', 'revision': 'SEL-T1',
                'optics': [
                    {'id': 'TA', 'tx_nm': 1310, 'rx_nm': 1490, 'tx': [-20, -10], 'rx': [-160, -40], 'reserve': 10},
                    {'id': 'TB', 'tx_nm': 1490, 'rx_nm': 1310, 'tx': [-20, -10], 'rx': [-160, -40], 'reserve': 10}],
                'segments': [
                    {'id': 'P', 'label': '段一', 'profiles': [
                        {'nm': 1310, 'ab': [120, 130], 'ba': [120, 130]},
                        {'nm': 1490, 'ab': [120, 130], 'ba': [120, 130]}]},
                    {'id': 'Q', 'label': '段二', 'profiles': [
                        {'nm': 1310, 'ab': [10, 12], 'ba': [10, 12]},
                        {'nm': 1490, 'ab': [10, 12], 'ba': [10, 12]}]}],
                'channels': [{'id': 'D1', 'label': '验证路', 'a': 'TA', 'b': 'TB', 'path': ['P', 'Q']}],
                'readings': []}
            tid = work.import_portfolio(tie)['id']
            tie_before = work.get_portfolio(tid)
            order_positions = [
                {'target': 'P', 'candidates': [
                    {'key': 'fixA', 'label': '段一·甲案', 'cost': 10, 'profiles': [
                        {'nm': 1310, 'ab': [60, 70], 'ba': [60, 70]},
                        {'nm': 1490, 'ab': [60, 70], 'ba': [60, 70]}]},
                    {'key': 'fixB', 'label': '段一·乙案', 'cost': 10, 'profiles': [
                        {'nm': 1310, 'ab': [60, 70], 'ba': [60, 70]},
                        {'nm': 1490, 'ab': [60, 70], 'ba': [60, 70]}]}]},
                {'target': 'Q', 'candidates': [
                    {'key': 'boost', 'label': '段二·微调', 'cost': 0, 'profiles': [
                        {'nm': 1310, 'ab': [8, 10], 'ba': [8, 10]},
                        {'nm': 1490, 'ab': [8, 10], 'ba': [8, 10]}]}]}]
            # 费用相同优先更少实际替换，仍相同按输入顺序取确定结果
            first = work.select(tid, ['D1'], 50, 10, order_positions)
            assert first == work.select(tid, ['D1'], 50, 10, order_positions)
            picks = {c['target']: c['key'] for c in first['solution']['choices']}
            assert picks == {'P': 'fixA', 'Q': 'keep'} and first['solution']['cost'] == 10
            # 缺谱候选不可行
            gap = work.select(tid, ['D1'], 50, 10, [{'target': 'P', 'candidates': [
                {'key': 'gap', 'label': '段一·缺谱', 'cost': 5, 'profiles': [
                    {'nm': 1310, 'ab': [60, 70], 'ba': [60, 70]}]}]}])
            assert gap['status'] == 'infeasible' and gap['blocker'] == 'power'
            assert gap['nearest'][0]['violations'][0]['constraint'] == 'unknown'
            assert gap['nearest'][0]['violations'][0]['missing'] == ['P']
            # 波长不配不可由选型修复
            mismatched = deepcopy(tie)
            next(x for x in mismatched['optics'] if x['id'] == 'TB')['rx_nm'] = 1550
            mid = work.import_portfolio(mismatched)['id']
            wave = work.select(mid, ['D1'], 50, 10, [order_positions[0]])
            assert wave['status'] == 'infeasible' and wave['blocker'] == 'power'
            assert any(v['constraint'] == 'wavelength' and v['direction'] == 'ab'
                       for v in wave['nearest'][0]['violations'])
            # 费用限制与方向功率约束可区分
            costly = work.select(tid, ['D1'], 5, 10, order_positions)
            assert costly['status'] == 'infeasible' and costly['blocker'] == 'cost'
            assert costly['nearest'][0]['over_cost'] and not costly['nearest'][0]['violations']
            # 非法输入拒绝
            for bad in (
                    [{'target': 'P', 'candidates': [{'key': 'same', 'label': '段一', 'cost': 1,
                                                     'profiles': tie['segments'][0]['profiles']}]}],
                    [{'target': 'P', 'candidates': []}, {'target': 'P', 'candidates': []}],
                    [{'target': 'ZZ', 'candidates': []}]):
                try:
                    work.select(tid, ['D1'], 50, 10, bad)
                except ValueError:
                    pass
                else:
                    raise AssertionError('非法选型输入未拒绝')
            try:
                work.select(tid, ['ZZ'], 50, 10, [])
            except ValueError:
                pass
            else:
                raise AssertionError('未知必须光路未拒绝')
            # 选型不修改源清单
            assert work.get_portfolio(sid) == before and work.get_portfolio(tid) == tie_before
            assert digest(work.get_portfolio(sid)) == digest(before)
            return {'optimum': result['solution'], 'cheaper_rejected': result['cheaper_rejected'],
                    'trap_violations': trap['violations'],
                    'blockers': {'cost': costly['blocker'], 'power': powerless['blocker']},
                    'shared_risk': risk['affected'], 'tie_break': first['solution']['choices'],
                    'portfolio_unchanged': True}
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
