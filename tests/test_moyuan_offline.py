"""Adapter regressions without Flash, networking, or personal replay fixtures."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import moyuan_offline as m


class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.program = Path(self.temp.name)
        (self.program / 'config').mkdir()
        self.cfgfile = self.program / 'game/程序/server/player_zhuxie_seasons_config.json'
        self.cfgfile.parent.mkdir(parents=True)
        m.save(self.program / 'config/paths.json', {'game_root': 'game', 'source_build': {'id': 'test', 'client_sha256': 'abc'}})
        m.save(self.cfgfile, {'seasons': {'4': {'ruleset': 'test', 'dungeonId': 300109, 'monsterId': 4279,
               'timeLimitMs': 150000, 'baseAttributes': {'hpMax': 999}, 'words': {'1001': {'id': 1001}}}}})
        self.data = {'report': {'copyId': 300109, 'cg': 'assets/data/cg1_20261019_1.swf',
            'sceneInfo': {'randomSeed': 123, 'playerInfos': [{'uid': 789, 'playerId': 456, 'diff': [1001],
                'p1': {'hpMax': 100, 'mpMax': 50, 'atk': 42, 'equipments': {'special': [215, 216]}}}]},
            'frames': [{'currFrame': 0, 'playerOper': [{'playerIdIndex': 0, 'keys': [89], 'objs': []}]},
                       {'currFrame': 20, 'playerOper': [{'playerIdIndex': 0, 'keys': [85], 'objs': []}]},
                       {'currFrame': 30}]}}

    def adapt(self):
        return m.adapt(self.data, self.program, 'source-sha')

    def test_frame_origin_and_end_marker(self):
        s = self.adapt()
        self.assertEqual([r[0] for r in s['preinput']['manual']], [1, 21])
        self.assertEqual(s['stopFrame'], 31)

    def test_source_is_not_mutated_or_stats_retuned(self):
        before = copy.deepcopy(self.data)
        s = self.adapt()
        self.assertEqual(self.data, before)
        self.assertEqual(s['entry']['p1']['atk'], 42)
        self.assertEqual(s['entry']['p1']['equipments'], before['report']['sceneInfo']['playerInfos'][0]['p1']['equipments'])
        self.assertEqual(s['legacySource']['sourceIdentity'], {'uid': 789, 'playerId': 456})
        self.assertEqual(s['entry']['uid'], 10001)
        self.assertFalse(s['legacySource']['strictReplayValidated'])

    def test_initial_hp_is_preserved_if_recorded(self):
        self.data['report']['sceneInfo']['playerInfos'][0]['p1']['hp'] = 12
        s = self.adapt()
        self.assertEqual(s['entry']['p1']['hp'], 12)
        self.assertNotIn('hp', s['legacySource']['initialStateDefaults'])

    def test_unknown_version_rejected(self):
        self.data['report']['cg'] = 'new-version.swf'
        with self.assertRaises(ValueError): self.adapt()

    def test_second_player_rejected(self):
        self.data['report']['sceneInfo']['playerInfos'][0]['p2'] = {'hpMax': 100}
        with self.assertRaises(ValueError): self.adapt()

    def test_unsorted_operations_rejected(self):
        self.data['report']['frames'][1]['currFrame'] = 0
        with self.assertRaises(ValueError): self.adapt()

    def test_unknown_word_rejected(self):
        self.data['report']['sceneInfo']['playerInfos'][0]['diff'] = [9999]
        with self.assertRaises(ValueError): self.adapt()

    def test_seed_bounds_and_batch_limit(self):
        for seeds in ([], [0], [True], [2147483647], [1] * 11):
            with self.subTest(seeds=seeds), self.assertRaises(ValueError): m.validate_seeds(seeds)
        self.assertEqual(m.validate_seeds([1, 2147483646]), [1, 2147483646])

    def test_native_json_passthrough_and_mismatch(self):
        s = self.adapt()
        self.assertEqual(m.adapt(s, self.program, 'x'), s)
        s['build']['id'] = 'other-version'
        with self.assertRaises(ValueError): m.adapt(s, self.program, 'x')

    def test_workbook_checksum_covers_full_snapshot(self):
        from xml.etree import ElementTree as ET
        import base64
        s = self.adapt()
        path = self.program / 'transport.xlsx'
        m.write_workbook(path, s)
        with zipfile.ZipFile(path) as z:
            root = ET.fromstring(z.read('xl/worksheets/sheet1.xml'))
            ns = {'m': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
            rows = [[t.text for t in row.findall('.//m:t', ns)] for row in root.findall('.//m:row', ns)]
        raw = b''.join(base64.b64decode(row[1], validate=True) for row in rows[1:])
        self.assertEqual(hashlib.sha256(raw).hexdigest(), rows[0][1])
        self.assertEqual(json.loads(raw), s)


if __name__ == '__main__':
    unittest.main()
