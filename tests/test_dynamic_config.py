"""旧静态导出改为读取最新配置表后的回归测试。"""
from pathlib import Path
import sys
import unittest
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import activity_config as cfg
import fishing_tasks
import shop_purchase
import side_tasks


class DynamicConfigTests(unittest.TestCase):
    def test_prop_names_include_new_items(self):
        names = cfg.prop_names()
        self.assertEqual(names['102000017'], '空谷枝')
        self.assertEqual(names['103000017'], '碧潮石')
        self.assertEqual(names['104000017'], '幽弦绢')
        self.assertEqual(names['105200007'], '补签卡')
        self.assertEqual(cfg.item_name(102000017), '空谷枝')

    def test_shop_purchase_reads_latest_shop_table(self):
        goods = shop_purchase.load_goods()
        self.assertEqual(len(goods), len(cfg.related_rows('Shop.xml')))
        self.assertIn('3099', goods)
        self.assertEqual(goods['3099']['name'], '补签卡')
        self.assertIn('联盟贡献 10', shop_purchase.price_text(goods['3099']))

    def test_collect_and_tasktype_latest_tables(self):
        collect = cfg.related_rows('Collect.xml')
        by_id = {str(row['id']): row for row in collect}
        self.assertEqual(by_id['46']['name'], '空谷枝')
        self.assertEqual(by_id['47']['name'], '碧潮石')
        self.assertEqual(by_id['48']['name'], '幽弦绢')
        self.assertEqual(len(fishing_tasks.definitions('025___Collect.xml.json')), len(collect))
        tasks = cfg.related_rows('TaskType.xml')
        task_ids = {str(row['id']) for row in tasks}
        self.assertIn('110071', task_ids)
        self.assertIn('10185', task_ids)
        self.assertEqual(len(fishing_tasks.definitions('210___TaskType.xml.json')), len(tasks))
        self.assertEqual(len(cfg.related_rows('LearnSkill.xml')), 54)

    def test_side_tasks_loads_moyin_side_task(self):
        app = SimpleNamespace()
        side_tasks.load_defs(app)
        self.assertIsNone(app._side_task_load_error)
        self.assertEqual(app._side_task_defs[110071]['name'], '魔音幽谷')
        self.assertEqual(app._side_task_defs[110071]['dungeonId'], '66')


if __name__ == '__main__':
    unittest.main()
