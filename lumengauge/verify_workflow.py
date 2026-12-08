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
        if workflow == 'confluence':
            # 同配置分端采集：两组各自只持有本端读数，单独封存均无通过
            team_a, team_b = deepcopy(data), deepcopy(data)
            team_a['readings'] = [row for row in data['readings'] if row['endpoint'] == 'a']
            team_b['readings'] = [row for row in data['readings'] if row['endpoint'] == 'b']
            receipt_a = work.issue(work.import_portfolio(team_a)['id'], 120, 10)
            receipt_b = work.issue(work.import_portfolio(team_b)['id'], 120, 10)
            assert receipt_a['body']['report']['counts']['accept'] == 0
            assert receipt_b['body']['report']['counts']['accept'] == 0
            result = work.confluence([receipt_b, receipt_a], 120, 10)
            assert result['state'] == 'merged' and not result['duplicates']
            assert result['report']['counts'] == {'accept': 1, 'review': 0, 'reject': 2}
            north = next(row for row in result['transitions'] if row['channel'] == 'N-17')
            assert north['shift'] == 'completed' and {row['state'] for row in north['before']} == {'review'}
            east = next(row for row in result['transitions'] if row['channel'] == 'E-28')
            assert east['shift'] == 'pending'
            merged = result['receipt']
            assert work.store.get('receipts', merged['digest']) == merged
            # 合流交接件在独立实例复算一致；旧版本单份交接复算行为不变
            other = Workspace(Store(Path(directory) / 'another.sqlite'))
            assert other.verify(merged) == merged
            assert other.verify(receipt_a) == receipt_a
            # 重复一致证据：两端读数在双方交接件中内容相同，合流去重并记录来源
            shared = [row for row in data['readings'] if row['id'] in ('N-a-1', 'N-b-1')]
            team_c, team_d = deepcopy(team_a), deepcopy(team_b)
            team_c['readings'] += deepcopy([row for row in shared if row['endpoint'] == 'b'])
            team_d['readings'] += deepcopy([row for row in shared if row['endpoint'] == 'a'])
            receipt_c = work.issue(work.import_portfolio(team_c)['id'], 120, 10)
            receipt_d = work.issue(work.import_portfolio(team_d)['id'], 120, 10)
            again = work.confluence([receipt_c, receipt_d], 120, 10)
            assert again['state'] == 'merged'
            assert again['portfolio'] == result['portfolio'] and again['report'] == result['report']
            assert sorted(row['id'] for row in again['duplicates']) == ['N-a-1', 'N-b-1']
            assert all(len(row['sources']) == 2 for row in again['duplicates'])
            # 重复读数编号内容不同：列出来源，不靠导入顺序覆盖
            team_e = deepcopy(team_a)
            clash = deepcopy(next(row for row in data['readings'] if row['id'] == 'N-b-1'))
            clash['power'] += 5
            team_e['readings'].append(clash)
            receipt_e = work.issue(work.import_portfolio(team_e)['id'], 120, 10)
            denied = work.confluence([receipt_e, receipt_b], 120, 10)
            assert denied['state'] == 'conflict'
            hit = next(row for row in denied['conflicts'] if row['kind'] == '重复读数编号')
            assert hit['id'] == 'N-b-1' and len(hit['occurrences']) == 2
            assert {row['reading']['power'] for row in hit['occurrences']} == {-80, -75}
            # 同组同刻同端点不同观测：同样列为冲突
            team_f = deepcopy(team_a)
            twin = deepcopy(clash)
            twin['id'] = 'N-b-9'
            team_f['readings'].append(twin)
            receipt_f = work.issue(work.import_portfolio(team_f)['id'], 120, 10)
            denied = work.confluence([receipt_f, receipt_b], 120, 10)
            assert denied['state'] == 'conflict'
            hit = next(row for row in denied['conflicts'] if row['kind'] == '同组同刻同端点')
            assert hit['position'] == {'channel': 'N-17', 'session': 'rack-main', 'revision': 'BN-R3',
                                       'endpoint': 'b', 'tick': 103}
            # 光谱内容不相容：同编号器件损耗谱不同，列出具体字段差异
            drift = deepcopy(team_b)
            next(row for row in drift['segments'] if row['id'] == 'TR')['profiles'][0]['ab'] = [28, 37]
            receipt_g = work.issue(work.import_portfolio(drift)['id'], 120, 10)
            denied = work.confluence([receipt_a, receipt_g], 120, 10)
            assert denied['state'] == 'incompatible'
            diff = next(row for row in denied['differences']
                        if row['kind'] == '器件' and row['id'] == 'TR' and row['field'] == 'profiles')
            assert len(diff['values']) == 2 and {row['source'] for row in diff['values']} == {
                receipt_a['digest'], receipt_g['digest']}
            return {'merged_digest': merged['digest'],
                    'counts': result['report']['counts'],
                    'completed': [row['channel'] for row in result['transitions'] if row['shift'] == 'completed'],
                    'pending': [row['channel'] for row in result['transitions'] if row['shift'] == 'pending'],
                    'duplicates': [row['id'] for row in again['duplicates']],
                    'id_conflict': 'rejected', 'position_conflict': 'rejected',
                    'spectrum_drift': '器件 TR profiles 差异已列出',
                    'legacy_single': 'verified'}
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
