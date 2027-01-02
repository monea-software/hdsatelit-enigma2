# SPDX-License-Identifier: GPL-2.0-only
"""Run the startup scheduler and the dialog transition without the hardware."""
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock


SOURCE = (Path(__file__).resolve().parents[2] / "mytest.py").read_text(encoding="utf-8")


class Startup(unittest.TestCase):
	def setUp(self):
		self.timer = Mock(callback=[])
		self.env = env = dict(eTimer=lambda: self.timer, exc_info=sys.exc_info, Screens=Mock(),
			HdsJurnal=Mock(), HdsAnimatiiFerestre=None, HdsDeschidereAmanata=None,
			HdsBetaTester=None, Screen=type("Screen", (), {}), _hdsIncheieSesiunea=Mock())
		exec(SOURCE[SOURCE.index("class Session:"):SOURCE.index('profile("Standby,PowerKey")')], env)
		# Keep the real scheduler and the first opening, replacing unrelated boot steps.
		start = SOURCE.index("\n", SOURCE.index("\treturn porneste\n"))
		end = SOURCE.index("def _hdsPregatestePornirea():")
		opening = SOURCE.index("\ttry:", SOURCE.index('print("[mytest] mouse-ul USB:'))
		finish = SOURCE.index("\n\tfinally:", opening)
		exec(SOURCE[start:end] + "def _hdsPregatestePornirea():\n\tyield session\n"
			+ SOURCE[opening:finish] + "\n\tfinally:\n\t\tpass\n\tyield True", env)
		session = self.session = env["session"] = env["Session"].__new__(env["Session"])
		session.in_exec = True
		session.current_dialog = self.dialog = Mock(isTmp=True, callback=None)
		session.dialog_stack = []
		session.summary = None
		session.popSummary = Mock()
		session.delay_timer = Mock(isActive=lambda: self.pending)
		session.delay_timer.start.side_effect = self.schedule_close
		session.instantiateDialog = Mock(return_value=Mock())
		session.execBegin = Mock(side_effect=self.resume)
		self.pending = False
		env.update(runNextScreen=lambda s, screen: s.openWithCallback(None, screen), screensToRun=object())

	def schedule_close(self, ms, once):
		self.assertEqual((ms, once), (0, 1))
		self.pending = True

	def resume(self, **kwargs):
		self.session.in_exec = True

	def boot(self, loop):
		self.env["runReactor"] = loop
		self.env["runScreenTest"]()

	def close_before_first_screen(self, parent):
		s = self.session
		if parent is not None:
			s.dialog_stack.append((parent, True))
		s.close(self.dialog, False)

		def loop():
			step, = self.timer.callback
			step()
			s.instantiateDialog.assert_not_called()
			if self.env["Screens"].Standby.quitMainloop.called:
				return
			self.assertEqual(self.timer.start.call_count, 2)
			self.pending = False
			s.processDelay()
			self.assertIs(s.current_dialog, parent)
			step()

		self.boot(loop)
		self.dialog.doClose.assert_called_once()
		s.instantiateDialog.assert_called_once_with(self.env["screensToRun"])
		self.assertIs(s.current_dialog, s.instantiateDialog.return_value)

	def test_close_with_parent(self):
		self.close_before_first_screen(Mock(shown=True))

	def test_close_without_parent(self):
		self.close_before_first_screen(None)

	def test_active_dialog_needs_no_extra_turn(self):
		self.boot(lambda: self.timer.callback[0]())
		self.timer.start.assert_called_once()
		self.session.instantiateDialog.assert_called_once()

	def test_non_modal_without_close_still_fails(self):
		self.session.in_exec = False
		self.session.dialog_stack.append((Mock(), True))
		with self.assertRaisesRegex(RuntimeError, "modal open"):
			self.boot(lambda: self.timer.callback[0]())


if __name__ == "__main__":
	unittest.main()
