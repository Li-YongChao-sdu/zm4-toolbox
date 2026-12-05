"""Verify the table updates used by Moyuan rewards and league garden cooldowns."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]/'app/src/main/python'
sys.path.insert(0, str(ROOT/'mobile/bridge'))
import fake_tk


class TreeviewSetTests(unittest.TestCase):
    def make_tree(self, **kwargs):
        tree = fake_tk.Treeview(columns=('score', 'items', 'status'), **kwargs)
        tree.insert('', 'end', iid='reward', values=(8000, '奖励物品', '未读取'), tags=('reward',))
        return tree

    def test_reward_status_update_preserves_score_items_and_tags(self):
        tree = self.make_tree()
        tree.set('reward', 'status', '可领取')
        self.assertEqual(tree.item('reward', 'values'), (8000, '奖励物品', '可领取'))
        self.assertEqual(tree.item('reward', 'tags'), ('reward',))
        self.assertEqual(tree.set('reward', 'status'), '可领取')

    def test_data_column_indexes_start_at_zero(self):
        tree = self.make_tree()
        tree.set('reward', 0, 9000)
        tree.set('reward', '1', '新物品')
        self.assertEqual(tree.set('reward', 'score'), 9000)
        self.assertEqual(tree.set('reward', 1), '新物品')
        self.assertEqual(tree.set('reward', 'status'), '未读取')

    def test_hash_columns_use_one_based_display_positions(self):
        tree = self.make_tree()
        tree.set('reward', '#3', '已领取')
        self.assertEqual(tree.set('reward', '#1'), 8000)
        self.assertEqual(tree.set('reward', '#3'), '已领取')

    def test_reordered_display_column_keeps_underlying_data_order(self):
        tree = self.make_tree(displaycolumns=('status', 'score'))
        tree.set('reward', '#1', '已领取')
        self.assertEqual(tree.set('reward', '#2'), 8000)
        self.assertEqual(tree.item('reward', 'values'), (8000, '奖励物品', '已领取'))

    def test_short_rows_are_padded_and_all_columns_can_be_queried(self):
        tree = fake_tk.Treeview(columns=('item', 'cd', 'status'))
        tree.insert('', 'end', iid='garden', values=('灵芝',))
        self.assertEqual(tree.set('garden', 'cd'), '')
        tree.set('garden', 'status', '待刷新确认')
        self.assertEqual(tree.set('garden'), {'item': '灵芝', 'cd': '', 'status': '待刷新确认'})
        tree.set('garden', 'cd', '')
        self.assertEqual(tree.item('garden', 'values'), ('灵芝', '', '待刷新确认'))

    def test_stale_rows_and_invalid_columns_are_compatible_noops(self):
        tree = self.make_tree()
        before = tree.item('reward')
        self.assertEqual(tree.set('missing'), {})
        self.assertEqual(tree.set('missing', 'status'), '')
        tree.set('missing', 'status', '已领取')
        for column in ('unknown', '#0', '#4', -1, 3):
            self.assertEqual(tree.set('reward', column), '')
            tree.set('reward', column, 'invalid')
        self.assertEqual(tree.item('reward'), before)
        self.assertFalse(tree.exists('missing'))

    def test_select_all_accepts_get_children_tuple_and_replaces_selection(self):
        tree=self.make_tree()
        tree.insert('', 'end', iid='other', values=(100,'另一物品','未读取'))
        tree.selection_set(tree.get_children())
        self.assertEqual(set(tree.selection()),{'reward','other'})
        tree.selection_set('reward')
        self.assertEqual(tree.selection(),('reward',))
        tree.selection_set([])
        self.assertEqual(tree.selection(),())

    def test_selection_add_remove_toggle_support_lists_and_multiple_iids(self):
        tree=self.make_tree()
        tree.insert('', 'end', iid='other', values=(100,'另一物品','未读取'))
        tree.insert('', 'end', iid='iid with spaces', values=(200,'带空格标识','未读取'))
        tree.selection_add('reward','other')
        tree.selection_add(['iid with spaces','missing'])
        self.assertEqual(set(tree.selection()),{'reward','other','iid with spaces'})
        tree.selection_remove(('reward','other'))
        self.assertEqual(tree.selection(),('iid with spaces',))
        tree.selection_toggle(['reward','iid with spaces','missing'])
        self.assertEqual(tree.selection(),('reward',))
        tree.selection_toggle('reward','other')
        self.assertEqual(tree.selection(),('other',))

    def test_invalid_ids_never_enter_selection_and_list_changes_fire_binding(self):
        tree=self.make_tree()
        changed=[]
        tree.bind('<<TreeviewSelect>>',lambda event:changed.append(event.widget.selection()))
        tree.selection_set(['reward','missing'])
        self.assertEqual(changed[-1],('reward',))
        tree.selection_add('missing')
        tree.selection_toggle(('missing',))
        self.assertEqual(tree.selection(),('reward',))


if __name__ == '__main__':
    unittest.main()
