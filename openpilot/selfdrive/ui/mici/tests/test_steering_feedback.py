import unittest

from opendbc.car.honda.values import CAR
from openpilot.selfdrive.ui.mici.steering_feedback import steering_unconfirmed


class TestSteeringFeedback(unittest.TestCase):
  def test_coverage(self):
    defaults = dict(fingerprint=CAR.ACURA_MDX_4G, enabled=True, requested=True, valid=True, eps_active=True,
                    status_ns=90_000_000, command_ns=95_000_000, now_ns=100_000_000)
    self.assertFalse(steering_unconfirmed(**defaults))
    for change in (dict(eps_active=False), dict(valid=False), dict(requested=False), dict(status_ns=0),
                   dict(status_ns=100_000_001), dict(status_ns=69_999_999), dict(command_ns=0), dict(command_ns=69_999_999)):
      with self.subTest(change=change):
        self.assertTrue(steering_unconfirmed(**(defaults | change)))
    for change in (dict(enabled=False), dict(fingerprint=CAR.ACURA_MDX_4G_MMR)):
      self.assertFalse(steering_unconfirmed(**(defaults | dict(eps_active=False) | change)))
