from unittest import TestCase
from power import valid, read_sample, verdict

BATTERY="""Current Battery Service state:
  AC powered: false
  USB powered: true
  status: 3
  health: 2
  present: true
  level: 96
  scale: 100
  voltage:4081
  temperature: 212
  technology: Li-ion"""
ACTIVE="""  mIsPowered=true mPowerState=3 mScreenOffTime=249912 ms
  mPowerState=SCREEN_BRIGHT_BIT SCREEN_ON_BIT
  SCREEN_BRIGHT_WAKE_LOCK        'PebbleDisplay:USB'ACQUIRE_CAUSES_WAKEUP  activated (minState=3, uid=10024, pid=2464)"""


class PowerTests(TestCase):
    def test_kfot(self):
        sample=read_sample(BATTERY,ACTIVE)
        self.assertEqual(sample['ac'],'false')
        self.assertEqual(sample['percent'],96)
        self.assertEqual(sample['status'],'discharging')
        self.assertTrue(valid(sample,'active'))
        self.assertFalse(valid(sample,'idle'))

    def test_sleep(self):
        sample=read_sample(BATTERY,'mPowerState=0 ')
        self.assertTrue(valid(sample,'idle'))
        self.assertFalse(valid(sample,'active'))

    def test_invalid(self):
        self.assertFalse(valid(read_sample(BATTERY,''),'idle'))
        self.assertFalse(valid(read_sample(BATTERY.replace('true','false',1),ACTIVE),'active'))
        with self.assertRaises(KeyError):
            read_sample('permission denied',ACTIVE)

    def test_results(self):
        for a,b,m,minutes,result in [(96,96,'active',120,'Inconclusive'),(75,71,'active',120,'NET LOSS'),
            (45,50,'idle',60,'NET GAIN'),(65,65,'idle',120,'No clear'),(50,50,'active',120,'Approximately'),
            (40,50,'active',5,'Short')]:
            self.assertTrue(verdict(a,b,m,minutes).startswith(result))
