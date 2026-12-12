import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import unittest
from unittest.mock import patch
from fishing_tasks import TaskRun,Unavailable
class Tests(unittest.TestCase):
    def setUp(self):
        fixture=patch('fishing_tasks.definitions',return_value=[{'id':'43','collectPower':'10'}])
        fixture.start();self.addCleanup(fixture.stop)
    def make(self,initial=None,changed=None,final_status=1,power=100):
        slots={'0':{'id':43,'num':1,'endTime':181000}}
        def state(items):return {'code':200,'serverTime':1000,'collectInfo':{'slots':items}}
        replies=[state(initial or {}),state(slots),state(changed if changed is not None else slots),{'code':200,'needGem':0,'isSubGem':0},state({})]
        run=TaskRun(None,{}, {},False,lambda _:None)
        run.scene={'curRecord':{'collectPower':power,'itemsBag':{'itemCount':10,'items':[]}}}
        run.entry={};run.calls=[]
        def request(route,payload,**kw):run.calls.append((route,payload));return replies.pop(0)
        def refresh():run.entry={'activityTask':{'9003':{'status':final_status}}}
        run.request=request;run.refresh=refresh
        return run
    def test_empty_collection_started_and_stopped_without_waiting(self):
        run=self.make()
        with patch('fishing_tasks.time.sleep') as sleep:run.collect()
        self.assertEqual(run.calls[1][1],{'id':43,'num':1,'index':1})
        self.assertEqual(run.calls[3][1],{'type':0,'isSubGem':0,'index':'0','num':1})
        sleep.assert_not_called()
    def test_existing_unfinished_collection_not_cancelled_or_waited(self):
        run=self.make(initial={'0':{'id':26,'num':60,'endTime':999999}})
        with self.assertRaises(Unavailable):run.collect()
        self.assertEqual(len(run.calls),1)
    def test_changed_or_multiple_slots_not_cancelled(self):
        for slots in ({'1':{'id':43,'num':1,'endTime':181000}},
                      {'0':{'id':26,'num':60,'endTime':181000}},
                      {'0':{'id':43,'num':1,'endTime':190000}}):
            run=self.make(changed=slots)
            with self.assertRaises(RuntimeError):run.collect()
            self.assertFalse(any(r.endswith('endCollectData') for r,p in run.calls))
    def test_insufficient_power_does_not_start(self):
        run=self.make(power=0)
        with self.assertRaises(Unavailable):run.collect()
        self.assertEqual(len(run.calls),1)
    def test_server_task_not_completed_does_not_repeat(self):
        run=self.make(final_status=0)
        with self.assertRaises(Unavailable):run.collect()
        self.assertEqual(sum(r.endswith('endCollectData') for r,p in run.calls),1)
    def test_ready_existing_task_uses_existing_claim_repeat(self):
        run=self.make(initial={'0':{'id':26,'num':60,'endTime':100}})
        with patch('material_collect.claim_and_repeat') as claim:run.collect()
        claim.assert_called_once()
        self.assertEqual(len(run.calls),1)

if __name__=='__main__':unittest.main()
