import sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]/'app/src/main/python'
sys.path[:0]=[str(ROOT),str(ROOT/'mobile/bridge')]
from zm4_bridge import Bridge,_has_failure_signal

class FeedbackTests(unittest.TestCase):
    def test_zero_failure_summaries(self):
        for line in ('完成! 成功1, 失败0','流程结束：领奖回包成功1次，失败或待核实0次。'):
            self.assertFalse(_has_failure_signal(line))
    def test_real_failures_are_kept(self):
        for line in ('成功1，失败2','成功0，失败10','成功1，失败0\n请求异常','请求失败：0','错误回包'):
            self.assertTrue(_has_failure_signal(line))
    def test_error_level_is_kept_without_keyword(self):
        bridge=Bridge(lambda *a:None);bridge._run_messages=[]
        bridge._capture_log('请求超时','error')
        self.assertEqual(len(bridge._run_messages),1)
