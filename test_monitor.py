import unittest
from unittest.mock import patch
import monitor
class Tests(unittest.TestCase):
    def test_audit(self):
        for score,value,expected in [(0,'403','HTTP 403'),(0,'500','HTTP 500'),(1,None,'PASS'),(None,None,'UNKNOWN: audit unavailable')]:
            self.assertEqual(monitor.parse({'lighthouseResult':{'audits':{'http-status-code':{'score':score,'displayValue':value}}}}),expected)
    def test_runtime(self):
        self.assertEqual(monitor.parse({'lighthouseResult':{'runtimeError':{'code':'FAILED'}}}),'UNKNOWN: runtime error')
    @patch.dict('os.environ',{'ALERT_ON_ERROR':'true','ALERT_ON_RECOVERY':'true','ALERT_ON_SYSTEM_ERROR':'true','SUPPRESS_DUPLICATE_ALERTS':'true'})
    def test_alert(self):
        self.assertTrue(monitor.should_alert('PASS','HTTP 403'))
        self.assertFalse(monitor.should_alert('HTTP 403','HTTP 403'))
        self.assertTrue(monitor.should_alert('HTTP 403','PASS'))
        self.assertFalse(monitor.should_alert(None,'PASS'))
    @patch.dict('os.environ',{'ENABLE_GROUP_NOTIFICATION':'true','ENABLE_PERSONAL_NOTIFICATION':'true','FONNTE_GROUP_TARGETS':'123@g.us','FONNTE_PERSONAL_TARGETS':'628123,628456'})
    def test_targets(self):
        self.assertEqual(len(monitor.targets()),3)

class MessageTests(unittest.TestCase):
    @patch.dict('os.environ', {'NOTIFICATION_TITLE':'Test Monitor','MAX_RETRIES':'2'})
    def test_messages(self):
        from datetime import datetime
        from zoneinfo import ZoneInfo
        now=datetime(2026,12,11,20,5,tzinfo=ZoneInfo('Asia/Jakarta'))
        m=monitor.alert_message('Test','https://example.com',None,'HTTP 403',now)
        self.assertIn('403 Forbidden',m)
        self.assertIn('WAF',m)
        self.assertIn('11 Dec 2026, 20:05 WIB',m)
        self.assertIn('Monitoring Check Restored',monitor.alert_message('Test','url','UNKNOWN: timeout','PASS',now))
        self.assertIn('Website Access Restored',monitor.alert_message('Test','url','HTTP 403','PASS',now))
        self.assertIn('Inconclusive',monitor.alert_message('Test','url',None,'UNKNOWN: timeout',now))
        summary=monitor.summary_message([('Test','url','PASS'),('Test','url2','HTTP 403'),('Other','url3','UNKNOWN: timeout')],now)
        self.assertIn('Total Clients: 2',summary)
        self.assertIn('Success Rate: 33.33%',summary)
    @patch.dict('os.environ', {'FONNTE_API_URL':'https://example.com','FONNTE_TOKEN':'dummy','FONNTE_COUNTRY_CODE':'62','FONNTE_DELAY':'5','FONNTE_TIMEOUT_SECONDS':'30','FONNTE_LINK_PREVIEW':'false'})
    @patch('monitor.requests.post')
    def test_preview(self,post):
        post.return_value.ok=True
        post.return_value.json.return_value={'status':True}
        self.assertTrue(monitor.send('dummy','message'))
        self.assertEqual(post.call_args.kwargs['data']['preview'],'false')

class ManualRunTests(unittest.TestCase):
    def test_manual_always_reports_unchanged_results(self):
        import tempfile, json, hashlib
        from pathlib import Path
        from datetime import datetime
        from zoneinfo import ZoneInfo
        env={'MONITOR_URLS':'[{"client":"Test","urls":["url"]}]','TIMEZONE':'Asia/Jakarta','RUN_MODE':'monitor','GITHUB_EVENT_NAME':'workflow_dispatch','ALERT_ON_ERROR':'true','ALERT_ON_RECOVERY':'true','ALERT_ON_SYSTEM_ERROR':'true','SUPPRESS_DUPLICATE_ALERTS':'true','ENABLE_DAILY_SUMMARY':'true','DAILY_SUMMARY_TIME':'00:00','NOTIFICATION_TITLE':'Test'}
        recipients={'group':'GROUP','person':'PERSONAL'}
        with tempfile.TemporaryDirectory() as tmp:
            state=Path(tmp)/'state.json'
            state.write_text(json.dumps({'alerts':{hashlib.sha256(json.dumps([t,'Test','url']).encode()).hexdigest():'HTTP 403' for t in recipients},'summaries':{hashlib.sha256(b'group').hexdigest():str(datetime.now(ZoneInfo('Asia/Jakarta')).date())}}))
            with patch.dict('os.environ',env),patch.object(monitor,'STATE',state),patch.object(monitor,'targets',return_value=recipients),patch.object(monitor,'check',return_value='HTTP 403'),patch.object(monitor,'send',return_value=True) as send:
                monitor.main()
                self.assertEqual(send.call_count,2)
                self.assertTrue(all('Manual Monitoring Summary' in c.args[1] for c in send.call_args_list))
