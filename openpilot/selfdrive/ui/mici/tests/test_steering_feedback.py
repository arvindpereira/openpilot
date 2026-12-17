import unittest

from opendbc.car.honda.values import CAR
from openpilot.selfdrive.ui.mici.steering_feedback import steering_unconfirmed


def unconfirmed(*, fingerprint: str = CAR.ACURA_MDX_4G, enabled: bool = True, requested: bool = True,
                valid: bool = True, eps_active: bool = True, status_ns: int = 90_000_000, command_ns: int = 95_000_000) -> bool:
  return steering_unconfirmed(fingerprint, enabled, requested, valid, eps_active, status_ns, command_ns, now_ns=100_000_000)


class TestSteeringFeedback(unittest.TestCase):
  def test_confirmation(self):
    self.assertFalse(unconfirmed())
    self.assertTrue(unconfirmed(eps_active=False))
    self.assertTrue(unconfirmed(valid=False))
    self.assertTrue(unconfirmed(requested=False))

  def test_timestamp_limits(self):
    self.assertFalse(unconfirmed(status_ns=70_000_000, command_ns=70_000_000))
    for timestamp in (0, 69_999_999, 100_000_001):
      with self.subTest(timestamp=timestamp):
        self.assertTrue(unconfirmed(status_ns=timestamp))
        self.assertTrue(unconfirmed(command_ns=timestamp))

  def test_indicator_scope(self):
    self.assertFalse(unconfirmed(enabled=False, eps_active=False))
    self.assertFalse(unconfirmed(fingerprint=CAR.ACURA_MDX_4G_MMR, eps_active=False))
