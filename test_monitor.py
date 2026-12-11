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
