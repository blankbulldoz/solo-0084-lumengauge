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
        def evidence(channel='N-17', tick=180, skew=30, freshness=60, max_error=5):
            return work.inspect(identity, channel, tick, skew,
                                {'mode': 'evidence', 'freshness': freshness, 'max_error': max_error})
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
        if workflow == 'evidence':
            # 默认时间优先保持稳定：含错误波长的新组仍被选中，仅产生待核实证据
            timed = work.inspect(identity, 'N-17', 180, 30)
            assert timed['mode'] == 'time' and timed['pair']['session'] == 'rack-fix'
            assert timed['pair'].get('candidates') is None
            assert timed['evidence']['state'] == 'incomplete'
            assert timed['qualification']['state'] == 'review'
            # 证据优先：跳过含错误波长的最新组，回退到双端波长正确、误差合格且
            # 仍在新鲜期内的较早完整组；不与更晚的单端不同组读数拼对
            picked = evidence()
            assert picked['pair']['state'] == 'paired' and picked['pair']['session'] == 'rack-late'
            assert picked['evidence']['state'] == 'consistent'
            assert picked['qualification']['state'] == 'accept'
            fix = next(item for item in picked['pair']['candidates'] if item['session'] == 'rack-fix')
            assert not fix['eligible'] and fix['reasons']['b'] == ['wrong_wave']
            solo = next(row for row in picked['pair']['observations'] if row['id'] == 'N-a-solo')
            assert solo['valid'] and solo['session_reason'] == 'single_end' and not solo['usable']
            # 候选只来自完整组，单端组 rack-solo 永远不会与其他组拼成配对
            assert {item['session'] for item in picked['pair']['candidates']} == {
                'rack-main', 'rack-late', 'rack-fix'}
            # 新鲜期收严：旧合格组也超期，没有任何合格完整配对，保持待复核并列出落选理由
            stale = evidence(freshness=30)
            assert stale['pair']['state'] == 'unpaired'
            assert stale['qualification']['state'] == 'review'
            late_a = next(row for row in stale['pair']['observations'] if row['id'] == 'N-a-2')
            assert late_a['reasons'] == ['stale'] and not late_a['valid']
            # 误差界收严：仪表误差 3 超过界值 2，全部只能作为参考观测
            tight_error = evidence(max_error=2)
            assert tight_error['pair']['state'] == 'unpaired'
            assert all('error_over' in row['reasons'] for row in tight_error['pair']['observations'])
            # 同模式下清单汇总与单光路复核结论一致
            summary = work.summary(identity, 180, 30,
                                   {'mode': 'evidence', 'freshness': 60, 'max_error': 5})
            north = next(row for row in summary['results'] if row['channel'] == 'N-17')
            assert north['pair']['session'] == 'rack-late' and north['qualification']['state'] == 'accept'
            # 证据优先参数进入 v2 交接件，且可独立复算
            record = work.issue(identity, 180, 30, {'mode': 'evidence', 'freshness': 60, 'max_error': 5})
            assert record['body']['version'] == 2
            other = Workspace(Store(Path(directory) / 'evidence.sqlite'))
            assert other.verify(record) == record
            return {'mode': picked['mode'], 'selected': picked['pair']['session'],
                    'excluded_fix': fix['reasons'], 'stale_pair': stale['pair']['state'],
                    'counts': summary['counts'], 'receipt': record['digest']}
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
