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
INFER_DEMO = Path(__file__).resolve().parents[1] / 'examples' / 'inference-demo.json'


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
        if workflow == 'infer':
            # 1) 内置批次：TR 为北站 N-17 与西站 W-04 的共用无源段。
            overlap = work.infer(identity, 'TR', 1310, 'ab', 120, 10)
            assert overlap['overall'] == 'feasible' and overlap['common_interval'] == [19, 53]
            inferred = {e['channel']: e for e in overlap['evidences']}
            assert inferred['N-17']['status'] == 'usable' and inferred['N-17']['constraint'] == [19, 53]
            assert inferred['W-04']['status'] == 'usable' and inferred['W-04']['constraint'] == [19, 72]
            assert overlap['declared_interval'] == [28, 36]
            # 反向独立处理：1490 nm ba 使用甲端读数与 ba 损耗谱。
            reverse = work.infer(identity, 'TR', 1490, 'ba', 120, 10)
            assert reverse['overall'] == 'feasible' and reverse['common_interval'] == [14, 48]
            assert {e['channel']: e['constraint'] for e in reverse['evidences']
                    if e['status'] == 'usable'} == {'N-17': [14, 48], 'W-04': [2, 48]}
            # 反推是只读分析：前后验收汇总与持久化清单完全不变。
            before_summary = work.summary(identity, 120, 10)
            work.infer(identity, 'TR', 1310, 'ab', 120, 10)
            assert work.summary(identity, 120, 10) == before_summary
            assert work.get_portfolio(identity) == imported['portfolio']
            # 2) 互斥约束：改写两条光路的接收读数，使各自非负区间不相交。
            clash_data = deepcopy(data)
            next(r for r in clash_data['readings'] if r['id'] == 'N-b-1')['power'] = -122
            next(r for r in clash_data['readings'] if r['id'] == 'W-b-1')['power'] = -150
            clash_id = work.import_portfolio(clash_data)['id']
            clash = work.infer(clash_id, 'TR', 1310, 'ab', 120, 10)
            assert clash['overall'] == 'conflict' and clash['common_interval'] is None
            clash_constraints = {e['channel']: e['constraint'] for e in clash['evidences']
                                 if e['status'] == 'usable'}
            assert clash_constraints == {'N-17': [61, 95], 'W-04': [1, 54]}
            assert clash['conflict']['gap'] == 7
            assert [(p['a'], p['b']) for p in clash['conflict']['pairs']] == [('N-17', 'W-04')]
            # 3) 缺数据：其余段 N-end 去掉 1310 谱，北路证据必须显式排除，西路仍可用（单一证据）。
            missing_data = deepcopy(data)
            next(s for s in missing_data['segments'] if s['id'] == 'N-end')['profiles'] = [
                p for p in next(s for s in missing_data['segments'] if s['id'] == 'N-end')['profiles']
                if p['nm'] != 1310]
            missing_id = work.import_portfolio(missing_data)['id']
            missing = work.infer(missing_id, 'TR', 1310, 'ab', 120, 10)
            north = next(e for e in missing['evidences'] if e['channel'] == 'N-17')
            west = next(e for e in missing['evidences'] if e['channel'] == 'W-04')
            assert north['status'] == 'excluded' and north['reason_codes'] == ['missing_profile']
            assert north['missing_segments'] == ['N-end'] and north['constraint'] is None
            assert west['status'] == 'usable' and west['constraint'] == [19, 72]
            assert missing['overall'] == 'single' and missing['common_interval'] == [19, 72]
            # 读数波长不对：该条证据无法参与。
            wave_data = deepcopy(data)
            next(r for r in wave_data['readings'] if r['id'] == 'N-b-1')['nm'] = 1550
            wave_id = work.import_portfolio(wave_data)['id']
            wave = work.infer(wave_id, 'TR', 1310, 'ab', 120, 10)
            wave_north = next(e for e in wave['evidences'] if e['channel'] == 'N-17')
            assert wave_north['status'] == 'excluded' and wave_north['reason_codes'] == ['reading_wave']
            assert wave['overall'] == 'single'
            # 观测截止收紧到没有任何读数：完全没有证据。
            empty = work.infer(identity, 'TR', 1310, 'ab', 0, 10)
            assert empty['overall'] == 'no_evidence'
            assert all(e['status'] == 'excluded' and 'no_pair' in e['reason_codes']
                       for e in empty['evidences'])
            # 器件未被任何光路引用。
            ghost_data = deepcopy(data)
            ghost_data['segments'].append({'id': 'GHOST', 'label': '未引用器件',
                                           'profiles': [{'nm': 1310, 'ab': [1, 2], 'ba': [1, 2]}]})
            ghost_id = work.import_portfolio(ghost_data)['id']
            ghost = work.infer(ghost_id, 'GHOST', 1310, 'ab', 120, 10)
            assert ghost['overall'] == 'no_reference' and ghost['evidences'] == []
            # 4) 专用演示批次：页面三个预设场景的同一套后端结论。
            demo = json.loads(INFER_DEMO.read_text(encoding='utf-8'))
            demo_id = work.import_portfolio(demo)['id']
            demo_overlap = work.infer(demo_id, 'TR', 1310, 'ab', 130, 10)
            demo_conflict = work.infer(demo_id, 'TR', 1310, 'ab', 260, 10)
            demo_missing = work.infer(demo_id, 'TR', 1550, 'ab', 400, 10)
            assert demo_overlap['overall'] == 'feasible' and demo_overlap['common_interval'] == [20, 49]
            assert demo_conflict['overall'] == 'conflict' and demo_conflict['conflict']['gap'] == 7
            assert demo_missing['overall'] == 'no_evidence'
            codes = {(e['channel'], e['reason_codes'][0] if e['reason_codes'] else None)
                     for e in demo_missing['evidences']}
            assert ('M-02', 'reading_wave') in codes and ('S-03', 'missing_profile') in codes
            assert sum(1 for e in demo_missing['evidences'] if 'tx_wavelength' in e['reason_codes']) == 2
            return {
                'commission_overlap': {'common': overlap['common_interval'], 'declared': overlap['declared_interval']},
                'commission_reverse': reverse['common_interval'],
                'conflict': {'constraints': clash_constraints, 'gap': clash['conflict']['gap']},
                'missing_profile': {'north': north['reason_codes'], 'overall': missing['overall']},
                'wrong_wave': wave_north['reason_codes'],
                'no_evidence_cutoff': empty['overall'], 'no_reference': ghost['overall'],
                'demo_presets': {'overlap': demo_overlap['common_interval'],
                                 'conflict_gap': demo_conflict['conflict']['gap'],
                                 'missing': demo_missing['overall']},
                'acceptance_untouched': before_summary['counts'],
            }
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
    workflow = 'infer' if args.workflow == 'inference' else args.workflow
    print(json.dumps(verify(workflow), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
