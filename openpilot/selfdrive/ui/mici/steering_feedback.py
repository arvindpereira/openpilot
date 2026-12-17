"""Side-panel status only. No engagement, alert priority or actuator decisions."""
from opendbc.car.honda.values import CAR

MAX_FEEDBACK_AGE_NS = 30_000_000


def steering_unconfirmed(fingerprint: str, enabled: bool, requested: bool, valid: bool, eps_active: bool,
                         status_ns: int, command_ns: int, now_ns: int) -> bool:
  if fingerprint != CAR.ACURA_MDX_4G or not enabled:
    return False
  # Zero timestamps include recordings from before the EPS signal was published.
  fresh = all(ts > 0 and 0 <= now_ns - ts <= MAX_FEEDBACK_AGE_NS for ts in (status_ns, command_ns))
  return not (requested and valid and fresh and eps_active)
