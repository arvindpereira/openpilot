"""MDX developer settings. The existing Honda interface selects both CAN paths at startup."""
from collections.abc import Callable

from opendbc.car.honda.values import CAR, HondaFlags
from openpilot.cereal import log
from openpilot.selfdrive.ui.mici.widgets.button import BigToggle, GreyBigButton
from openpilot.selfdrive.ui.mici.widgets.dialog import BigConfirmationCircleButton, BigDialog
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import gui_app
from openpilot.system.ui.widgets.scroller import NavScroller

ALPHA = "AlphaLongitudinalEnabled"
# Each row edits the same preference. Never persist independently selectable bus or radar state.
CHOICES = (
  ("alpha long", "off", "on"),
  ("speed", "Acura ACC", "openpilot"),
  ("steer bus", "radar-side CAN", "powertrain CAN"),
  ("steer via", "factory radar ECU", "direct"),
)


def is_mdx(cp) -> bool:
  return cp is not None and cp.carFingerprint == CAR.ACURA_MDX_4G


def can_change() -> bool:
  cp = ui_state.CP
  sm = ui_state.sm
  services = ["pandaStates", "deviceState"]
  if cp is None or not is_mdx(cp):
    return False
  return (cp.alphaLongitudinalAvailable and bool(cp.flags & HondaFlags.BOSCH)
          and not (cp.flags & (HondaFlags.BOSCH_RADARLESS | HondaFlags.BOSCH_CANFD))
          and sm.all_alive(services) and sm.all_valid(services) and not sm["deviceState"].started
          and len(sm["pandaStates"]) > 0 and all(p.pandaType != log.PandaState.PandaType.unknown
                                                and not p.ignitionLine and not p.ignitionCan for p in sm["pandaStates"])
          and not ui_state.is_release and not ui_state.ignition and ui_state.is_offroad() and not ui_state.engaged)


class MdxReview(NavScroller):
  def __init__(self, alpha: bool, on_confirm: Callable[[], None]):
    super().__init__()
    icon = gui_app.texture("icons_mici/setup/warning.png", 64, 64)
    cards = [
      GreyBigButton("all four change", "next start", icon),
      GreyBigButton("alpha long on" if alpha else "alpha long off", "openpilot speed" if alpha else "Acura ACC"),
      GreyBigButton("direct steering" if alpha else "factory radar ECU", "powertrain CAN" if alpha else "radar-side CAN"),
    ]
    if alpha:
      cards.extend([
        GreyBigButton("", "This disables Acura collision mitigation (CMBS)."),
        GreyBigButton("", "Automatic emergency braking (AEB) will be off."),
        GreyBigButton("", "Forward collision warning (FCW) will be off."),
      ])
    else:
      cards.append(GreyBigButton("", "Steering may be unavailable even when requested."))
    cards.append(GreyBigButton("", "Bench testing only. Vehicle response is unverified."))
    accept = BigConfirmationCircleButton("enable alpha" if alpha else "use Acura ACC", icon,
                                         lambda: self.dismiss(on_confirm), red=alpha)
    accept.set_enabled(can_change)
    self._scroller.add_widgets([*cards, accept])


class MdxControls(NavScroller):
  def __init__(self):
    super().__init__()
    self._summary = GreyBigButton("MDX controls", "linked settings")
    self._last = GreyBigButton("last setup", "")
    self._rows = [BigToggle(label, toggle_callback=self._request) for label, _, _ in CHOICES]
    for row in self._rows:
      row.set_enabled(can_change)
    self._scroller.add_widgets([self._summary, *self._rows, self._last])
    self._refresh()

  def show_event(self):
    super().show_event()
    self._refresh()

  def _update_state(self):
    super()._update_state()
    if can_change() != self._editable:
      self._refresh()

  def _refresh(self):
    self._editable = can_change()
    self._selected = ui_state.params.get_bool(ALPHA)
    for row, (_, factory, alpha) in zip(self._rows, CHOICES, strict=True):
      row.set_checked(self._selected)
      row.set_value(alpha if self._selected else factory)
    cp = ui_state.CP
    last = cp.openpilotLongitudinalControl if cp is not None and is_mdx(cp) else None
    self._last.set_value("unknown" if last is None else ("openpilot" if last else "Acura ACC"))
    self._summary.set_text("next start" if last != self._selected else "MDX controls")
    self._summary.set_value("swipe for linked settings" if self._editable else "locked • ignition must be off")

  def _request(self, alpha: bool):
    self._refresh()  # Undo the transient widget change until the review is confirmed.
    snapshot = ui_state.params.get("CarParamsPersistent")
    if not snapshot or not can_change() or alpha == self._selected:
      return

    def confirm():
      ui_state.update_params()
      params = ui_state.params
      if (not can_change() or not params.get_bool("IsOffroad") or params.get_bool("IsReleaseBranch")
          or params.get("CarParamsPersistent") != snapshot or params.get_bool(ALPHA) == alpha):
        self._refresh()
        gui_app.push_widget(BigDialog("no change", "Check vehicle and ignition state."))
        return
      params.put_bool(ALPHA, alpha, block=True)
      self._refresh()
      if self._selected != alpha:
        gui_app.push_widget(BigDialog("save failed", "Check device storage."))

    gui_app.push_widget(MdxReview(alpha, confirm))
