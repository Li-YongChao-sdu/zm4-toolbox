import sys
from pathlib import Path
from types import SimpleNamespace
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import my_daily as daily

FISH='page:限时活动/深海垂钓|领取已完成任务及进度鱼钩'
CLAIM='page:日常任务|一键领取已完成任务'
LIVE='page:日常助手|领取活跃度奖励'

class RewardOrder(unittest.TestCase):
    def order(self, keys):
        return daily.MyDailyWindow._place_claim_after_dungeons(keys)
    def test_fishing_first_is_moved_after_all_work(self):
        self.assertEqual(self.order([FISH,'主题','悬赏','采集','宠物','竞技场']),['主题','悬赏','采集','宠物','竞技场',FISH])
    def test_all_tail_rewards_preserve_existing_claim_and_liveness_policy(self):
        self.assertEqual(self.order([LIVE,FISH,'A',CLAIM,'B']),['A','B',FISH,CLAIM,LIVE])
    def test_fishing_without_generic_claim_still_precedes_liveness(self):
        self.assertEqual(self.order([LIVE,'A',FISH,'B']),['A','B',FISH,LIVE])
    def test_no_fishing_keeps_old_policy(self):
        self.assertEqual(self.order([CLAIM,'A',LIVE,'B']),['A','B',CLAIM,LIVE])
    def test_no_rewards_leaves_user_order(self):
        self.assertEqual(self.order(['B','A','C']),['B','A','C'])
    def test_single_reward_remains_single(self):
        self.assertEqual(self.order([FISH]),[FISH])
    def test_idempotent_normalization(self):
        items=[FISH,'A',LIVE,CLAIM,'B']
        self.order(items); once=list(items); self.order(items)
        self.assertEqual(items,once)
    def test_same_label_elsewhere_not_moved(self):
        other='page:其他|领取已完成任务及进度鱼钩'
        self.assertEqual(self.order([other,'A']),[other,'A'])
    def test_manual_and_scheduled_execution_normalize_before_dispatch(self):
        for scheduled in (False,True):
            calls=[]
            window=daily.MyDailyWindow.__new__(daily.MyDailyWindow)
            window.refresh_catalog=lambda:None
            window.entries={key:SimpleNamespace(queue_item=key) for key in [FISH,'A',LIVE,'B',CLAIM]}
            window.app=SimpleNamespace(_start_quick_queue=lambda items,source:calls.append(items) or True)
            window.execute([LIVE,FISH,'A','B',CLAIM],quit_after=scheduled)
            self.assertEqual(calls,[['A','B',FISH,CLAIM,LIVE]])
            if scheduled:self.assertTrue(window.app._quick_quit_after)

if __name__=='__main__':unittest.main()
