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
