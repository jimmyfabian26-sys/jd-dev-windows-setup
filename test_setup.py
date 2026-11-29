"""Pruebas de control de ejecución sin importar ni ejecutar comandos del sistema."""
import ast
from pathlib import Path
from types import SimpleNamespace
import threading
import sys
import unittest
from unittest.mock import Mock, patch

SOURCE = Path(__file__).with_name('ConfiguracionAutomatica.py').read_text(encoding='utf-8')
TREE = ast.parse(SOURCE)
CLASS = next(node for node in TREE.body if isinstance(node, ast.ClassDef))


class SetupTests(unittest.TestCase):
    def setUp(self):
        self.dialogs = SimpleNamespace(askyesno=Mock(return_value=False), showinfo=Mock(), showwarning=Mock())
        self.thread = Mock()
        self.namespace = {'threading': SimpleNamespace(Thread=self.thread), 'messagebox': self.dialogs}
        exec(compile(ast.Module(body=[CLASS], type_ignores=[]), '<J.D DEV class>', 'exec'), self.namespace)
        self.app = self.namespace['JDDevWindowsSetup'].__new__(self.namespace['JDDevWindowsSetup'])
        self.callbacks = []
        self.app.root = SimpleNamespace(after=lambda delay, callback: self.callbacks.append(callback))
        self.app.running = False
        self.app.progress_var = Mock()
        self.app.status_label = Mock()
        self.app.safe_log = Mock()
        self.app.safe_progress = Mock()
        self.app.crear_restauracion = Mock(return_value=True)
        self.app.config_rendimiento = Mock()
        self.app.desactivar_telemetria = Mock()
        self.app.config_apariencia = Mock()
        self.app.restart_explorer_with_delay = Mock()
        self.app.restart_pending = False
        self.app.schedule_restart = Mock()
        self.app.run_command = Mock(return_value=True)

    def test_inicio_manual_directo(self):
        self.app.config_completa()
        self.thread.assert_called_once()
        self.dialogs.askyesno.assert_not_called()
        self.assertTrue(self.app.running)

    def test_inicio_unico(self):
        self.app.config_completa()
        self.app.config_completa()
        self.thread.assert_called_once()
        self.dialogs.askyesno.assert_not_called()

    def test_backup_fallido_detiene_cambios(self):
        self.app.crear_restauracion.return_value = False
        self.app.config_completa_thread()
        self.app.config_rendimiento.assert_not_called()
        self.app.config_apariencia.assert_not_called()
        self.app.desactivar_telemetria.assert_not_called()
        self.app.restart_explorer_with_delay.assert_not_called()
        self.callbacks[-1]()
        self.dialogs.showwarning.assert_called_once()
        self.app.schedule_restart.assert_not_called()

    def test_finalizacion_programa_reinicio(self):
        self.app.config_completa_thread()
        self.app.config_rendimiento.assert_called_once_with(silent=True, include_legacy=False)
        self.app.config_apariencia.assert_called_once_with(silent=True)
        self.app.restart_explorer_with_delay.assert_not_called()
        self.callbacks[-1]()
        self.assertFalse(self.app.running)
        self.app.schedule_restart.assert_called_once()
        self.dialogs.showinfo.assert_not_called()

    def test_fallos_impiden_reinicio(self):
        self.app.config_apariencia.side_effect = lambda **kw: self.app.record_failure('registro')
        self.app.config_completa_thread()
        self.callbacks[-1]()
        self.app.schedule_restart.assert_not_called()
        self.dialogs.showwarning.assert_called_once()

    def setup_restart(self):
        self.setup_countdown()
        self.app.cancel_countdown()
        del self.app.schedule_restart
        self.app.schedule_restart()
        self.assertEqual(self.app.restart_remaining, 10)

    def test_reinicio_automatico_no_forzado(self):
        self.setup_restart()
        for _ in range(10):
            self.app.restart_tick()
        self.app.run_command.assert_called_once_with(["shutdown.exe", "/r", "/t", "0"], shell=False)
        self.assertFalse(self.app.restart_pending)

    def test_cancelar_reinicio(self):
        self.setup_restart()
        self.app.cancel_countdown()
        self.app.restart_tick()
        self.app.run_command.assert_not_called()
        self.assertFalse(self.app.restart_pending)

    def test_ajuste_individual_requiere_confirmacion_y_backup(self):
        action = Mock()
        self.app.advanced_visible = False
        self.app.run_and_collapse(action)
        action.assert_not_called()
        self.dialogs.askyesno.return_value = True
        self.app.crear_restauracion.return_value = False
        self.app.run_and_collapse(action)
        action.assert_not_called()
        self.app.crear_restauracion.return_value = True
        self.app.run_and_collapse(action)
        action.assert_called_once()

    def test_marca_classic(self):
        self.assertIn("ascii_logo", SOURCE)
        self.assertIn("██", SOURCE)
        self.assertIn("▀", SOURCE)
        self.assertIn("▄", SOURCE)
        self.assertIn("center_logo", SOURCE)
        self.assertNotIn('PCMATIC', SOURCE.upper())
        self.assertNotIn('PC MATIC', SOURCE.upper())
        self.assertIn("CLASSIC EDITION", SOURCE.upper())
        self.assertIn('RECOMENDADO DESPUÉS DE REINSTALAR WINDOWS', SOURCE)

    def setup_countdown(self):
        self.app.countdown_state = 'ready'
        self.app.countdown_remaining = 5
        self.app.countdown_job = None
        self.app.countdown_label = Mock()
        self.app.countdown_pause_btn = Mock()
        self.app.countdown_cancel_btn = Mock()
        self.app.root.after = Mock(return_value='timer')
        self.app.root.after_cancel = Mock()
        self.app.begin_countdown()

    def test_countdown_pause_resume(self):
        self.setup_countdown()
        self.app.countdown_tick()
        self.assertEqual(self.app.countdown_remaining, 4)
        self.app.toggle_countdown()
        self.app.root.after_cancel.assert_called_once_with('timer')
        self.assertEqual(self.app.countdown_state, 'paused')
        self.app.toggle_countdown()
        self.assertEqual(self.app.countdown_state, 'running')
        self.assertEqual(self.app.countdown_remaining, 4)

    def test_countdown_cancel(self):
        self.setup_countdown()
        self.app.cancel_countdown()
        self.app.countdown_tick()
        self.assertEqual(self.app.countdown_state, 'cancelled')
        self.thread.assert_not_called()
        self.dialogs.askyesno.assert_not_called()

    def test_countdown_expiration_starts_directly(self):
        self.setup_countdown()
        for _ in range(5):
            self.app.countdown_tick()
        self.assertEqual(self.app.countdown_state, 'finished')
        self.dialogs.askyesno.assert_not_called()
        self.thread.assert_called_once()

    def test_manual_action_cancels_countdown(self):
        self.setup_countdown()
        self.app.config_completa()
        self.assertEqual(self.app.countdown_state, 'cancelled')
        self.thread.assert_called_once()
        self.dialogs.askyesno.assert_not_called()

    def test_cyberpunk_widgets_present(self):
        for marker in ('neon_frame', 'header_canvas', '#ff518b', '#35ff6b'):
            self.assertIn(marker, SOURCE)


