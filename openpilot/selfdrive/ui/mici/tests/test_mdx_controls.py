import tempfile
import unittest
from unittest.mock import patch

import raylib_nb as rl
from opendbc.car.honda.hondacan import CanBus
from opendbc.car.honda.interface import CarInterface
from opendbc.car.honda.values import CAR
from openpilot.cereal import log
from openpilot.common.params import Params
from openpilot.selfdrive.ui.mici.layouts.settings.developer import DeveloperLayoutMici
from openpilot.selfdrive.ui.mici.layouts.settings.mdx import ALPHA, MdxControls, MdxReview, can_change, gui_app, ui_state
from openpilot.selfdrive.ui.mici.widgets.dialog import BigConfirmationDialog, BigDialog
from openpilot.system.ui.lib.application import MousePos


def mdx_params(alpha=False):
  return CarInterface.get_params(CAR.ACURA_MDX_4G, {0: {}, 1: {0x1be: 3, 0x1a3: 8}, 2: {0x33da: 5}}, [], alpha, False, False)


class TestMdxControls(unittest.TestCase):
  @classmethod
  def setUpClass(cls):
    if not rl.is_window_ready():
      gui_app.init_window("MDX settings test")

  def setUp(self):
    tmp = tempfile.TemporaryDirectory()
    self.addCleanup(tmp.cleanup)
    self.params = Params(tmp.name)
    self.params.put_bool("IsOffroad", True, block=True)
    self.params.put("CarParamsPersistent", mdx_params().to_bytes(), block=True)
    self.panda = log.PandaState.new_message(pandaType="cuatro")
    self.device = log.DeviceState.new_message(started=False)
    self.enterContext(patch.multiple(ui_state, params=self.params, CP=mdx_params(), started=False, ignition=False, is_release=False))
    self.enterContext(patch.dict(ui_state.sm.data, pandaStates=[self.panda], deviceState=self.device))
    for state in (ui_state.sm.valid, ui_state.sm.alive):
      self.enterContext(patch.dict(state, pandaStates=True, deviceState=True))
    self.push = self.enterContext(patch.object(gui_app, "push_widget"))
    self.page = MdxControls()
    self.page.show_event()
    self.assertTrue(can_change())

  def propose(self, row):
    self.page._rows[row]._handle_mouse_release(MousePos(0, 0))
    review = self.push.call_args.args[0]
    self.assertIsInstance(review, MdxReview)
    review._scroller._items[-1]._click_callback()
    slider = self.push.call_args.args[0]
    self.assertIsInstance(slider, BigConfirmationDialog)
    # Complete both navigation dismissals synchronously, keeping their actual callbacks.
    with patch.object(slider, "dismiss", side_effect=lambda callback: callback()), \
         patch.object(review, "dismiss", side_effect=lambda callback: callback()):
      slider._on_confirm()

  def test_linked_choices(self):
    for index in range(4):
      for alpha in (True, False):
        with self.subTest(index=index, alpha=alpha):
          self.propose(index)
          saved = Params(self.params.d).get_bool(ALPHA)
          self.assertEqual(saved, alpha)
          cp = mdx_params(saved)
          self.assertEqual((cp.openpilotLongitudinalControl, cp.pcmCruise), (alpha, not alpha))
          self.assertEqual((CanBus(cp).lkas, cp.safetyConfigs[-1].safetyParam), (1, 3) if alpha else (0, 1))
          self.assertEqual([w.value for w in self.page._rows],
                           ["on", "openpilot", "powertrain CAN", "direct"] if alpha else
                           ["off", "Acura ACC", "radar-side CAN", "factory radar ECU"])
          self.assertEqual(self.page._summary.text, "next start" if alpha else "MDX controls")
          self.assertTrue(all(w._checked == alpha for w in self.page._rows))
          self.assertFalse(self.params.get_bool("OnroadCycleRequested"))

  def test_cancel(self):
    self.page._rows[2]._handle_mouse_release(MousePos(0, 0))
    self.assertIsInstance(self.push.call_args.args[0], MdxReview)
    self.assertFalse(self.params.get_bool(ALPHA))
    self.assertFalse(any(w._checked for w in self.page._rows))

  def test_missing_car_params(self):
    with patch.object(ui_state, "CP", None):
      self.assertFalse(can_change())
      self.page.show_event()
      self.assertEqual(self.page._last.value, "unknown")
      self.assertFalse(self.page._editable)

  def test_lockouts(self):
    for obj, field in [(ui_state, "ignition"), (ui_state, "started"), (ui_state, "is_release"),
                       (self.panda, "ignitionLine"), (self.panda, "ignitionCan"), (self.device, "started")]:
      setattr(obj, field, True)
      self.assertFalse(can_change(), field)
      setattr(obj, field, False)
    ui_state.sm.alive["pandaStates"] = False
    self.assertFalse(can_change())
    ui_state.sm.alive["pandaStates"] = True
    self.panda.pandaType = "unknown"
    self.assertFalse(can_change())

  def test_stale_review(self):
    for reason in ("ignition", "vehicle", "release", "offroad"):
      with self.subTest(reason=reason):
        self.page._rows[0]._handle_mouse_release(MousePos(0, 0))
        review = self.push.call_args.args[0]
        self.assertIsInstance(review, MdxReview)
        review._scroller._items[-1]._click_callback()
        slider = self.push.call_args.args[0]
        if reason == "ignition":
          self.panda.ignitionCan = True
        elif reason == "vehicle":
          self.params.put("CarParamsPersistent", mdx_params(True).to_bytes(), block=True)
        else:
          self.params.put_bool("IsReleaseBranch" if reason == "release" else "IsOffroad", reason == "release", block=True)
        with patch.object(review, "dismiss", side_effect=lambda callback: callback()):
          slider._confirm_callback()
        self.assertIsInstance(self.push.call_args.args[0], BigDialog)
        self.assertFalse(self.params.get_bool(ALPHA))
        self.panda.ignitionCan = False
        self.params.put_bool("IsReleaseBranch", False, block=True)
        self.params.put_bool("IsOffroad", True, block=True)
        self.params.put("CarParamsPersistent", mdx_params().to_bytes(), block=True)
        ui_state.update_params()

  def test_developer_visibility(self):
    with patch.object(ui_state, "add_offroad_transition_callback"), patch.object(ui_state, "update_params"):
      menu = DeveloperLayoutMici()
      for fp, release, available, expected in [
        (CAR.ACURA_MDX_4G, False, True, (True, False)), (CAR.ACURA_MDX_4G, True, True, (False, False)),
        (CAR.ACURA_MDX_4G, False, False, (False, False)), (CAR.HONDA_ACCORD, False, True, (False, True)),
        (CAR.ACURA_MDX_4G_MMR, False, False, (False, False)), (None, False, False, (False, False)),
      ]:
        ui_state.is_release = release
        cp = mdx_params()
        if fp:
          cp.carFingerprint, cp.alphaLongitudinalAvailable = fp, available
        ui_state.CP = cp if fp else None
        menu._update_toggles()
        self.assertEqual((menu._mdx_controls.is_visible, menu._alpha_long_toggle.is_visible), expected)
