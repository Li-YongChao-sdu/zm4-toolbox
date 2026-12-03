"""Offline replay adapter. Does not log in to or submit battles to 4399."""
import argparse
import base64
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid
import zipfile
from xml.sax.saxutils import escape


def read_json(path):
    path = Path(path)
    if path.stat().st_size > 24 * 1024 * 1024:
        raise ValueError('JSON超过24MB，请选择单局录像。')
    return json.loads(path.read_text(encoding='utf-8-sig'))


def save(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')


def portable_program(folder):
    folder = Path(folder).expanduser().resolve()
    program = folder if (folder / 'apps/native_sampler/engine.py').is_file() else folder / '程序'
    for relative in ('apps/native_sampler/engine.py', 'runtime/python/python.exe', 'config/paths.json'):
        if not (program / relative).is_file():
            raise ValueError('便携版不完整，缺少：' + str(program / relative))
    if read_json(program / 'config/paths.json').get('portable') is not True:
        raise ValueError('请选择完整的诛邪便携版目录。')
    return program


def adapt(data, program, source_hash):
    """Construct target metadata from installed rules, never from an example XLSX."""
    paths = read_json(program / 'config/paths.json')
    cfgfile = program / paths['game_root'] / '程序/server/player_zhuxie_seasons_config.json'
    config_hash = hashlib.sha256(cfgfile.read_bytes()).hexdigest()
    build = {'id': paths['source_build']['id'], 'clientSHA256': paths['source_build']['client_sha256']}
    if data.get('schema') == 'zhuxie-native-entry-v1':
        snapshot = copy.deepcopy(data)
        if snapshot.get('build') != build or snapshot.get('rules', {}).get('configSHA256') != config_hash:
            raise ValueError('原生JSON与便携版版本/配置不一致，请使用对应版本。')
        return snapshot
    report = data.get('report', data)
    if str(report.get('copyId')) != '300109' or report.get('cg') != 'assets/data/cg1_20261019_1.swf':
        raise ValueError('当前旧录像适配仅支持已核对的第四届大鹏九层、cg1_20261019_1；其他版本尚未适配。')
    players = report['sceneInfo']['playerInfos']
    if len(players) != 1 or players[0].get('p2'):
        raise ValueError('当前仅支持单人录像。')
    entry = copy.deepcopy(players[0])
    p = entry['p1']
    # Missing initial HP/MP use their recorded maxima, with this assumption in provenance.
    defaults = [key for key in ('hp', 'mp') if key not in p]
    p.setdefault('hp', p['hpMax'])
    p.setdefault('mp', p['mpMax'])
    p.setdefault('name', entry.get('name', '旧录像'))
    entry.pop('rid', None)
    identity = {key: entry.get(key) for key in ('uid', 'playerId')}
    entry.update(uid=10001, playerId=10001, p2=None)
    frames = report['frames']
    if not frames or len(frames) > 4501:
        raise ValueError('录像帧记录为空或超出上限。')
    events = []
    for frame in frames:
        if type(frame.get('currFrame')) is not int or frame['currFrame'] < 0:
            raise ValueError('录像帧号无效。')
        if not frame.get('playerOper'):
            continue
        groups, objects = {}, []
        for op in frame['playerOper']:
            if op['playerIdIndex'] != 0:
                raise ValueError('录像包含非单人操作。')
            keys = op.get('keys', [])
            if any(type(k) is not int or not 0 <= k <= 999 for k in keys):
                raise ValueError('录像键位无效。')
            groups.setdefault('1', []).extend(keys)
            objects.extend(op.get('objs', []))
        events.append([frame['currFrame'] + 1, groups, objects, []])
    if not events or any(a[0] >= b[0] for a, b in zip(events, events[1:])):
        raise ValueError('录像缺少操作或操作帧不严格递增。')
    stop = max(f['currFrame'] for f in frames) + 1
    if not events[-1][0] <= stop <= 4500:
        raise ValueError('录像结束帧超出引擎上限。')
    cfg = read_json(cfgfile)['seasons']['4']
    words = list(entry['diff'])
    if any(type(w) is not int or str(w) not in cfg['words'] for w in words) or len(set(words)) != len(words):
        raise ValueError('录像词条与目标配置不匹配。')
    seed = report['sceneInfo']['randomSeed']
    validate_seeds([seed])
    swords = [dict(id=int(k), **v) for k, v in p.get('sword', {}).items() if v.get('use') is True]
    if len(swords) > 1:
        raise ValueError('录像有多把出战剑，尚未适配。')
    rules = {key: cfg[key] for key in ('ruleset', 'dungeonId', 'monsterId', 'timeLimitMs')}
    rules.update(season=4, forceRoleDodge=False, forceFuhaiStun=False,
                 allowPets=False, allowMounts=False, allowSwords=True, openingGroup=0,
                 companions={'pet': None, 'mount': None, 'sword': swords[0] if swords else None},
                 diff=words, selectedWords={str(w): cfg['words'][str(w)] for w in words},
                 randomSeed=seed, fixedSeed=seed, configSHA256=config_hash, baseBoss=cfg['baseAttributes'])
    return {'schema': 'zhuxie-native-entry-v1', 'build': build, 'rules': rules,
            'entry': entry, 'stopFrame': stop,
            'preinput': {'enabled': False, 'script': '', 'events': [], 'manual': events},
            'legacySource': {'sha256': source_hash, 'cg': report['cg'], 'sourceIdentity': identity,
                             'runtimeFrameMapping': 'currFrame + 1', 'targetBuild': build,
                             'crossVersion': True, 'strictReplayValidated': False,
                             'initialStateDefaults': defaults,
                             'identityMapping': 'isolated local uid/playerId 10001',
                             'companionPolicy': 'legacy single player: pets/mounts disabled, sword enabled'}}


def validate_seeds(seeds):
    if not 1 <= len(seeds) <= 10 or any(type(s) is not int or not 1 <= s <= 2147483646 for s in seeds):
        raise ValueError('请输入1至10个种子，取值1至2147483646。')
    return seeds


def write_workbook(target, snapshot):
    """Machine transport for the engine's existing checksum-validated importer."""
    raw = json.dumps(snapshot, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode('utf-8')
    chunks = [base64.b64encode(raw[i:i + 9000]).decode('ascii') for i in range(0, len(raw), 9000)]
    if len(chunks) > 98:
        raise ValueError('录像入场数据超出便携版导入上限。')
    pairs = [('sha256', hashlib.sha256(raw).hexdigest())] + [(str(i + 1), c) for i, c in enumerate(chunks)]
    rows = ''.join(f'<row r="{i}"><c r="GF{i}" t="inlineStr"><is><t>{escape(a)}</t></is></c>'
                   f'<c r="GG{i}" t="inlineStr"><is><t>{escape(b)}</t></is></c></row>'
                   for i, (a, b) in enumerate(pairs, 2))
    main = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml', '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="xml" ContentType="application/xml"/><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>')
        z.writestr('_rels/.rels', '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr('xl/workbook.xml', f'<workbook xmlns="{main}" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Replay" sheetId="1" r:id="rId1"/></sheets><definedNames><definedName name="ZM4_REPLAY_ENTRY">Replay!$GF$2:$GG${len(pairs) + 1}</definedName></definedNames></workbook>')
        z.writestr('xl/_rels/workbook.xml.rels', '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>')
        z.writestr('xl/worksheets/sheet1.xml', f'<worksheet xmlns="{main}"><sheetData>{rows}</sheetData></worksheet>')


def run(folder, source, seeds=None, emit=print, stop=None, mode='fast'):
    if mode not in ('normal', 'fast'):
        raise ValueError('运行模式无效。')
    program = portable_program(folder)
    source = Path(source).resolve(strict=True)
    if source.stat().st_size > 24 * 1024 * 1024:
        raise ValueError('JSON超过24MB，请选择单局录像。')
    raw_source = source.read_bytes()
    data = json.loads(raw_source.decode('utf-8-sig'))
    source_hash = hashlib.sha256(raw_source).hexdigest()
    snapshot = adapt(data, program, source_hash)
    seeds = validate_seeds(seeds if seeds is not None else [snapshot['rules']['randomSeed']])
    # Use the portable engine's own results root and native run/check_packet path.
    paths = read_json(program / 'config/paths.json')
    results = (program / paths['results_root']).resolve()
    results.mkdir(parents=True, exist_ok=True)
    summary = {'sourceSHA256': source_hash, 'crossVersion': bool(snapshot.get('legacySource', {}).get('crossVersion')),
               'strictReplayValidated': False, 'results': [], 'requestedSeeds': seeds,
               'note': '仅本地引擎结果；未验证与官方同种子逐帧一致。'}
    session = results / uuid.uuid4().hex
    session.mkdir()
    save(session / 'adapted-entry.json', snapshot)
    summary['directory'] = str(session)
    save(session / 'summary.json', summary)
    # A single batch keeps Flash/Node alive across seeds. Never reuse a battle session.
    if stop is None or not stop.is_set():
        job = results / uuid.uuid4().hex
        job.mkdir()
        workbook = job / 'replay.xlsx'
        write_workbook(workbook, snapshot)
        rules, plan = snapshot['rules'], snapshot['preinput']
        form = {'season': rules['season'], 'opening': rules['openingGroup'], 'words': rules['diff'],
                'cutoff': snapshot['stopFrame'], 'goal': 'win', 'threshold': 4,
                'input': plan['script'] if plan['enabled'] else '', 'workbook': str(workbook),
                'workbook_sha256': hashlib.sha256(workbook.read_bytes()).hexdigest(),
                'fixed_seed': seeds[0], 'toolbox_seeds': seeds}
        save(job / 'config.json', form)
        emit('启动%s模式，共%d个种子，复用本地引擎；停止将在当前局结束后生效。' % (mode, len(seeds)))
        start = time.monotonic()
        env = dict(os.environ, PYTHONIOENCODING='utf-8', PYTHONDONTWRITEBYTECODE='1')
        command = [str(program / 'runtime/python/python.exe'), '-B', str(Path(__file__).with_name('moyuan_native_batch.py')),
                   str(program), str(job), mode]
        with (job / 'engine.log').open('w', encoding='utf-8') as log:
            proc = subprocess.Popen(command, cwd=program, stdin=subprocess.PIPE, stdout=log, stderr=subprocess.STDOUT,
                                    env=env, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            try:
                proc.stdin.write(b'start\n')
                proc.stdin.flush()
                # Redirecting stdout to a file avoids an unbounded blocked readline.
                deadline = start + 600 * len(seeds)
                stop_sent = False
                notified = 0
                ledger = job / 'process-1/samples.jsonl'
                while proc.poll() is None:
                    if stop is not None and stop.is_set() and not stop_sent:
                        try:
                            proc.stdin.write(b'stop\n')
                            proc.stdin.flush()
                        except (BrokenPipeError, OSError):
                            pass
                        stop_sent = True
                    if ledger.is_file():
                        lines = ledger.read_text(encoding='utf-8').splitlines()
                        for line in lines[notified:]:
                            try:
                                item = json.loads(line)
                            except json.JSONDecodeError:
                                break
                            emit('种子 %s：%s，结束帧 %s，击杀帧 %s；本局调度耗时 %.3f 秒，引擎运行 %.3f 秒。' % (
                                item['seed'], '胜利' if item['win'] else '未击杀', item['end_frame'], item.get('kill_frame'),
                                item['trialSeconds'], item['controlWallMs'] / 1000))
                            notified += 1
                    if time.monotonic() >= deadline:
                        break
                    time.sleep(0.15)
                if proc.poll() is None:
                    if os.name == 'nt':
                        subprocess.run(['taskkill', '/PID', str(proc.pid), '/T', '/F'],
                                       stdout=log, stderr=subprocess.STDOUT,
                                       creationflags=subprocess.CREATE_NO_WINDOW, timeout=20)
                    else:
                        proc.kill()
                    proc.wait()
                    raise RuntimeError('批次运行超时，已停止本次进程树；日志：' + str(job / 'engine.log'))
                code = proc.returncode
            finally:
                proc.stdin.close()
        ledger = job / 'process-1/samples.jsonl'
        if code or not ledger.is_file():
            summary['error'] = '引擎执行失败，日志：' + str(job / 'engine.log')
            save(session / 'summary.json', summary)
            raise RuntimeError(summary['error'])
        rows = [json.loads(line) for line in ledger.read_text(encoding='utf-8').splitlines() if line.strip()]
        if [r.get('seed') for r in rows] != seeds[:len(rows)] or len(rows) > len(seeds):
            raise RuntimeError('引擎结果种子顺序与请求不一致：' + str(job))
        if len(rows) != len(seeds) and not stop_sent:
            raise RuntimeError('引擎未返回完整批次结果：' + str(job))
        for row in rows:
            result = {'seed': row['seed'], 'win': row['win'], 'dead': row['dead'], 'endFrame': row['end_frame'],
                      'killFrame': row.get('kill_frame'), 'trialSeconds': row['trialSeconds'],
                      'controlWallMs': row['controlWallMs'], 'job': str(job), 'receipt': row}
            summary['results'].append(result)
        summary.update(mode=mode, wallSeconds=round(time.monotonic() - start, 3), persistentWorker=True)
        summary.update(completed=len(summary['results']), wins=sum(int(r['win']) for r in summary['results']))
        summary['stopped'] = bool(stop is not None and stop.is_set())
        save(session / 'summary.json', summary)
    summary['stopped'] = len(summary['results']) < len(seeds)
    save(session / 'summary.json', summary)
    emit('完成 %d/%d 局，胜利 %d 局。汇总：%s' % (len(summary['results']), len(seeds), summary.get('wins', 0), session / 'summary.json'))
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--portable', required=True)
    parser.add_argument('--json', required=True)
    parser.add_argument('--seeds', help='逗号分隔；留空使用录像原种子')
    parser.add_argument('--mode', choices=['fast', 'normal'], default='fast')
    args = parser.parse_args()
    seeds = [int(s.strip()) for s in args.seeds.split(',')] if args.seeds else None
    run(args.portable, args.json, seeds, mode=args.mode)


if __name__ == '__main__':
    main()
