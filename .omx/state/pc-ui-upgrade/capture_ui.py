from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[3]
SITE_PACKAGES = ROOT / ".venv" / "Lib" / "site-packages"
sys.path[:0] = [str(ROOT), str(SITE_PACKAGES)]

from PySide6.QtWidgets import QApplication

import main


def flush(app: QApplication) -> None:
    for _ in range(5):
        app.processEvents()


def save_window(app: QApplication, window: main.MainWindow, path: Path) -> None:
    flush(app)
    if not window.grab().save(str(path)):
        raise RuntimeError(f"Unable to save screenshot: {path}")


def run() -> None:
    output_dir = Path(__file__).resolve().parent / "screenshots"
    output_dir.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    main.configure_application(app)
    window = main.MainWindow()
    window._startup_animation_started = True
    window.startup_page.stop()
    window.resize(1180, 780)
    window.show()

    devices = [
        main.DeviceRecord("TLG-DE26-LAB-01", "AF:42:00:00:88:88", "-54", object(), True),
        main.DeviceRecord("BLE-SENSOR-ENGINEERING-LONG-NAME", "B4:10:7B:31:2A:90", "-68", object()),
        main.DeviceRecord("无名称测试设备", "90:FD:9F:01:02:03", "-79", object()),
    ]
    commands = [
        main.CommandConfig("字符串", 1110, "APP+LOG=0x000D2D7E-1"),
        main.CommandConfig("HEX", 2500, "AA 55 00 10 FF"),
        main.CommandConfig("字符串", 1500, "APP+GETAT=AT+MBAND=?-BAND"),
        main.CommandConfig("UTF-8", 800, "设备状态查询"),
    ]

    for theme in (main.UI_THEME_LIGHT, main.UI_THEME_DARK):
        window._preview_ui_scale(100, 100, theme)

        window.show_home()
        window.stack.setCurrentWidget(window.home_page)
        save_window(app, window, output_dir / f"{theme}_home.png")

        window.scan_page.set_project_info(
            "项目 DE26 - 工程验证",
            "扫描结果按 RSSI 排序；可用名称或 MAC 快速过滤。",
            "没有扫描到匹配设备。",
        )
        window.scan_page.show_devices(devices)
        window.stack.setCurrentWidget(window.scan_page)
        save_window(app, window, output_dir / f"{theme}_scan.png")

        window.terminal_page.set_connection_info(
            devices[0],
            "0000ffe1-0000-1000-8000-00805f9b34fb",
            "0000ffe1-0000-1000-8000-00805f9b34fb",
        )
        window.terminal_page.load_command_configs(commands)
        if not window.terminal_page.current_log_text():
            window.terminal_page.add_log("[10:01:17.923] TX  HEX: AA 55 01 FF │ UTF8: 测试发送", "tx")
            window.terminal_page.add_log("[10:01:18.104] RX  HEX: 10 02 7E 00 │ UTF8: 设备回复", "rx")
            window.terminal_page.add_log("[10:01:18.220] 已连接设备并启用通知", "sys")
            window.terminal_page.add_log("[10:01:19.002] 校验失败：响应长度不足", "err")
        window.stack.setCurrentWidget(window.terminal_page)
        save_window(app, window, output_dir / f"{theme}_terminal.png")

        dialog = main.UiSettingsDialog(
            100,
            100,
            theme,
            lambda *_values: None,
            window,
        )
        dialog.show()
        flush(app)
        if not dialog.grab().save(str(output_dir / f"{theme}_settings.png")):
            raise RuntimeError("Unable to save settings screenshot")
        dialog.close()

        window.resize(main.MIN_WINDOW_WIDTH, main.MIN_WINDOW_HEIGHT)
        window.stack.setCurrentWidget(window.terminal_page)
        save_window(app, window, output_dir / f"{theme}_terminal_600x480.png")
        window.resize(1180, 780)

    window.controller.shutdown()
    window.close()
    flush(app)


if __name__ == "__main__":
    run()
