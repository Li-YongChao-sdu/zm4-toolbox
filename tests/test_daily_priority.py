"""我的日常收藏固定优先级回归。"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from my_daily import MyDailyWindow


class DailyPriorityTests(unittest.TestCase):
    def test_festival_buff_after_three_day_benefit(self):
        favorites = [
            '噩梦 / 噩梦副本::开始刷取#0',
            '日常助手 / 联盟Buff::免费领取#0',
            '限时活动 / 节日双倍BUFF::领取今日双倍BUFF#0',
            '日常助手 / 三日福利::领取#0',
            '日常助手2 / 福禄寿190::福星·挑战并结算#0',
        ]
        MyDailyWindow._place_priority_front(favorites)
        self.assertEqual(favorites, [
            '日常助手2 / 福禄寿190::福星·挑战并结算#0',
            '日常助手 / 三日福利::领取#0',
            '限时活动 / 节日双倍BUFF::领取今日双倍BUFF#0',
            '日常助手 / 联盟Buff::免费领取#0',
            '噩梦 / 噩梦副本::开始刷取#0',
        ])

    def test_missing_priority_items_are_skipped(self):
        favorites = ['其他任务A', '限时活动 / 节日双倍BUFF::领取今日双倍BUFF#0', '其他任务B']
        MyDailyWindow._place_priority_front(favorites)
        self.assertEqual(favorites, [
            '限时活动 / 节日双倍BUFF::领取今日双倍BUFF#0', '其他任务A', '其他任务B'])


if __name__ == '__main__':
    unittest.main()
