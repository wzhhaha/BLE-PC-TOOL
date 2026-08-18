import asyncio
import json
import os
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QCheckBox, QLabel, QPlainTextEdit, QPushButton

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

    def test_topmost_button_is_beside_outer_home_title(self):
        window = main.MainWindow()

        topmost_index = window.home_page.title_layout.indexOf(
            window.home_page.topmost_button
        )
        title_index = window.home_page.title_layout.indexOf(
            next(
                label
                for label in window.home_page.findChildren(QLabel)
                if label.objectName() == "titleLabel"
            )
        )
        self.assertEqual(window.home_page.hachi_button.text(), "哈气")
        self.assertEqual(topmost_index, title_index + 1)
        self.assertEqual(
            window.home_page.actions_layout.indexOf(window.home_page.topmost_button),
            -1,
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

        top_bar = window.terminal_page.layout().itemAt(0).layout()
        self.assertLess(
            top_bar.indexOf(window.terminal_page.disconnect_button),
            top_bar.indexOf(window.terminal_page.pair_button),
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
            "QPushButton#busyButton:disabled",
        )
        for selector in selectors:
            block_start = style_sheet.index(selector)
            block_end = style_sheet.index("}", block_start)
            self.assertIn("color: #FFFFFF;", style_sheet[block_start:block_end])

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
        self.assertEqual(timestamp_color, main.LOG_TIMESTAMP_COLOR)
        self.assertEqual(separator_color, main.LOG_SEPARATOR_COLOR)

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
