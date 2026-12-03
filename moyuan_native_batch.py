"""Run checked native trials in one persistent portable worker."""
import json
from pathlib import Path
import re
import sys
import time


def main(program, directory, mode):
    sys.dont_write_bytecode = True
    # Embedded Python's ._pth may omit the script directory.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    sys.path.insert(0, str(Path(program) / 'apps/native_sampler'))
    import engine as e
    from moyuan_offline import validate_seeds
    job = Path(directory).resolve(strict=True)
    if job.parent != e.BATCHES.resolve() or not re.fullmatch(r'[0-9a-f]{32}', job.name):
        raise ValueError('批次目录无效。')
    if mode not in ('normal', 'fast'):
        raise ValueError('运行模式无效。')
    commands = e.Commands()
    stats = {'total': 0, 'success': 0}
    if not commands.ready(stats):
        return
    form, cfg = e.validate_config(job)
    seeds = validate_seeds(form['toolbox_seeds'])
    profile = e.prepare_batch(job, form, cfg)
    if form.get('attributes'):
        raise ValueError('该入口不支持覆盖原始角色属性。')
    e.prepare_base()
    events = [row for row in e.node(e.HERE / 'compile.js', e.BASE / '程序/server', job / 'config.json')
              if row[0] <= form['cutoff']]
    case = {'runtime': e.BASE.relative_to(e.ROOT).as_posix(), 'role': profile['role'], 'boss': profile['boss'],
            'slot': profile['slot'], 'season': form['season'], 'client_sha256': e.PROBE_SHA,
            'share_assets': True, 'balanced_node': True}
    output = job / 'process-1'
    output.mkdir()
    # Keep the original Sampler's complete native-entry/input/seed/result checks.
    with e.worker_number() as number, e.Sampler(number, case, output, form, profile) as worker:
        e.verify_muted(worker)
        with (output / 'samples.jsonl').open('x', encoding='utf-8') as ledger:
            for seed in seeds:
                if not commands.ready(stats):
                    break
                start = time.monotonic()
                packet, control, path = worker.trial(events, seed, mode=mode)
                if worker.expected is None:
                    worker.expected = e.stable_configuration(packet)
                    e.save(output / '原生入场核对.json', {
                        'mode': mode, 'configuration': worker.expected,
                        'entry': packet['context']['entry'],
                        'rules': {k: v for k, v in packet['context']['rules'].items() if k != 'randomSeed'}})
                receipt = {'seed': control['initialRandomState'], 'success': control['win'],
                           'win': control['win'], 'dead': control['playerDead'],
                           'end_frame': control['frame'], 'kill_frame': control.get('killFrame'),
                           'native_session': packet['calculation']['sessionKey'],
                           'first_record': path.relative_to(output).as_posix(), 'mode': mode,
                           'configuration': worker.expected, 'natural': False,
                           'trialSeconds': round(time.monotonic() - start, 3),
                           'controlWallMs': control['wallMs'], 'computeMs': control['computeMs']}
                e.save(path.with_suffix('.control.json'), control)
                ledger.write(json.dumps(receipt, ensure_ascii=False, allow_nan=False) + '\n')
                ledger.flush()
                stats['total'] += 1
                stats['success'] += int(control['win'])
                e.emit(type='sample', **receipt)
                e.clear_bridge(worker)
        e.verify_muted(worker)
    e.emit(type='state', status='complete' if stats['total'] == len(seeds) else 'stopped', **stats)


if __name__ == '__main__':
    main(*sys.argv[1:])
