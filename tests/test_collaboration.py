import sys,threading,time,tempfile,unittest,json
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]/'app/src/main/python'
sys.path[:0]=[str(ROOT),str(ROOT/'mobile/server'),str(ROOT/'mobile/bridge')]
from zm4_collaboration import Captcha,DailyPlan

class Tests(unittest.TestCase):
    def setUp(self):
        p=Path(__file__).parent/'runtime';p.mkdir(exist_ok=True);self.folder=Path(tempfile.mkdtemp(dir=p))
    def test_plan_round_trip_and_liveness_last(self):
        plan=DailyPlan(self.folder);allowed={'mail.claim','liveness.claim'}
        steps=plan.save([{'id':'liveness.claim','params':{}},{'id':'mail.claim','params':{}}],allowed)
        self.assertEqual([r['id'] for r in steps],['mail.claim','liveness.claim']);self.assertEqual(DailyPlan(self.folder).load(allowed),steps)
    def test_plan_rejects_unknown_duplicate_and_credentials_fields(self):
        plan=DailyPlan(self.folder)
        for steps in ([{'id':'bad','params':{}}],[{'id':'a','params':{}},{'id':'a','params':{}}],[{'id':'a','params':{},'password':'secret'}]):
            with self.assertRaises(ValueError):plan.save(steps,{'a'})
        with self.assertRaises(ValueError):plan.save([{'id':'a','params':{'password':'secret'}}],{'a'})
    def test_shop_zero_default_is_valid(self):
        plan=DailyPlan(self.folder)
        self.assertEqual(plan.save([{'id':'secret.shop','params':{'limit':0}}],{'secret.shop'})[0]['params']['limit'],0)
        with self.assertRaises(ValueError):plan.save([{'id':[],'params':{}}],{'secret.shop'})
    def test_captcha_refresh_stale_id_answer_and_cleanup(self):
        broker=Captcha();stop=threading.Event();answers=[]
        worker=threading.Thread(target=lambda:answers.append(broker.prompt({},lambda:b'image',stop)));worker.start()
        deadline=time.monotonic()+2
        while not broker.public() and time.monotonic()<deadline:time.sleep(.01)
        first=broker.public()['id'];self.assertTrue(broker.answer(first,'__REFRESH__'))
        deadline=time.monotonic()+2
        while (not broker.public() or broker.public()['id']==first) and time.monotonic()<deadline:time.sleep(.01)
        second=broker.public()['id'];self.assertNotEqual(first,second);self.assertFalse(broker.answer(first,'old'))
        self.assertTrue(broker.answer(second,'1234'));worker.join(2);self.assertEqual(answers,['1234']);self.assertIsNone(broker.public())
    def test_captcha_stop_cancels(self):
        broker=Captcha();stop=threading.Event();values=[]
        worker=threading.Thread(target=lambda:values.append(broker.prompt({},lambda:b'image',stop)));worker.start();stop.set();worker.join(2)
        self.assertEqual(values,[None]);self.assertIsNone(broker.public())
    def test_session_password_passes_prompt(self):
        import zm4_session,ptlogin_login
        session=zm4_session.MobileSession();callback=lambda v,l:'1234'
        with patch.object(ptlogin_login,'login_by_password',return_value={'ok':True,'uid':'123','cookies':{}}) as login,patch.object(session,'_finish_login',return_value={}) as finish:
            session.login_password('example','example-pass','',lambda *a:None,threading.Event(),captcha_prompt=callback)
        self.assertIs(login.call_args.kwargs['captcha_prompt'],callback);finish.assert_called_once()
    def test_cancel_does_not_fall_back_to_cookie(self):
        import zm4_session,ptlogin_login
        session=zm4_session.MobileSession()
        with patch.object(ptlogin_login,'login_by_password',return_value={'ok':False,'status':'cancelled'}),patch.object(zm4_session.ZM4Client,'from_cookie_string') as fallback:
            with self.assertRaises(zm4_session.LoginCancelled):session.login_password('example','p','cookie',lambda *a:None,threading.Event(),captcha_prompt=lambda *a:None)
        fallback.assert_not_called()
    def test_login_image_and_post_use_one_http_session(self):
        import ptlogin_login as login
        from types import SimpleNamespace
        from unittest.mock import Mock
        http=Mock();http.headers={};http.cookies=[SimpleNamespace(name=k,value=v) for k,v in {'USESSIONID':'s','Uauth':'u','Pauth':'123|example','Xauth':'x','Puser':'example'}.items()]
        http.get.return_value.content=b'PNG';http.post.return_value.text='ok'
        def prompt(v,loader):self.assertEqual(loader(),b'PNG');return '1234'
        verification={'need':True,'message':'captcha','session_id':'challenge','img_url':'https://ptlogin.4399.com/image'}
        with patch('requests.Session',return_value=http),patch.object(login,'check_verify',return_value=verification):
            result=login.login_by_password('example','p',verbose=False,captcha_prompt=prompt)
        self.assertTrue(result['ok']);self.assertEqual(http.post.call_args.kwargs['data']['captcha'],'1234');http.get.assert_called_once();http.close.assert_called_once()
    def test_server_plan_binds_slot_and_stops_on_failure(self):
        import zm4_server
        app=zm4_server.MobileApp(demo=True,data_dir=self.folder)
        app.session.client=type('Client',(),{'uid':'123'})();app.session.slot=1
        calls=[]
        def run(row,stop):calls.append(row['id']);raise RuntimeError('failed')
        with patch.object(app,'run',side_effect=run):
            with self.assertRaises(RuntimeError):app.run_plan([{'id':'mail.claim','params':{}},{'id':'liveness.claim','params':{}}],threading.Event())
        self.assertEqual(calls,['mail.claim'])
    def test_plan_detects_slot_change_before_next_step(self):
        import zm4_server
        app=zm4_server.MobileApp(demo=True,data_dir=self.folder)
        app.session.client=type('Client',(),{'uid':'123'})();app.session.slot=1
        calls=[]
        def run(row,stop):calls.append(row['id']);app.session.slot=2
        with patch.object(app,'run',side_effect=run):
            with self.assertRaisesRegex(RuntimeError,'存档已变化'):app.run_plan([{'id':'mail.claim','params':{}},{'id':'liveness.claim','params':{}}],threading.Event())
        self.assertEqual(calls,['mail.claim'])
    def test_stop_api_preserves_active_connection_and_blocks_slot_change(self):
        import zm4_server,urllib.request,urllib.error
        from unittest.mock import Mock
        app=zm4_server.MobileApp(demo=True,data_dir=self.folder)
        app.bridge.close_pooled_session=Mock()
        release=threading.Event();app.runner.start('offline',lambda stop:release.wait())
        class Handler(zm4_server.Handler):
            def log_message(self,*a):pass
        Handler.app=app
        httpd=zm4_server.MobileHTTPServer(('127.0.0.1',0),Handler)
        server=threading.Thread(target=httpd.serve_forever,daemon=True);server.start()
        def post(path,data):
            request=urllib.request.Request('http://127.0.0.1:%s%s'%(httpd.server_address[1],path),data=json.dumps(data).encode(),headers={'Content-Type':'application/json'})
            try:
                with urllib.request.urlopen(request,timeout=2) as response:return response.status,json.loads(response.read())
            except urllib.error.HTTPError as error:return error.code,json.loads(error.read())
        try:
            self.assertEqual(post('/api/slot',{'index':0})[0],409)
            self.assertEqual(post('/api/daily/save',{'steps':[]})[0],409)
            code,data=post('/api/stop',{})
            self.assertEqual(code,200);self.assertTrue(data['stopped']);self.assertTrue(app.runner.busy)
            app.bridge.close_pooled_session.assert_not_called()
            release.set();app.runner._thread.join(2)
            self.assertFalse(app.runner.busy)
            self.assertEqual(post('/api/daily/save',{'steps':[{'id':'unknown','params':{}}]})[0],400)
        finally:
            release.set();app.runner._thread.join(3);httpd.shutdown();httpd.server_close();server.join(2)
    def test_stop_keeps_waiting_until_old_worker_finishes(self):
        import zm4_bridge
        bridge=zm4_bridge.Bridge();bridge.app=type('App',(),{})();bridge.app.stop_event=threading.Event();bridge._last_activity=time.monotonic()-10
        release=threading.Event();old=threading.Thread(target=release.wait);old.start()
        bridge._worker_threads=lambda:[old] if old.is_alive() else []
        stop=threading.Event();stop.set();waiter=threading.Thread(target=bridge._drain_until_idle,args=(stop,))
        with patch.object(zm4_bridge,'IDLE_AFTER',.05):
            waiter.start();time.sleep(.15)
            try:
                self.assertTrue(waiter.is_alive());self.assertTrue(bridge.app.stop_event.is_set())
            finally:
                release.set();old.join(2);waiter.join(2)
        self.assertFalse(waiter.is_alive())

if __name__=='__main__':unittest.main()