@unittest.skipUnless(sys.platform == 'win32', 'Interfaz nativa de Windows')
class CyberInterfaceTests(unittest.TestCase):
    def test_interface_controls_without_system_changes(self):
        import tkinter as tk
        from ConfiguracionAutomatica import JDDevWindowsSetup
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f'No hay escritorio gráfico disponible: {exc}')
        try:
            with patch.object(JDDevWindowsSetup, 'check_admin', return_value=True), \
                 patch.object(JDDevWindowsSetup, 'get_system_info', return_value={'version':'22H2','build':'19045','cpu':'CPU simulada','threads':4}), \
                 patch.object(JDDevWindowsSetup, 'check_windows_11', return_value=False), \
                 patch.object(JDDevWindowsSetup, 'crear_restauracion') as restore:
                app = JDDevWindowsSetup(root)
                root.geometry('960x660')
                root.update()
                self.assertGreater(app.header_canvas.winfo_width(), 100)
                self.assertGreater(app.console.winfo_height(), 60)
                app.countdown_pause_btn.invoke()
                self.assertEqual(app.countdown_state, 'paused')
                app.countdown_pause_btn.invoke()
                self.assertEqual(app.countdown_state, 'running')
                app.countdown_cancel_btn.invoke()
                root.update()
                self.assertEqual(app.countdown_state, 'cancelled')
                app.btn_advanced.invoke()
                root.update()
                self.assertTrue(app.advanced_visible)
                app.btn_advanced.invoke()
                self.assertFalse(app.advanced_visible)
                restore.assert_not_called()
        finally:
            root.destroy()


if __name__ == '__main__':
    unittest.main()
