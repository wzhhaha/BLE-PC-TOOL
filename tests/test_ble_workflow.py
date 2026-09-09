import asyncio
import ctypes
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
)

import main


class FakeBleakClient:
    instances = []

    def __init__(self, target, **kwargs):
        self.target = target
        self.pair_before_connect = kwargs.get("pair", False)
        self.is_connected = False
        self.unpaired = False
        type(self).instances.append(self)

    async def connect(self):
        self.is_connected = True

    async def disconnect(self):
        self.is_connected = False

    async def unpair(self):
        self.unpaired = True


class FakeCharacteristic:
    def __init__(self, uuid, properties):
        self.uuid = uuid
        self.properties = properties


class FakeService:
    def __init__(self, characteristics):
        self.characteristics = characteristics


class FakeGattClient:
    instances = []
    service_batches = []

    def __init__(self, target, **kwargs):
        self.target = target
        self.options = kwargs
        self.services = [FakeService(type(self).service_batches[len(type(self).instances)])]
        self.is_connected = False
        type(self).instances.append(self)

    async def connect(self):
        self.is_connected = True

    async def disconnect(self):
        self.is_connected = False

    async def start_notify(self, _characteristic, _callback):
        return None


class FakePairingArgs:
    def __init__(self, pairing_kind, pin=""):
        self.pairing_kind = pairing_kind
        self.pin = pin
        self.accept = Mock()
        self.accept_with_pin = Mock()


class FakeDeferral:
    def __init__(self):
        self.complete = Mock()


class BleWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def tearDown(self):
        QApplication.clipboard().clear()
        for widget in QApplication.topLevelWidgets():
            if isinstance(widget, main.MainWindow):
                widget.startup_page.stop()
                widget.controller.shutdown()
                widget.hide()
        QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    @classmethod
    def tearDownClass(cls):
        QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        cls.app.processEvents()

    def test_project_id_survives_rename_and_serialization(self):
        project = main.ProjectConfig(
            name="Original",
            match_type=main.MATCH_TYPE_NAME_CONTAINS,
            match_value="BLE",
            project_id="stable-project-id",
        )
        renamed = main.ProjectConfig(
            name="Renamed",
            match_type=project.match_type,
            match_value=project.match_value,
            project_id=project.project_id,
        ).normalized()
        restored = main.ProjectConfig.from_dict(renamed.to_dict())

        self.assertEqual(restored.project_id, "stable-project-id")
        self.assertEqual(restored.name, "Renamed")

    def test_application_metadata_version_and_icon_share_one_source(self):
        expected_name = f"{main.APP_NAME_PREFIX}-{main.APP_VERSION}"
        self.assertRegex(main.APP_VERSION, r"^V\d+\.\d+$")
        self.assertEqual(expected_name, "BLE上位机-下品灵器-南北绿豆-V1.2")
        self.assertEqual(
            main.APP_DISPLAY_NAME,
            f"{main.APP_NAME_PREFIX}-{main.APP_VERSION}",
        )
        self.assertEqual(main.APP_DISPLAY_NAME, expected_name)

        window = main.MainWindow()
        self.assertEqual(window.windowTitle(), expected_name)
        self.assertEqual(self.app.applicationName(), expected_name)
        self.assertEqual(self.app.applicationDisplayName(), expected_name)
        self.assertEqual(self.app.applicationVersion(), main.APP_VERSION)
        self.assertFalse(window.windowIcon().isNull())
        self.assertTrue(window.windowIcon().availableSizes())
        self.assertTrue(main.get_resource_path(main.APP_ICON_RESOURCE).is_file())
        self.assertTrue(
            main.get_resource_path(main.STARTUP_VIDEO_SHORT_RESOURCE).is_file()
        )
        self.assertTrue(
            main.get_resource_path(main.STARTUP_VIDEO_FULL_RESOURCE).is_file()
        )
        self.assertTrue(
            any(
                label.objectName() == "titleLabel" and label.text() == expected_name
                for label in window.home_page.findChildren(QLabel)
            )
        )

        build_script = Path("build_exe.ps1").read_text(encoding="utf-8")
        self.assertIn("APP_VERSION", build_script)
        self.assertIn("APP_NAME_PREFIX", build_script)
        self.assertNotIn(main.APP_VERSION, build_script)
        self.assertIn("startup_animation_short.mp4", build_script)
        self.assertIn("startup_animation_full.mp4", build_script)
        self.assertIn("PySide6.QtMultimedia", build_script)
        self.assertIn("PySide6.QtMultimediaWidgets", build_script)

        build_launcher = Path("build_dist.bat").read_text(encoding="utf-8")
        self.assertIn("build_exe.ps1", build_launcher)
        self.assertIn("-ExecutionPolicy Bypass", build_launcher)
        self.assertIn("BLE_BUILD_NO_PAUSE", build_launcher)

        window.controller.shutdown()
        window.deleteLater()

    def test_title_bar_places_settings_and_topmost_after_title(self):
        window = main.MainWindow()

        title_layout = window.title_bar.layout()
        title_index = title_layout.indexOf(window.title_bar.title_label)
        settings_index = title_layout.indexOf(window.title_bar.settings_button)
        topmost_index = title_layout.indexOf(window.title_bar.topmost_button)
        self.assertEqual(window.home_page.hachi_button.text(), "哈气")
        self.assertEqual(settings_index, title_index + 1)
        self.assertEqual(topmost_index, settings_index + 1)
        self.assertTrue(window.windowFlags() & Qt.FramelessWindowHint)
        self.assertEqual(window.minimumSize().width(), main.MIN_WINDOW_WIDTH)
        self.assertEqual(window.minimumSize().height(), main.MIN_WINDOW_HEIGHT)

        window.controller.shutdown()
        window.deleteLater()

    def test_resize_hit_test_maps_eight_edges_and_disabled_state(self):
        self.assertEqual(main.resize_hit_test(QPoint(0, 0), 600, 480), main.HTTOPLEFT)
        self.assertEqual(main.resize_hit_test(QPoint(599, 0), 600, 480), main.HTTOPRIGHT)
        self.assertEqual(main.resize_hit_test(QPoint(0, 479), 600, 480), main.HTBOTTOMLEFT)
        self.assertEqual(main.resize_hit_test(QPoint(599, 479), 600, 480), main.HTBOTTOMRIGHT)
        self.assertEqual(main.resize_hit_test(QPoint(0, 240), 600, 480), main.HTLEFT)
        self.assertEqual(main.resize_hit_test(QPoint(599, 240), 600, 480), main.HTRIGHT)
        self.assertEqual(main.resize_hit_test(QPoint(300, 0), 600, 480), main.HTTOP)
        self.assertEqual(main.resize_hit_test(QPoint(300, 479), 600, 480), main.HTBOTTOM)
        self.assertIsNone(main.resize_hit_test(QPoint(300, 240), 600, 480))
        self.assertIsNone(main.resize_hit_test(QPoint(0, 0), 600, 480, enabled=False))
        self.assertTrue(main.resize_edges_for_hit(main.HTBOTTOMRIGHT) & Qt.Edge.BottomEdge)
        self.assertTrue(main.resize_edges_for_hit(main.HTBOTTOMRIGHT) & Qt.Edge.RightEdge)

    def test_native_resize_hit_test_uses_secondary_screen_physical_geometry(self):
        # At 150% scaling a 1536px native window is 1024 Qt logical pixels.
        # Native x=1200 is still inside and must not be compared to 1024.
        origin = QPoint(-2560, 120)
        packed_point = ((600 & 0xFFFF) << 16) | (-1025 & 0xFFFF)
        self.assertEqual(
            main.native_screen_point_from_lparam(packed_point),
            QPoint(-1025, 600),
        )
        self.assertIsNone(
            main.native_resize_hit_test(
                QPoint(-1360, 600), origin, 1536, 960, dpi=144
            )
        )
        self.assertEqual(
            main.native_resize_hit_test(
                QPoint(-1025, 600), origin, 1536, 960, dpi=144
            ),
            main.HTRIGHT,
        )
        self.assertEqual(
            main.native_resize_hit_test(
                QPoint(-2560, 1079), origin, 1536, 960, dpi=144
            ),
            main.HTBOTTOMLEFT,
        )
        self.assertIsNone(
            main.native_resize_hit_test(
                QPoint(-1025, 600),
                origin,
                1536,
                960,
                dpi=144,
                enabled=False,
            )
        )

    def test_win32_resize_geometry_uses_outer_window_rect(self):
        class FakeUser32:
            def __init__(self):
                self.GetWindowRect = Mock(side_effect=self._get_window_rect)
                self.GetClientRect = Mock(
                    side_effect=AssertionError("client rect must not drive resize hit-test")
                )
                self.GetDpiForWindow = Mock(return_value=144)

            def _get_window_rect(self, hwnd, rect_pointer):
                rect = rect_pointer._obj
                rect.left = 100
                rect.top = 200
                rect.right = 1435
                rect.bottom = 1192
                return 1

        fake_user32 = FakeUser32()
        with patch.object(main.sys, "platform", "win32"):
            origin, width, height, dpi = main.get_win32_window_geometry(
                1234, fake_user32
            )

        self.assertEqual(origin, QPoint(100, 200))
        self.assertEqual(width, 1335)
        self.assertEqual(height, 992)
        self.assertEqual(dpi, 144)
        fake_user32.GetWindowRect.assert_called_once()
        fake_user32.GetClientRect.assert_not_called()

    def test_native_event_uses_win32_message_window_handle(self):
        window = main.MainWindow()
        message = main.wintypes.MSG()
        message.hWnd = main.wintypes.HWND(4321)
        message.message = 0x0084
        message.lParam = 0

        with (
            patch.object(main.sys, "platform", "win32"),
            patch.object(
                main,
                "get_win32_window_geometry",
                return_value=(QPoint(0, 0), 800, 600, 96),
            ) as geometry,
            patch.object(main, "native_resize_hit_test", return_value=main.HTRIGHT),
        ):
            handled, result = window.nativeEvent(
                b"windows_generic_MSG", ctypes.addressof(message)
            )

        self.assertTrue(handled)
        self.assertEqual(result, main.HTRIGHT)
        geometry.assert_called_once_with(4321)
        window.controller.shutdown()
        window.deleteLater()

    def test_apply_windows_resizable_style_uses_pointer_safe_win32_calls(self):
        hwnd = 0x1234567887654321
        original_style = 0x10000000
        get_long = Mock(return_value=original_style)
        set_long = Mock(return_value=original_style)
        set_pos = Mock(return_value=1)
        kernel32 = SimpleNamespace(SetLastError=Mock(), GetLastError=Mock(return_value=0))
        user32 = SimpleNamespace(
            GetWindowLongPtrW=get_long,
            SetWindowLongPtrW=set_long,
            SetWindowPos=set_pos,
        )

        with patch.object(main.sys, "platform", "win32"):
            self.assertTrue(main.apply_windows_resizable_style(hwnd, user32, kernel32))

        self.assertEqual(get_long.argtypes, (main.wintypes.HWND, ctypes.c_int))
        self.assertEqual(get_long.restype, ctypes.c_ssize_t)
        self.assertEqual(set_long.argtypes, (main.wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t))
        self.assertEqual(set_long.restype, ctypes.c_ssize_t)
        self.assertEqual(set_pos.restype, main.wintypes.BOOL)
        self.assertEqual(get_long.call_args.args[0].value, hwnd)
        self.assertEqual(get_long.call_args.args[1], main.GWL_STYLE)
        written_style = set_long.call_args.args[2]
        self.assertEqual(written_style & main.WINDOW_RESIZABLE_STYLE, main.WINDOW_RESIZABLE_STYLE)
        self.assertEqual(set_pos.call_args.args[6] & main.SWP_FRAMECHANGED, main.SWP_FRAMECHANGED)

    def test_apply_windows_resizable_style_logs_win32_failure(self):
        user32 = SimpleNamespace(
            GetWindowLongPtrW=Mock(return_value=0),
            SetWindowLongPtrW=Mock(),
            SetWindowPos=Mock(),
        )
        kernel32 = SimpleNamespace(SetLastError=Mock(), GetLastError=Mock(return_value=5))

        with patch.object(main.sys, "platform", "win32"):
            with self.assertLogs(main.LOGGER.name, level="DEBUG") as logs:
                self.assertFalse(main.apply_windows_resizable_style(1, user32, kernel32))

        self.assertIn("GetWindowLong failed", "\n".join(logs.output))

    def test_apply_windows_resizable_style_uses_32bit_fallback(self):
        get_long = Mock(return_value=0x10000000)
        set_long = Mock(return_value=0x10000000)
        set_pos = Mock(return_value=1)
        kernel32 = SimpleNamespace(SetLastError=Mock(), GetLastError=Mock(return_value=0))
        user32 = SimpleNamespace(
            GetWindowLongW=get_long,
            SetWindowLongW=set_long,
            SetWindowPos=set_pos,
        )

        with (
            patch.object(main.sys, "platform", "win32"),
            patch.object(main.ctypes, "sizeof", return_value=4),
        ):
            self.assertTrue(main.apply_windows_resizable_style(7, user32, kernel32))

        self.assertEqual(get_long.argtypes, (main.wintypes.HWND, ctypes.c_int))
        self.assertEqual(get_long.restype, ctypes.c_long)
        self.assertEqual(set_long.argtypes, (main.wintypes.HWND, ctypes.c_int, ctypes.c_long))

    def test_ui_scale_normalization_and_dialog_preview_cancel(self):
        self.assertEqual(main.normalize_ui_scale(None), 100)
        self.assertEqual(main.normalize_ui_scale(79), 80)
        self.assertEqual(main.normalize_ui_scale(133), 135)
        self.assertEqual(main.normalize_ui_scale(999), 160)
        self.assertEqual(main.normalize_ui_theme_mode(None), main.UI_THEME_SYSTEM)
        self.assertEqual(main.normalize_ui_theme_mode("dark"), main.UI_THEME_DARK)
        self.assertEqual(main.normalize_ui_theme_mode("bad"), main.UI_THEME_SYSTEM)
        self.assertEqual(
            main.resolve_ui_theme_mode(main.UI_THEME_SYSTEM, main.UI_THEME_DARK),
            main.UI_THEME_DARK,
        )
        self.assertEqual(
            main.read_windows_theme_mode(lambda _name: 0),
            main.UI_THEME_DARK,
        )

        previews = []
        dialog = main.UiSettingsDialog(
            100,
            120,
            main.UI_THEME_SYSTEM,
            lambda text, button, theme: previews.append((text, button, theme)),
        )
        dialog.text_slider.setValue(133)
        QApplication.processEvents()
        self.assertEqual(dialog.text_slider.value(), 135)
        self.assertEqual(previews[-1], (135, 120, main.UI_THEME_SYSTEM))
        dialog.theme_box.setCurrentIndex(dialog.theme_box.findData(main.UI_THEME_DARK))
        QApplication.processEvents()
        self.assertEqual(previews[-1], (135, 120, main.UI_THEME_DARK))

        dialog.reject()
        self.assertEqual(previews[-1], (100, 120, main.UI_THEME_SYSTEM))
        dialog.deleteLater()

    def test_scale_settings_round_trip_in_project_file(self):
        window = main.MainWindow()
        with tempfile.TemporaryDirectory() as temp_dir:
            window.projects_dir = Path(temp_dir)
            window.projects_path = Path(temp_dir) / "projects.json"
            window._ui_text_scale = 135
            window._ui_button_scale = 155
            window._ui_theme_mode = main.UI_THEME_DARK
            window._write_project_file(window._projects)

            settings = json.loads(
                window.projects_path.read_text(encoding="utf-8")
            )["settings"]
            self.assertEqual(settings[main.UI_TEXT_SCALE_SETTING_KEY], 135)
            self.assertEqual(settings[main.UI_BUTTON_SCALE_SETTING_KEY], 155)
            self.assertEqual(settings[main.UI_THEME_MODE_SETTING_KEY], main.UI_THEME_DARK)

        window.controller.shutdown()
        window.deleteLater()

    def test_account_dialog_hides_server_and_shows_welcome(self):
        client = SimpleNamespace(
            is_logged_in=False,
            username="",
            uses_insecure_http=True,
            login=Mock(),
            logout=Mock(),
        )
        dialog = main.CloudAccountDialog(client)

        self.assertFalse(hasattr(dialog, "server_input"))
        visible_text = "\n".join(
            widget.text()
            for widget_type in (QLabel, QLineEdit, QPushButton)
            for widget in dialog.findChildren(widget_type)
        )
        self.assertNotIn("175.178.184.119", visible_text)
        self.assertNotIn("服务器地址", visible_text)

        client.is_logged_in = True
        client.username = "tester"
        dialog.refresh_status()
        self.assertEqual(dialog.status_label.text(), "欢迎你 tester")
        self.assertTrue(dialog.login_form_widget.isHidden())
        dialog.deleteLater()

    def test_responsive_desktop_layout_at_minimum_window_size(self):
        window = main.MainWindow()
        window._preview_ui_scale(100, 100, main.UI_THEME_DARK)
        window.resize(1180, 780)
        window.stack.setCurrentWidget(window.home_page)
        window.show()
        QApplication.processEvents()
        wide_home_rows = {
            window.home_page.actions_layout.itemAt(index).geometry().y()
            for index in range(window.home_page.actions_layout.count())
        }
        self.assertEqual(len(wide_home_rows), 1)

        window.resize(main.MIN_WINDOW_WIDTH, main.MIN_WINDOW_HEIGHT)
        window.stack.setCurrentWidget(window.home_page)
        QApplication.processEvents()

        self.assertEqual(window.size().width(), 600)
        self.assertEqual(window.size().height(), 480)
        self.assertFalse(window.home_page.title_label.wordWrap())
        available = window.home_page.actions_widget.width()
        required = window.home_page.actions_layout.sizeHint().width()
        home_rows = {
            window.home_page.actions_layout.itemAt(index).geometry().y()
            for index in range(window.home_page.actions_layout.count())
        }
        self.assertEqual(len(home_rows) > 1, required > available)

        window.stack.setCurrentWidget(window.scan_page)
        QApplication.processEvents()
        self.assertEqual(
            window.scan_page.scan_button.geometry().y(),
            window.scan_page.title_label.geometry().y(),
        )

        window.stack.setCurrentWidget(window.terminal_page)
        QApplication.processEvents()
        self.assertGreaterEqual(window.terminal_page.splitter.width(), 1)
        self.assertFalse(window.terminal_page.device_label.wordWrap())
        self.assertNotIn(
            "发送模式",
            [label.text() for label in window.terminal_page.findChildren(QLabel)],
        )
        self.assertTrue(window.terminal_page.responsive_header.is_stacked)
        command_row = window.terminal_page.command_rows[0]
        self.assertLessEqual(
            abs(command_row.mode_box.geometry().y() - command_row.delete_button.geometry().y()),
            1,
        )
        self.assertEqual(
            window.terminal_page.command_scroll.horizontalScrollBarPolicy(),
            Qt.ScrollBarAsNeeded,
        )

        window.controller.shutdown()
        window.deleteLater()

    def test_hachi_codes_select_and_save_random_startup_mode(self):
        window = main.MainWindow()

        for code, expected_fast, random_duration in (
            ("hajimi", True, 345),
            ("haqi", False, 2345),
        ):
            with (
                patch.object(main.QInputDialog, "getText", return_value=(code, True)),
                patch.object(
                    main,
                    "random_startup_animation_ms",
                    return_value=random_duration,
                ),
                patch.object(
                    window,
                    "save_project_configs",
                    return_value=True,
                ) as save,
                patch.object(main.QMessageBox, "information") as information,
            ):
                window.configure_startup_animation()
            self.assertEqual(window._startup_animation_fast, expected_fast)
            self.assertEqual(window._startup_animation_ms, random_duration)
            save.assert_called_once_with(show_feedback=False)
            self.assertEqual(information.call_args.args[2], "哈气成功")

        with (
            patch.object(main.QInputDialog, "getText", return_value=("wrong", True)),
            patch.object(window, "save_project_configs") as save,
            patch.object(main.QMessageBox, "warning") as warning,
        ):
            window.configure_startup_animation()
        save.assert_not_called()
        self.assertEqual(warning.call_args.args[2], "哈气失败")

        window.controller.shutdown()
        window.deleteLater()

    def test_startup_duration_random_ranges_and_mode_round_trip(self):
        self.assertEqual(
            main.normalize_startup_animation_ms(None),
            main.STARTUP_ANIMATION_DEFAULT_MS,
        )
        self.assertEqual(
            main.normalize_startup_animation_ms("invalid"),
            main.STARTUP_ANIMATION_DEFAULT_MS,
        )

        with patch.object(main.random, "randint", side_effect=[777, 4321]) as randint:
            self.assertEqual(main.random_startup_animation_ms(True), 777)
            self.assertEqual(main.random_startup_animation_ms(False), 4321)
        self.assertEqual(
            randint.call_args_list[0].args,
            (main.STARTUP_ANIMATION_MIN_MS, main.STARTUP_ANIMATION_FAST_MAX_MS),
        )
        self.assertEqual(
            randint.call_args_list[1].args,
            (main.STARTUP_ANIMATION_MIN_MS, main.STARTUP_ANIMATION_NORMAL_MAX_MS),
        )

        window = main.MainWindow()
        window._startup_animation_fast = True
        with (
            patch.object(Path, "mkdir"),
            patch.object(Path, "write_text") as write_text,
        ):
            window._write_project_file(window._projects)

        exported = json.loads(write_text.call_args.args[0])
        self.assertTrue(
            exported["settings"][main.STARTUP_ANIMATION_FAST_SETTING_KEY]
        )

        window._startup_animation_fast = False
        with (
            patch.object(Path, "exists", return_value=True),
            patch.object(
                Path,
                "read_text",
                return_value=json.dumps(exported, ensure_ascii=False),
            ),
        ):
            loaded_projects = window.load_project_configs()
        self.assertTrue(loaded_projects)
        self.assertTrue(window._startup_animation_fast)

        window.controller.shutdown()
        window.deleteLater()

    def test_startup_page_blocks_until_selected_duration_finishes(self):
        window = main.MainWindow()
        window._startup_animation_ms = main.STARTUP_ANIMATION_SHORT_MS

        with patch.object(window.startup_page, "play_for") as play_for:
            window.start_startup_animation()
        self.assertIs(window.stack.currentWidget(), window.startup_page)
        play_for.assert_called_once_with(main.STARTUP_ANIMATION_SHORT_MS)

        window.on_startup_animation_finished()
        self.assertIs(window.stack.currentWidget(), window.home_page)

        window.controller.shutdown()
        window.deleteLater()

    def test_scan_page_shows_pairing_and_connection_actions(self):
        calls = []
        page = main.ScanPage(
            lambda: None,
            lambda: None,
            lambda address: calls.append(("connect", address)),
            lambda address: calls.append(("pair", address)),
            lambda address: calls.append(("unpair", address)),
            lambda address: calls.append(("enter", address)),
            lambda: calls.append(("disconnect", None)),
        )
        unpaired = main.DeviceRecord("A", "AA:00:00:00:00:01", "-50", object())
        paired = main.DeviceRecord("B", "AA:00:00:00:00:02", "-60", object(), paired=True)

        page.show_devices([unpaired, paired])
        page.set_connected_address(paired.address)

        labels = [label.text() for label in page.findChildren(QLabel)]
        row_buttons = page.findChildren(QPushButton)
        buttons = [button.text() for button in row_buttons]
        self.assertTrue(any("配对: 未配对" in text for text in labels))
        self.assertTrue(any("状态: 已连接" in text and "配对: 已配对" in text for text in labels))
        self.assertIn("配对", buttons)
        self.assertIn("删除配对", buttons)
        self.assertIn("连接", buttons)
        self.assertIn("进入", buttons)
        self.assertIn("断开连接", buttons)

        next(button for button in row_buttons if button.text() == "配对").click()
        next(button for button in row_buttons if button.text() == "删除配对").click()
        enabled_connect = next(
            button for button in row_buttons
            if button.text() == "连接" and button.isEnabled()
        )
        disabled_connect = next(
            button for button in row_buttons
            if button.text() == "连接" and not button.isEnabled()
        )
        enabled_connect.click()
        disabled_connect.click()
        next(button for button in row_buttons if button.text() == "进入").click()
        next(button for button in row_buttons if button.text() == "断开连接").click()
        self.assertEqual(
            calls,
            [
                ("pair", unpaired.address),
                ("unpair", paired.address),
                ("connect", unpaired.address),
                ("enter", paired.address),
                ("disconnect", None),
            ],
        )

        page.deleteLater()

    def test_device_operation_busy_state_is_exclusive(self):
        page = main.ScanPage(
            lambda: None,
            lambda: None,
            lambda _address: None,
            lambda _address: None,
            lambda _address: None,
            lambda _address: None,
            lambda: None,
        )
        first = main.DeviceRecord("A", "AA:00:00:00:00:01", "-50", object())
        second = main.DeviceRecord("B", "AA:00:00:00:00:02", "-60", object())
        page.show_devices([first, second])

        def current_row_buttons():
            buttons = []
            for index in range(page.device_layout.count()):
                row = page.device_layout.itemAt(index).widget()
                if row is not None:
                    buttons.extend(row.findChildren(QPushButton))
            return buttons

        self.assertTrue(page.begin_device_operation("connect", first.address))
        self.assertEqual(page.busy_operation, ("connect", first.address))
        buttons = current_row_buttons()
        connect_busy = next(button for button in buttons if button.text() == "正在连接...")
        self.assertEqual(connect_busy.objectName(), "busyButton")
        self.assertTrue(all(not button.isEnabled() for button in buttons))
        self.assertFalse(page.scan_button.isEnabled())

        self.assertFalse(page.begin_device_operation("pair", second.address))
        self.assertEqual(page.busy_operation, ("connect", first.address))
        self.assertFalse(page.finish_device_operation("pair", second.address))
        self.assertTrue(page.finish_device_operation("connect", first.address))
        self.assertEqual(page.busy_operation, (None, None))
        self.assertTrue(all(button.isEnabled() for button in current_row_buttons()))
        self.assertTrue(page.scan_button.isEnabled())

        self.assertTrue(page.begin_device_operation("pair", second.address))
        buttons = current_row_buttons()
        pair_busy = next(button for button in buttons if button.text() == "正在配对...")
        self.assertEqual(pair_busy.objectName(), "busyButton")
        self.assertTrue(all(not button.isEnabled() for button in buttons))
        self.assertTrue(page.finish_device_operation("pair", second.address))

        page.deleteLater()

    def test_main_window_rejects_concurrent_device_operations_and_unlocks(self):
        window = main.MainWindow()
        first_address = "AA:00:00:00:00:01"
        second_address = "AA:00:00:00:00:02"
        window.controller.stop_scan = Mock()
        window.controller.connect_to = Mock()
        window.controller.pair_device = Mock()
        window.scan_page.show_devices(
            [
                main.DeviceRecord("A", first_address, "-50", object()),
                main.DeviceRecord("B", second_address, "-60", object()),
            ]
        )

        window.connect_device(first_address)
        window.pair_device(second_address)

        window.controller.connect_to.assert_called_once_with(first_address)
        window.controller.pair_device.assert_not_called()
        self.assertEqual(
            window.scan_page.busy_operation,
            ("connect", first_address),
        )

        with patch.object(main.QMessageBox, "critical"):
            window.on_ble_error("连接失败")
        self.assertEqual(window.scan_page.busy_operation, (None, None))

        window.pair_device(second_address)
        window.controller.pair_device.assert_called_once_with(second_address)
        self.assertEqual(window.scan_page.busy_operation, ("pair", second_address))
        window.on_pairing_changed(second_address, True, "配对成功")
        self.assertEqual(window.scan_page.busy_operation, (None, None))

        window.controller.shutdown()
        window.deleteLater()

    def test_scan_pair_success_connects_in_place_and_enters_terminal(self):
        window = main.MainWindow()
        record = main.DeviceRecord(
            "A",
            "AA:00:00:00:00:01",
            "-50",
            object(),
        )
        window.controller.stop_scan = Mock()
        window.controller.pair_device = Mock()
        window.controller.connect_to = Mock()
        window.scan_page.show_devices([record])
        window.stack.setCurrentWidget(window.scan_page)

        window.pair_device(record.address)
        window.on_pairing_changed(record.address, True, "配对成功")

        window.controller.pair_device.assert_called_once_with(record.address)
        window.controller.connect_to.assert_called_once_with(record.address)
        self.assertEqual(
            window.scan_page.busy_operation,
            ("connect", record.address),
        )
        self.assertIs(window.stack.currentWidget(), window.scan_page)

        window.on_device_connected(record, "write", "notify")
        self.assertIs(window.stack.currentWidget(), window.scan_page)

        row = window.scan_page.device_layout.itemAt(0).widget()
        row_buttons = row.findChildren(QPushButton)
        connect_button = next(button for button in row_buttons if button.text() == "连接")
        enter_button = next(button for button in row_buttons if button.text() == "进入")
        self.assertFalse(connect_button.isEnabled())
        self.assertTrue(enter_button.isEnabled())

        window.controller._is_connected = True
        enter_button.click()
        self.assertIs(window.stack.currentWidget(), window.terminal_page)

        window.controller._is_connected = False
        window.controller.shutdown()
        window.deleteLater()

    def test_terminal_unpair_is_reflected_after_returning_to_scan(self):
        window = main.MainWindow()
        record = main.DeviceRecord(
            "A",
            "AA:00:00:00:00:01",
            "-50",
            object(),
            paired=True,
        )
        window.scan_page.show_devices([record])
        window.on_device_connected(record, "write", "notify")

        window.on_pairing_changed(record.address, False, "已删除配对")
        window.on_device_disconnected(True)
        window.controller.disconnect_from_device = Mock()
        window.disconnect_and_back()

        row = window.scan_page.device_layout.itemAt(0).widget()
        row_buttons = [button.text() for button in row.findChildren(QPushButton)]
        row_labels = [label.text() for label in row.findChildren(QLabel)]
        self.assertIn("配对", row_buttons)
        self.assertNotIn("删除配对", row_buttons)
        self.assertNotIn("进入", row_buttons)
        self.assertTrue(any("配对: 未配对" in text for text in row_labels))
        self.assertIs(window.stack.currentWidget(), window.scan_page)

        window.controller.shutdown()
        window.deleteLater()

    def test_disconnect_and_back_keeps_paired_terminal_enterable(self):
        window = main.MainWindow()
        record = main.DeviceRecord(
            "A",
            "AA:00:00:00:00:01",
            "-50",
            object(),
            paired=True,
        )
        window.scan_page.show_devices([record])
        window.controller._is_connected = True
        window.controller._last_device = record
        window.on_device_connected(record, "write", "notify")
        window.controller.disconnect_from_device = Mock()

        window.disconnect_and_back()
        window.controller._is_connected = False
        window.on_device_disconnected(True)

        row = window.scan_page.device_layout.itemAt(0).widget()
        row_buttons = row.findChildren(QPushButton)
        enter_button = next(button for button in row_buttons if button.text() == "进入")
        connect_button = next(button for button in row_buttons if button.text() == "连接")
        self.assertTrue(enter_button.isEnabled())
        self.assertTrue(connect_button.isEnabled())
        self.assertNotIn(
            "断开连接",
            [button.text() for button in row_buttons],
        )

        enter_button.click()
        self.assertIs(window.stack.currentWidget(), window.terminal_page)
        self.assertTrue(window.terminal_page.reconnect_button.isEnabled())
        self.assertFalse(window.terminal_page.manual_send_button.isEnabled())

        window.controller._last_device = None
        window.controller.shutdown()
        window.deleteLater()

    def test_connect_and_reconnect_stop_scan_updates(self):
        window = main.MainWindow()
        window.controller.stop_scan = Mock()
        window.controller.connect_to = Mock()
        window.controller.reconnect_last = Mock()

        window._scan_running = True
        window.scan_timer.start()
        window.connect_device("AA:00:00:00:00:01")
        self.assertFalse(window._scan_running)
        self.assertFalse(window.scan_timer.isActive())
        window.controller.stop_scan.assert_called()
        window.controller.connect_to.assert_called_once_with("AA:00:00:00:00:01")

        window._scan_running = True
        window.scan_timer.start()
        window.reconnect_device()
        self.assertFalse(window._scan_running)
        self.assertFalse(window.scan_timer.isActive())
        window.controller.reconnect_last.assert_called_once_with()

        window.controller.shutdown()
        window.deleteLater()

    def test_pair_and_unpair_update_cached_state(self):
        controller = main.BleController()
        record = main.DeviceRecord("A", "AA:00:00:00:00:01", "-50", object())
        controller._devices[record.address] = record
        FakeBleakClient.instances.clear()

        with (
            patch.object(main, "BleakClient", FakeBleakClient),
            patch.object(controller, "_pair_windows", new=AsyncMock()) as pair_windows,
        ):
            asyncio.run(controller._pair(record.address))
            self.assertTrue(record.paired)
            pair_windows.assert_awaited_once_with(record)

            asyncio.run(controller._unpair(record.address))
            self.assertFalse(record.paired)
            self.assertTrue(FakeBleakClient.instances[-1].unpaired)

        controller.shutdown()

    def test_passkey_prompt_accepts_leading_zero_pin(self):
        from winrt.windows.devices.enumeration import DevicePairingKinds

        controller = main.BleController()
        record = main.DeviceRecord("A", "AA:00:00:00:00:01", "-50", object())
        args = FakePairingArgs(DevicePairingKinds.PROVIDE_PIN)
        deferral = FakeDeferral()

        def provide_pin(prompt):
            self.assertEqual(prompt.kind, "provide_pin")
            prompt.response.set_result("001234")

        controller.pairing_prompt.connect(provide_pin)
        asyncio.run(controller._handle_pairing_request(record, args, deferral))

        args.accept_with_pin.assert_called_once_with("001234")
        deferral.complete.assert_called_once_with()
        controller.shutdown()

    def test_passkey_match_requires_user_confirmation(self):
        from winrt.windows.devices.enumeration import DevicePairingKinds

        controller = main.BleController()
        record = main.DeviceRecord("A", "AA:00:00:00:00:01", "-50", object())
        args = FakePairingArgs(DevicePairingKinds.CONFIRM_PIN_MATCH, pin="654321")
        deferral = FakeDeferral()

        def confirm_pin(prompt):
            self.assertEqual(prompt.pin, "654321")
            prompt.response.set_result(True)

        controller.pairing_prompt.connect(confirm_pin)
        asyncio.run(controller._handle_pairing_request(record, args, deferral))

        args.accept.assert_called_once_with()
        deferral.complete.assert_called_once_with()
        controller.shutdown()

    def test_display_passkey_is_accepted_and_forwarded_to_ui(self):
        from winrt.windows.devices.enumeration import DevicePairingKinds

        controller = main.BleController()
        record = main.DeviceRecord("A", "AA:00:00:00:00:01", "-50", object())
        args = FakePairingArgs(DevicePairingKinds.DISPLAY_PIN, pin="123456")
        deferral = FakeDeferral()
        prompts = []
        controller.pairing_prompt.connect(prompts.append)

        asyncio.run(controller._handle_pairing_request(record, args, deferral))

        args.accept.assert_called_once_with()
        self.assertEqual(prompts[0].kind, "display_pin")
        self.assertEqual(prompts[0].pin, "123456")
        deferral.complete.assert_called_once_with()
        controller.shutdown()

    def test_main_window_returns_passkey_from_input_dialog(self):
        window = main.MainWindow()
        prompt_response = main.concurrent.futures.Future()
        prompt = main.PairingPrompt(
            device_name="A",
            address="AA:00:00:00:00:01",
            kind="provide_pin",
            response=prompt_response,
        )

        with patch.object(main.QInputDialog, "getText", return_value=("000000", True)):
            window.on_pairing_prompt(prompt)

        self.assertEqual(prompt_response.result(), "000000")
        window.controller.shutdown()
        window.deleteLater()

    def test_connect_refreshes_gatt_services_and_retries_without_cache(self):
        controller = main.BleController()
        original_device = object()
        refreshed_device = object()
        record = main.DeviceRecord(
            "A",
            "AA:00:00:00:00:01",
            "-50",
            original_device,
            paired=True,
        )
        controller._devices[record.address] = record
        FakeGattClient.instances.clear()
        FakeGattClient.service_batches = [
            [FakeCharacteristic("00001800-0000-1000-8000-00805f9b34fb", ["read"])],
            [FakeCharacteristic("0000fff2-0000-1000-8000-00805f9b34fb", ["write"])],
        ]

        with (
            patch.object(main, "BleakClient", FakeGattClient),
            patch.object(
                main.BleakScanner,
                "find_device_by_address",
                new=AsyncMock(return_value=refreshed_device),
            ) as find_device,
            patch.object(
                controller,
                "_read_pairing_state",
                new=AsyncMock(return_value=True),
            ),
            patch.object(main.asyncio, "sleep", new=AsyncMock()),
        ):
            asyncio.run(controller._connect(record.address))

        self.assertEqual(len(FakeGattClient.instances), 2)
        self.assertFalse(FakeGattClient.instances[0].is_connected)
        self.assertTrue(FakeGattClient.instances[1].is_connected)
        self.assertEqual(
            FakeGattClient.instances[0].options.get("winrt"),
            {"use_cached_services": False},
        )
        self.assertTrue(FakeGattClient.instances[0].options.get("pair"))
        find_device.assert_awaited_once_with(record.address, timeout=3.0)
        self.assertIs(record.device, refreshed_device)
        self.assertTrue(controller.is_connected)
        self.assertEqual(controller._write_char.uuid, "0000fff2-0000-1000-8000-00805f9b34fb")

        controller.shutdown()

    def test_stop_scan_cancels_the_inflight_scan(self):
        controller = main.BleController()
        future = Mock()
        future.done.return_value = False
        controller._scan_future = future

        controller.stop_scan()

        future.cancel.assert_called_once_with()
        controller.shutdown()

    def test_terminal_pairing_buttons_follow_device_state(self):
        window = main.MainWindow()
        record = main.DeviceRecord("A", "AA:00:00:00:00:01", "-50", object(), paired=True)

        window.terminal_page.set_connection_info(record, "write", "notify")
        self.assertFalse(window.terminal_page.pair_button.isEnabled())
        self.assertTrue(window.terminal_page.unpair_button.isEnabled())
        self.assertIn("已配对", window.terminal_page.device_label.text())

        window.terminal_page.set_pairing_state(False)
        self.assertTrue(window.terminal_page.pair_button.isEnabled())
        self.assertFalse(window.terminal_page.unpair_button.isEnabled())
        self.assertIn("未配对", window.terminal_page.device_label.text())

        window.controller.shutdown()
        window.deleteLater()

    def test_terminal_disconnect_stays_on_terminal_page(self):
        window = main.MainWindow()
        window.stack.setCurrentWidget(window.terminal_page)
        window.terminal_page.set_connection_state(True, can_reconnect=False)
        window.controller.disconnect_from_device = Mock()
        window.controller._is_connected = True

        connection_row = window.terminal_page.top_action_row.flow_layout
        self.assertLess(
            connection_row.indexOf(window.terminal_page.disconnect_button),
            connection_row.indexOf(window.terminal_page.pair_button),
        )
        window.terminal_page.disconnect_button.click()

        window.controller.disconnect_from_device.assert_called_once_with()
        self.assertIs(window.stack.currentWidget(), window.terminal_page)
        self.assertFalse(window.terminal_page.disconnect_button.isEnabled())
        self.assertFalse(window.terminal_page.manual_send_button.isEnabled())

        window.controller._is_connected = False
        window.controller.shutdown()
        window.deleteLater()

    def test_every_button_flashes_after_mouse_click(self):
        window = main.MainWindow()
        button = QPushButton("Feedback test", window)
        button.resize(140, 40)
        button.show()
        QApplication.processEvents()

        QTest.mouseClick(button, Qt.LeftButton)
        QApplication.processEvents()
        self.assertTrue(button.property("clickFlash"))

        QTest.qWait(220)
        QApplication.processEvents()
        self.assertFalse(button.property("clickFlash"))

        window.controller.shutdown()
        window.deleteLater()

    def test_primary_button_text_is_white_in_every_state(self):
        window = main.MainWindow()
        style_sheet = window.styleSheet()
        selectors = (
            "QPushButton:default",
            "QPushButton#accentButton",
            "QPushButton#accentButton:hover",
            "QPushButton#accentButton:pressed",
            "QPushButton#accentButton:focus",
            'QPushButton#accentButton[clickFlash="true"]',
        )
        for selector in selectors:
            block_start = style_sheet.index(selector)
            block_end = style_sheet.index("}", block_start)
            self.assertIn("color: #FFFFFF;", style_sheet[block_start:block_end])
        busy_start = style_sheet.index("QPushButton#busyButton:disabled")
        busy_end = style_sheet.index("}", busy_start)
        self.assertIn("color: #161616;", style_sheet[busy_start:busy_end])

        self.assertNotIn("QScrollArea#deviceScroll QWidget", style_sheet)

        compact_focus = 'QPushButton#accentButton[compact="true"]:focus'
        block_start = style_sheet.index(compact_focus)
        block_end = style_sheet.index("}", block_start)
        self.assertIn("padding: 1px 8px;", style_sheet[block_start:block_end])

        window.controller.shutdown()
        window.deleteLater()


    def test_tx_log_options_control_timestamp_hex_and_utf8(self):
        hex_only = main.TxLogOptions(
            show_timestamp=False,
            show_hex=True,
            show_utf8=False,
        )
        self.assertEqual(
            main.format_tx_log(b"A", "12:34:56.789", hex_only),
            "TX  HEX: 41",
        )

        both = main.TxLogOptions(
            show_timestamp=True,
            show_hex=True,
            show_utf8=True,
        )
        self.assertEqual(
            main.format_tx_log(b"A", "12:34:56.789", both),
            f"[12:34:56.789] TX  HEX: 41{main.LOG_SECTION_SEPARATOR}UTF8: A",
        )

        utf8_only = main.TxLogOptions(
            show_timestamp=True,
            show_hex=False,
            show_utf8=True,
        )
        self.assertEqual(
            main.format_tx_log(b"A", "12:34:56.789", utf8_only),
            "[12:34:56.789] TX  UTF8: A",
        )

        self.assertEqual(
            main.format_rx_log(b"A", "12:34:56.789", hex_only),
            "RX  HEX: 41",
        )
        self.assertEqual(
            main.format_rx_log(b"A", "12:34:56.789", both),
            f"[12:34:56.789] RX  HEX: 41{main.LOG_SECTION_SEPARATOR}UTF8: A",
        )
        self.assertEqual(
            main.format_rx_log(b"A", "12:34:56.789", utf8_only),
            "[12:34:56.789] RX  UTF8: A",
        )

    def test_utf8_log_escapes_control_and_invalid_bytes_for_complete_copy(self):
        payload = b"\x05\x00A\r\n\t\xff\xe4\xb8\xad"

        formatted = main.format_bytes(payload, show_hex=True, show_utf8=True)

        self.assertEqual(
            formatted,
            (
                "HEX: 05 00 41 0D 0A 09 FF E4 B8 AD"
                f"{main.LOG_SECTION_SEPARATOR}"
                r"UTF8: \x05\x00A\r\n\t\xff中"
            ),
        )
        self.assertNotIn("\x00", formatted)

    def test_log_widget_plain_text_contains_full_payload_after_nul_byte(self):
        message = main.format_rx_log(
            b"\x05\x00\x00\xffOFF",
            "12:34:56.789",
            main.TxLogOptions(True, True, True),
        )
        log_output = QPlainTextEdit()
        cursor = QTextCursor(log_output.document())

        cursor.insertText(message)

        plain_text = log_output.toPlainText()
        self.assertEqual(plain_text, message)
        self.assertIn(r"UTF8: \x05\x00\x00\xffOFF", plain_text)
        self.assertNotIn("\x00", plain_text)
        log_output.selectAll()
        self.assertEqual(log_output.textCursor().selectedText(), message)
        log_output.copy()
        QApplication.processEvents()
        self.assertEqual(QApplication.clipboard().text(), message)
        log_output.deleteLater()

    def test_receive_notifications_use_current_global_options(self):
        controller = main.BleController()
        logs = []
        controller.log_message.connect(
            lambda message, tag: logs.append((message, tag))
        )

        with patch.object(controller, "_now", return_value="12:34:56.789"):
            controller.set_log_options(main.TxLogOptions(False, True, False))
            controller._handle_notification(None, bytearray(b"A"))
            controller.set_log_options(main.TxLogOptions(True, False, True))
            controller._handle_notification(None, bytearray(b"B"))

        self.assertEqual(
            logs,
            [
                ("RX  HEX: 41", "rx"),
                ("[12:34:56.789] RX  UTF8: B", "rx"),
            ],
        )
        controller.shutdown()

    def test_custom_command_row_has_no_log_option_checkboxes(self):
        dispatch = Mock(return_value=True)
        row = main.CommandRow(
            dispatch,
            Mock(),
            main.CommandConfig(mode="UTF-8", interval_ms=1000, content="A"),
        )
        row.set_connected(True)

        self.assertEqual(row.findChildren(QCheckBox), [])
        row._handle_send()

        dispatch.assert_called_once_with(b"A", False)
        row.deleteLater()

    def test_command_fields_and_mode_selectors_are_compact(self):
        row = main.CommandRow(Mock(return_value=True), Mock())
        row.apply_ui_scale(100, 100)

        self.assertEqual(row.content_input.width(), 188)
        self.assertEqual(row.content_input.minimumWidth(), 188)
        self.assertEqual(row.content_input.maximumWidth(), 188)
        expected_interval_width = (
            row.interval_spin.fontMetrics().horizontalAdvance("99999") + 18
        )
        self.assertEqual(row.interval_spin.width(), expected_interval_width)
        self.assertLess(row.interval_spin.width(), 88)
        self.assertEqual(
            row.mode_box.width(),
            main.compact_mode_selector_width(row.mode_box, 100),
        )
        self.assertLess(row.mode_box.width(), 70)
        self.assertGreaterEqual(row.refresh_minimum_width(), row.content_input.width())

        callbacks = [lambda *_args: None for _ in range(13)]
        page = main.TerminalPage(*callbacks)
        page.set_ui_scale(100, 100)
        self.assertEqual(
            page.mode_box.width(),
            main.compact_mode_selector_width(page.mode_box, 100),
        )
        self.assertLess(page.mode_box.width(), 89)

        row.deleteLater()
        page.deleteLater()

    def test_command_timer_supports_zero_minimum_and_long_intervals(self):
        dispatch_one = Mock(return_value=True)
        dispatch_two = Mock(return_value=True)
        first = main.CommandRow(
            dispatch_one,
            Mock(),
            main.CommandConfig(mode="UTF-8", interval_ms=10, content="A"),
        )
        second = main.CommandRow(
            dispatch_two,
            Mock(),
            main.CommandConfig(mode="UTF-8", interval_ms=20, content="B"),
        )
        first.set_connected(True)
        second.set_connected(True)

        first.interval_spin.setText("0")
        with patch.object(main.QMessageBox, "information"):
            first._toggle_timer()
        self.assertFalse(first.timer.isActive())
        dispatch_one.assert_not_called()

        first.interval_spin.setText("9999999999999")
        first._toggle_timer()
        second._toggle_timer()
        self.assertTrue(first.timer.isActive())
        self.assertTrue(second.timer.isActive())
        self.assertEqual(first._timer_interval_ms, 9_999_999_999_999)
        self.assertEqual(first._timer_chunk_ms, first.QT_TIMER_MAX_MS)
        self.assertEqual(first.to_config().interval_ms, 9_999_999_999_999)

        first.stop_timer()
        second.stop_timer()
        first.deleteLater()
        second.deleteLater()

    def test_terminal_global_log_options_drive_manual_and_custom_sends(self):
        window = main.MainWindow()
        options = main.TxLogOptions(
            show_timestamp=False,
            show_hex=True,
            show_utf8=False,
        )
        window.terminal_page.set_tx_log_options(options)
        self.assertEqual(window.controller._log_options, options)

        global_checkboxes = [
            checkbox
            for checkbox in window.terminal_page.findChildren(QCheckBox)
            if checkbox.objectName() == "globalLogOptionCheckBox"
        ]
        self.assertEqual(
            [checkbox.text() for checkbox in global_checkboxes],
            ["时间", "HEX", "UTF-8", "滚动"],
        )
        self.assertEqual(window.terminal_page.get_tx_log_options(), options)

        window.controller._is_connected = True
        window.controller.send_payload = Mock()
        window.terminal_page.load_command_configs(
            [main.CommandConfig(mode="UTF-8", interval_ms=1000, content="A")]
        )
        window.terminal_page.set_connection_state(True, can_reconnect=False)

        window.dispatch_payload(b"M", False)
        window.terminal_page.command_rows[0]._handle_send()
        window.terminal_page.command_rows[0]._handle_timer_timeout()

        calls = window.controller.send_payload.call_args_list
        self.assertEqual(calls[0].args, (b"M", options))
        self.assertEqual(calls[1].args, (b"A", options))
        self.assertEqual(calls[2].args, (b"A", options))

        window.controller._is_connected = False
        window.controller.shutdown()
        window.deleteLater()

    def test_global_log_options_export_import_and_old_command_formats(self):
        window = main.MainWindow()
        commands_path = (Path.cwd() / ".omx" / "test-commands-roundtrip.txt").resolve()
        commands_path.unlink(missing_ok=True)
        window.commands_path = commands_path
        try:
            expected = main.CommandConfig(
                mode="UTF-8",
                interval_ms=750,
                content="hello",
            )
            expected_options = main.TxLogOptions(
                show_timestamp=False,
                show_hex=True,
                show_utf8=False,
            )
            window.terminal_page.load_command_configs([expected])
            window.terminal_page.set_tx_log_options(expected_options)

            with (
                patch.object(main.QMessageBox, "information"),
                patch.object(
                    main.QFileDialog,
                    "getSaveFileName",
                    return_value=(str(commands_path), "WZH BLE命令列表 (*.txt)"),
                ),
            ):
                window.export_commands()

            item_type, payload = main.decode_document(
                commands_path.read_text(encoding="utf-8"),
                "COMMAND_LIST",
            )
            self.assertEqual(item_type, "COMMAND_LIST")
            self.assertEqual(payload["displayOptions"], {
                "showTimestamp": False,
                "showHex": True,
                "showUtf8": False,
            })
            self.assertEqual(payload["commands"][0]["content"], "hello")

            window.terminal_page.load_command_configs([])
            window.terminal_page.set_tx_log_options(main.TxLogOptions())
            window.load_commands(show_feedback=False, show_missing=False)
            loaded = window.terminal_page.get_command_configs()
            self.assertEqual(len(loaded), 1)
            self.assertEqual(loaded[0].mode, expected.mode)
            self.assertEqual(loaded[0].interval_ms, expected.interval_ms)
            self.assertEqual(loaded[0].content, expected.content)
            self.assertFalse(hasattr(loaded[0], "label"))
            self.assertEqual(
                window.terminal_page.get_tx_log_options(),
                expected_options,
            )

            commands_path.write_text(
                "UTF-8\t500\t0\t0\t1\tlegacy-six-column",
                encoding="utf-8",
            )
            window.load_commands(show_feedback=False, show_missing=False)
            legacy_loaded = window.terminal_page.get_command_configs()
            self.assertEqual(len(legacy_loaded), 1)
            self.assertEqual(legacy_loaded[0].mode, "UTF-8")
            self.assertEqual(legacy_loaded[0].interval_ms, 500)
            self.assertEqual(legacy_loaded[0].content, "legacy-six-column")
            self.assertEqual(
                window.terminal_page.get_tx_log_options(),
                main.TxLogOptions(False, False, True),
            )

            commands_path.write_text(
                "UTF-8\t500\tlegacy-three-column",
                encoding="utf-8",
            )
            window.load_commands(show_feedback=False, show_missing=False)
            self.assertEqual(
                window.terminal_page.get_tx_log_options(),
                main.TxLogOptions(),
            )
        finally:
            commands_path.unlink(missing_ok=True)

        window.controller.shutdown()
        window.deleteLater()
    def test_log_timestamp_and_separator_use_vivid_colors(self):
        window = main.MainWindow()
        window._preview_ui_scale(100, 100, main.UI_THEME_LIGHT)
        message = (
            f"[12:34:56.789] TX  HEX: 41"
            f"{main.LOG_SECTION_SEPARATOR}UTF8: A"
        )

        window.terminal_page.add_log(message, "tx")

        self.assertEqual(window.terminal_page.log_output.toPlainText(), message)
        fragments = []
        block = window.terminal_page.log_output.document().firstBlock()
        iterator = block.begin()
        while not iterator.atEnd():
            fragment = iterator.fragment()
            if fragment.isValid():
                fragments.append(
                    (
                        fragment.text(),
                        fragment.charFormat().foreground().color().name().upper(),
                    )
                )
            iterator += 1

        timestamp_color = next(
            color for text, color in fragments if text == "[12:34:56.789]"
        )
        separator_color = next(
            color for text, color in fragments if text == main.LOG_SECTION_SEPARATOR
        )
        tx_color = next(
            color for text, color in fragments if "TX  HEX: 41" in text
        )
        tx_utf8_color = next(
            color for text, color in fragments if text == "UTF8: A"
        )
        self.assertEqual(timestamp_color, main.LOG_TIMESTAMP_COLOR)
        self.assertEqual(separator_color, main.LOG_SEPARATOR_COLOR)
        self.assertEqual(tx_color, main.LOG_TX_COLOR)
        self.assertEqual(tx_utf8_color, main.LOG_TX_UTF8_COLOR)

        rx_message = (
            f"[12:34:56.790] RX  HEX: 42"
            f"{main.LOG_SECTION_SEPARATOR}UTF8: B"
        )
        window.terminal_page.add_log(rx_message, "rx")
        rx_fragments = []
        block = window.terminal_page.log_output.document().lastBlock()
        iterator = block.begin()
        while not iterator.atEnd():
            fragment = iterator.fragment()
            if fragment.isValid():
                rx_fragments.append(
                    (
                        fragment.text(),
                        fragment.charFormat().foreground().color().name().upper(),
                    )
                )
            iterator += 1
        self.assertEqual(
            next(color for text, color in rx_fragments if "RX  HEX: 42" in text),
            main.LOG_RX_COLOR,
        )
        self.assertEqual(
            next(color for text, color in rx_fragments if text == "UTF8: B"),
            main.LOG_RX_UTF8_COLOR,
        )

        window.terminal_page.clear_logs()
        window._preview_ui_scale(100, 100, main.UI_THEME_DARK)
        window.terminal_page.add_log(message, "tx")
        dark_fragments = []
        block = window.terminal_page.log_output.document().firstBlock()
        iterator = block.begin()
        while not iterator.atEnd():
            fragment = iterator.fragment()
            if fragment.isValid():
                dark_fragments.append(
                    (
                        fragment.text(),
                        fragment.charFormat().foreground().color().name().upper(),
                    )
                )
            iterator += 1
        self.assertEqual(
            next(color for text, color in dark_fragments if "TX  HEX: 41" in text),
            main.DESKTOP_THEMES[main.UI_THEME_DARK].log_tx,
        )
        self.assertEqual(
            next(color for text, color in dark_fragments if text == "UTF8: A"),
            main.DESKTOP_THEMES[main.UI_THEME_DARK].log_tx_utf8,
        )
        self.assertEqual(window.terminal_page.log_output.toPlainText(), message)

        window.controller.shutdown()
        window.deleteLater()

    def test_share_log_file_contains_current_log_and_copies_file(self):
        window = main.MainWindow()
        record = main.DeviceRecord(
            "测试:/设备",
            "AA:00:00:00:00:01",
            "-50",
            object(),
        )
        window.terminal_page.set_connection_info(record, "write", "notify")
        window.terminal_page.add_log("TX  UTF8: 你好", "tx")
        window.terminal_page.add_log("RX  HEX: 41", "rx")
        window.terminal_page.add_log("连接状态正常", "sys")
        self.assertTrue(window.terminal_page.share_log_button.isEnabled())

        with tempfile.TemporaryDirectory() as temp_dir:
            window.logs_dir = Path(temp_dir)
            share_dir = window.logs_dir / main.SHARE_LOG_DIR_NAME
            share_dir.mkdir(parents=True)
            old_file = share_dir / "old.txt"
            old_file.write_text("old", encoding="utf-8")
            old_time = main.time.time() - main.SHARE_LOG_MAX_AGE_SECONDS - 10
            os.utime(old_file, (old_time, old_time))

            path = window._create_shared_log_file()
            self.assertIsNotNone(path)
            self.assertFalse(old_file.exists())
            self.assertNotIn(":", path.name)
            self.assertNotIn("/", path.name)
            self.assertEqual(
                path.read_text(encoding="utf-8"),
                "TX  UTF8: 你好\nRX  HEX: 41\n连接状态正常",
            )

            with (
                patch.object(main, "reveal_file_in_explorer", return_value=True) as reveal,
                patch.object(main.QMessageBox, "information"),
            ):
                window.copy_and_reveal_logs()
            reveal.assert_called_once()
            clipboard_urls = QApplication.clipboard().mimeData().urls()
            self.assertEqual(len(clipboard_urls), 1)
            self.assertTrue(Path(clipboard_urls[0].toLocalFile()).is_file())

            with (
                patch.object(main, "reveal_file_in_explorer", return_value=False),
                patch.object(main.QMessageBox, "warning") as warning,
            ):
                self.assertFalse(window._copy_and_reveal_shared_file(path))
            warning.assert_called_once()
            self.assertIn(str(path), warning.call_args.args[2])

        window.terminal_page.clear_logs()
        self.assertFalse(window.terminal_page.share_log_button.isEnabled())
        window.controller.shutdown()
        window.deleteLater()

    def test_incoming_log_preserves_current_text_selection(self):
        window = main.MainWindow()
        output = window.terminal_page.log_output
        window.terminal_page.add_log("first complete log", "rx")
        cursor = output.textCursor()
        cursor.setPosition(0)
        cursor.setPosition(5, main.QTextCursor.MoveMode.KeepAnchor)
        output.setTextCursor(cursor)

        window.terminal_page.add_log("second complete log", "rx")

        current = output.textCursor()
        self.assertEqual(current.selectedText(), "first")
        self.assertIn("first complete log", output.toPlainText())
        self.assertIn("second complete log", output.toPlainText())

        window.controller.shutdown()
        window.deleteLater()

    def test_log_auto_scroll_checkbox_defaults_on_and_can_be_disabled(self):
        callbacks = [lambda *_args: None for _ in range(13)]
        page = main.TerminalPage(*callbacks)
        checkbox = page.auto_scroll_checkbox

        self.assertEqual(checkbox.text(), "滚动")
        self.assertTrue(checkbox.isChecked())
        with patch.object(page, "_scroll_log_to_bottom") as scroll:
            page.add_log("auto scroll log", "rx")
        scroll.assert_called_once()

        checkbox.setChecked(False)
        with patch.object(page, "_scroll_log_to_bottom") as scroll:
            page.add_log("stay at current position", "rx")
        scroll.assert_not_called()

        page.deleteLater()

if __name__ == "__main__":
    unittest.main()
