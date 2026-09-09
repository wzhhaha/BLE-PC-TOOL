from __future__ import annotations

import asyncio
import codecs
import concurrent.futures
import ctypes
import json
import logging
import os
import random
import re
import sys
import threading
import time
from ctypes import wintypes
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable, TextIO
from uuid import uuid4

try:
    import winreg
except ImportError:  # pragma: no cover - non-Windows development hosts.
    winreg = None

from PySide6.QtCore import (
    QEvent,
    QMimeData,
    QObject,
    QPoint,
    QRect,
    QRegularExpression,
    QSize,
    Qt,
    QTimer,
    QUrl,
    Signal,
)
from PySide6.QtGui import (
    QCloseEvent,
    QColor,
    QCursor,
    QFont,
    QFontDatabase,
    QIcon,
    QRegularExpressionValidator,
    QTextCharFormat,
    QTextCursor,
)
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLayout,
    QLayoutItem,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSplitter,
    QStackedWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from bleak import BleakClient, BleakScanner
from ble_cloud import (
    COMMAND_LIST_MAGIC,
    COMMAND_LIST_MAGIC_V1,
    CloudClient,
    CloudError,
    cloud_mode_to_pc,
    decode_document,
    display_options_from_json,
    display_options_to_json,
    encode_document,
    pc_mode_to_cloud,
)
from windows_share import reveal_file_in_explorer

LOGGER = logging.getLogger(__name__)


APP_VERSION = "V1.2"
APP_NAME_PREFIX = "BLE上位机-下品灵器-南北绿豆"
APP_DISPLAY_NAME = f"{APP_NAME_PREFIX}-{APP_VERSION}"
APP_ICON_RESOURCE = Path("assets") / "app_icon.ico"
SYSTEM_CJK_FONT_RESOURCES = (
    Path("Fonts") / "msyh.ttc",
    Path("Fonts") / "msyhbd.ttc",
    Path("Fonts") / "msyhl.ttc",
)
STARTUP_VIDEO_SHORT_RESOURCE = Path("assets") / "startup_animation_short.mp4"
STARTUP_VIDEO_FULL_RESOURCE = Path("assets") / "startup_animation_full.mp4"
STARTUP_ANIMATION_DEFAULT_MS = 5000
STARTUP_ANIMATION_SHORT_MS = 500
STARTUP_ANIMATION_FULL_MS = 5000
# 启动动画每次启动都会重新随机。hajimi 模式使用更短的范围。
STARTUP_ANIMATION_MIN_MS = 100
STARTUP_ANIMATION_FAST_MAX_MS = 1000
STARTUP_ANIMATION_NORMAL_MAX_MS = 5000
STARTUP_ANIMATION_SETTING_KEY = "startup_animation_ms"
STARTUP_ANIMATION_FAST_SETTING_KEY = "startup_animation_fast"
AUTO_SCROLL_LOG_SETTING_KEY = "auto_scroll_logs"
UI_TEXT_SCALE_SETTING_KEY = "ui_text_scale_percent"
UI_BUTTON_SCALE_SETTING_KEY = "ui_button_scale_percent"
UI_THEME_MODE_SETTING_KEY = "ui_theme_mode"
UI_THEME_SETTING_KEY = UI_THEME_MODE_SETTING_KEY
UI_SCALE_DEFAULT = 100
UI_SCALE_MIN = 80
UI_SCALE_MAX = 160
UI_SCALE_STEP = 5
UI_THEME_SYSTEM = "system"
UI_THEME_LIGHT = "light"
UI_THEME_DARK = "dark"
UI_THEME_MODES = (UI_THEME_SYSTEM, UI_THEME_LIGHT, UI_THEME_DARK)
MIN_WINDOW_WIDTH = 600
MIN_WINDOW_HEIGHT = 480
SHARE_LOG_DIR_NAME = "share"
SHARE_LOG_MAX_AGE_SECONDS = 24 * 60 * 60

SEND_MODES = ("HEX", "UTF-8", "字符串")
MAX_VISIBLE_LOG_BYTES = 10 * 1024 * 1024
COMMANDS_FILE_NAME = "commands.txt"
COMMAND_LOG_OPTIONS_HEADER = "# BLE_TOOL_LOG_OPTIONS"
LOG_SECTION_SEPARATOR = " \u2502 "
LOG_TIMESTAMP_COLOR = "#5856D6"
LOG_SEPARATOR_COLOR = "#86868B"
LOG_TEXT_COLOR = "#1D1D1F"
LOG_ERROR_COLOR = "#D70015"
LOG_TX_COLOR = "#8A3800"
LOG_RX_COLOR = "#002D9C"
LOG_TX_UTF8_COLOR = "#BA4E00"
LOG_RX_UTF8_COLOR = "#0F62FE"
LOG_TIMESTAMP_PATTERN = re.compile(r"^\[\d{2}:\d{2}:\d{2}\.\d{3}\]")
PROJECTS_DIR_NAME = "projects"
PROJECTS_FILE_NAME = "projects.json"
MATCH_TYPE_ALL = "all"
MATCH_TYPE_NAME_PREFIX = "name_prefix"
MATCH_TYPE_NAME_CONTAINS = "name_contains"
MATCH_TYPE_NAME_SUFFIX = "name_suffix"
MATCH_TYPE_NAME_EXACT = "name_exact"
MATCH_TYPE_MAC_CONTAINS = "mac_contains"
MATCH_TYPE_LABELS = {
    MATCH_TYPE_ALL: "扫描所有 BLE 设备",
    MATCH_TYPE_NAME_PREFIX: "名称前缀匹配",
    MATCH_TYPE_NAME_CONTAINS: "名称包含匹配",
    MATCH_TYPE_NAME_SUFFIX: "名称后缀匹配",
    MATCH_TYPE_NAME_EXACT: "名称全匹配",
    MATCH_TYPE_MAC_CONTAINS: "MAC 地址包含匹配",
}


@dataclass(frozen=True, slots=True)
class ThemeTokens:
    mode: str
    canvas: str
    surface_1: str
    surface_2: str
    surface_hover: str
    text: str
    text_muted: str
    text_subtle: str
    border: str
    border_strong: str
    primary: str
    primary_hover: str
    primary_pressed: str
    secondary: str
    secondary_hover: str
    secondary_pressed: str
    danger: str
    danger_hover: str
    danger_pressed: str
    warning: str
    success: str
    info: str
    disabled_bg: str
    disabled_text: str
    log_bg: str
    log_text: str
    log_timestamp: str
    log_separator: str
    log_error: str
    log_tx: str
    log_tx_utf8: str
    log_rx: str
    log_rx_utf8: str
    selection_bg: str
    selection_text: str
    tooltip_bg: str
    tooltip_text: str


LIGHT_THEME = ThemeTokens(
    mode=UI_THEME_LIGHT,
    canvas="#F5F5F7",
    surface_1="#FFFFFF",
    surface_2="#FAFAFC",
    surface_hover="#F0F7FF",
    text="#1D1D1F",
    text_muted="#6E6E73",
    text_subtle="#86868B",
    border="#D2D2D7",
    border_strong="#A1A1A6",
    primary="#0066CC",
    primary_hover="#0071E3",
    primary_pressed="#004A99",
    secondary="#FFFFFF",
    secondary_hover="#F5F5F7",
    secondary_pressed="#E8E8ED",
    danger="#D70015",
    danger_hover="#B80012",
    danger_pressed="#8F0010",
    warning="#B25000",
    success="#248A3D",
    info="#0066CC",
    disabled_bg="#E8E8ED",
    disabled_text="#A1A1A6",
    log_bg="#FFFFFF",
    log_text="#1D1D1F",
    log_timestamp="#5856D6",
    log_separator="#86868B",
    log_error="#D70015",
    log_tx="#8A3800",
    log_tx_utf8="#BA4E00",
    log_rx="#002D9C",
    log_rx_utf8="#0F62FE",
    selection_bg="#0F62FE",
    selection_text="#FFFFFF",
    tooltip_bg="#2C2C2E",
    tooltip_text="#FFFFFF",
)


DARK_THEME = ThemeTokens(
    mode=UI_THEME_DARK,
    canvas="#1D1D1F",
    surface_1="#272729",
    surface_2="#2A2A2C",
    surface_hover="#303033",
    text="#F5F5F7",
    text_muted="#D2D2D7",
    text_subtle="#A1A1A6",
    border="#424245",
    border_strong="#6E6E73",
    primary="#2997FF",
    primary_hover="#409CFF",
    primary_pressed="#0071E3",
    secondary="#2A2A2C",
    secondary_hover="#343437",
    secondary_pressed="#3A3A3C",
    danger="#FF453A",
    danger_hover="#FF6961",
    danger_pressed="#D70015",
    warning="#FF9F0A",
    success="#32D74B",
    info="#64D2FF",
    disabled_bg="#3A3A3C",
    disabled_text="#6E6E73",
    log_bg="#1D1D1F",
    log_text="#F5F5F7",
    log_timestamp="#BF5AF2",
    log_separator="#A1A1A6",
    log_error="#FF6961",
    log_tx="#FF832B",
    log_tx_utf8="#FFB784",
    log_rx="#4589FF",
    log_rx_utf8="#A6C8FF",
    selection_bg="#0F62FE",
    selection_text="#FFFFFF",
    tooltip_bg="#F4F4F4",
    tooltip_text="#161616",
)


DESKTOP_THEMES = {
    UI_THEME_LIGHT: LIGHT_THEME,
    UI_THEME_DARK: DARK_THEME,
}

_REGISTERED_FONT_IDS: list[int] = []

GWL_STYLE = -16
WS_THICKFRAME = 0x00040000
WS_SYSMENU = 0x00080000
WS_MINIMIZEBOX = 0x00020000
WS_MAXIMIZEBOX = 0x00010000
WINDOW_RESIZABLE_STYLE = WS_THICKFRAME | WS_SYSMENU | WS_MINIMIZEBOX | WS_MAXIMIZEBOX
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020
WINDOW_FRAME_REFRESH_FLAGS = (
    SWP_NOSIZE | SWP_NOMOVE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED
)
HTCLIENT = 1
HTCAPTION = 2
HTMAXBUTTON = 9
HTLEFT = 10
HTRIGHT = 11
HTTOP = 12
HTTOPLEFT = 13
HTTOPRIGHT = 14
HTBOTTOM = 15
HTBOTTOMLEFT = 16
HTBOTTOMRIGHT = 17
RESIZE_BORDER_PX = 8
_HT_TO_QT_EDGES = {
    HTLEFT: Qt.Edge.LeftEdge,
    HTRIGHT: Qt.Edge.RightEdge,
    HTTOP: Qt.Edge.TopEdge,
    HTBOTTOM: Qt.Edge.BottomEdge,
    HTTOPLEFT: Qt.Edge.TopEdge | Qt.Edge.LeftEdge,
    HTTOPRIGHT: Qt.Edge.TopEdge | Qt.Edge.RightEdge,
    HTBOTTOMLEFT: Qt.Edge.BottomEdge | Qt.Edge.LeftEdge,
    HTBOTTOMRIGHT: Qt.Edge.BottomEdge | Qt.Edge.RightEdge,
}


def resize_hit_test(
    local_point: QPoint,
    width: int,
    height: int,
    border: int = RESIZE_BORDER_PX,
    enabled: bool = True,
) -> int | None:
    if not enabled or width <= 0 or height <= 0:
        return None
    x = local_point.x()
    y = local_point.y()
    left = x < border
    right = x >= width - border
    top = y < border
    bottom = y >= height - border
    if top and left:
        return HTTOPLEFT
    if top and right:
        return HTTOPRIGHT
    if bottom and left:
        return HTBOTTOMLEFT
    if bottom and right:
        return HTBOTTOMRIGHT
    if left:
        return HTLEFT
    if right:
        return HTRIGHT
    if top:
        return HTTOP
    if bottom:
        return HTBOTTOM
    return None


def resize_edges_for_hit(hit_code: int | None) -> Qt.Edges:
    edges = _HT_TO_QT_EDGES.get(hit_code)
    return Qt.Edges() if edges is None else Qt.Edges(edges)


def native_resize_hit_test(
    screen_point: QPoint,
    window_origin: QPoint,
    window_width: int,
    window_height: int,
    dpi: int = 96,
    enabled: bool = True,
) -> int | None:
    """Hit-test entirely in Win32 physical pixels.

    ``WM_NCHITTEST`` provides native screen pixels while Qt widget geometry is
    device-independent. Mixing those coordinate spaces works by accident on
    the primary display, but creates a large false resize zone on a secondary
    display with a different scale factor. The native geometry must be the
    outer window rect; the client rect can end inside visible content after
    restoring ``WS_THICKFRAME`` on a frameless Qt window.
    """
    effective_dpi = dpi if dpi > 0 else 96
    border = max(1, round(RESIZE_BORDER_PX * effective_dpi / 96))
    return resize_hit_test(
        QPoint(
            screen_point.x() - window_origin.x(),
            screen_point.y() - window_origin.y(),
        ),
        window_width,
        window_height,
        border,
        enabled,
    )


def get_win32_window_geometry(
    hwnd: int,
    user32=None,
) -> tuple[QPoint, int, int, int] | None:
    """Return outer window origin, size and DPI in one native coordinate space."""
    if sys.platform != "win32" or hwnd <= 0:
        return None
    try:
        user32 = user32 or ctypes.windll.user32
        user32.GetWindowRect.argtypes = (
            wintypes.HWND,
            ctypes.POINTER(wintypes.RECT),
        )
        user32.GetWindowRect.restype = wintypes.BOOL
        handle = wintypes.HWND(hwnd)
        rect = wintypes.RECT()
        if not user32.GetWindowRect(handle, ctypes.byref(rect)):
            return None
        width = int(rect.right - rect.left)
        height = int(rect.bottom - rect.top)
        if width <= 0 or height <= 0:
            return None
        dpi = 96
        get_dpi = getattr(user32, "GetDpiForWindow", None)
        if get_dpi is not None:
            get_dpi.argtypes = (wintypes.HWND,)
            get_dpi.restype = wintypes.UINT
            dpi = int(get_dpi(handle)) or 96
        return QPoint(int(rect.left), int(rect.top)), width, height, dpi
    except Exception as exc:
        LOGGER.debug("Unable to read native window geometry: %s", exc)
        return None


def native_screen_point_from_lparam(lparam: int) -> QPoint:
    return QPoint(
        ctypes.c_short(lparam & 0xFFFF).value,
        ctypes.c_short((lparam >> 16) & 0xFFFF).value,
    )


def _configure_win32_window_style_api(user32) -> tuple[Callable, Callable]:
    if ctypes.sizeof(ctypes.c_void_p) == 8 and hasattr(user32, "GetWindowLongPtrW"):
        get_window_long = user32.GetWindowLongPtrW
        set_window_long = user32.SetWindowLongPtrW
        long_result_type = ctypes.c_ssize_t
    else:
        get_window_long = user32.GetWindowLongW
        set_window_long = user32.SetWindowLongW
        long_result_type = ctypes.c_long

    get_window_long.argtypes = (wintypes.HWND, ctypes.c_int)
    get_window_long.restype = long_result_type
    set_window_long.argtypes = (wintypes.HWND, ctypes.c_int, long_result_type)
    set_window_long.restype = long_result_type
    user32.SetWindowPos.argtypes = (
        wintypes.HWND,
        wintypes.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_uint,
    )
    user32.SetWindowPos.restype = wintypes.BOOL
    return get_window_long, set_window_long


def apply_windows_resizable_style(
    hwnd: int,
    user32=None,
    kernel32=None,
) -> bool:
    if sys.platform != "win32":
        return False
    try:
        user32 = user32 or ctypes.windll.user32
        kernel32 = kernel32 or ctypes.windll.kernel32
        get_window_long, set_window_long = _configure_win32_window_style_api(user32)

        kernel32.SetLastError(0)
        style = get_window_long(wintypes.HWND(hwnd), GWL_STYLE)
        last_error = kernel32.GetLastError()
        if style == 0 and last_error:
            LOGGER.debug("GetWindowLong failed while enabling resize: %s", last_error)
            return False

        new_style = int(style) | WINDOW_RESIZABLE_STYLE
        kernel32.SetLastError(0)
        previous_style = set_window_long(
            wintypes.HWND(hwnd),
            GWL_STYLE,
            type(style)(new_style),
        )
        last_error = kernel32.GetLastError()
        if previous_style == 0 and last_error:
            LOGGER.debug("SetWindowLong failed while enabling resize: %s", last_error)
            return False

        if not user32.SetWindowPos(
            wintypes.HWND(hwnd),
            wintypes.HWND(0),
            0,
            0,
            0,
            0,
            WINDOW_FRAME_REFRESH_FLAGS,
        ):
            last_error = kernel32.GetLastError()
            LOGGER.debug("SetWindowPos failed while refreshing resize frame: %s", last_error)
            return False
        return True
    except Exception as exc:
        LOGGER.debug("Unable to enable native resize frame: %s", exc)
        return False


@dataclass(slots=True)
class DeviceRecord:
    name: str
    address: str
    rssi: str
    device: object
    paired: bool = False


@dataclass(slots=True)
class PairingPrompt:
    device_name: str
    address: str
    kind: str
    pin: str = ""
    response: concurrent.futures.Future | None = None


@dataclass(slots=True)
class ProjectConfig:
    name: str
    match_type: str = MATCH_TYPE_ALL
    match_value: str = ""
    project_id: str = field(default_factory=lambda: str(uuid4()))

    def normalized(self) -> "ProjectConfig":
        name = self.name.strip()
        match_type = self.match_type if self.match_type in MATCH_TYPE_LABELS else MATCH_TYPE_ALL
        match_value = self.match_value.strip()
        if match_type == MATCH_TYPE_ALL:
            match_value = ""
        return ProjectConfig(
            name=name,
            match_type=match_type,
            match_value=match_value,
            project_id=self.project_id.strip() or str(uuid4()),
        )

    def validate(self) -> None:
        if not self.name.strip():
            raise ValueError("项目名称不能为空。")
        if self.match_type not in MATCH_TYPE_LABELS:
            raise ValueError(f"不支持的匹配类型: {self.match_type}")
        if self.match_type != MATCH_TYPE_ALL and not self.match_value.strip():
            raise ValueError("当前匹配类型需要填写匹配内容。")

    def to_dict(self) -> dict[str, str]:
        normalized = self.normalized()
        return {
            "id": normalized.project_id,
            "name": normalized.name,
            "match_type": normalized.match_type,
            "match_value": normalized.match_value,
        }

    @classmethod
    def from_dict(cls, data: object) -> "ProjectConfig":
        if not isinstance(data, dict):
            raise ValueError("项目配置必须是对象。")
        config = cls(
            name=str(data.get("name", "")).strip(),
            match_type=str(data.get("match_type", MATCH_TYPE_ALL)).strip(),
            match_value=str(data.get("match_value", "")).strip(),
            project_id=str(data.get("id", "")).strip() or str(uuid4()),
        ).normalized()
        config.validate()
        return config

    def match_summary(self) -> str:
        if self.match_type == MATCH_TYPE_NAME_PREFIX:
            return f"名称以“{self.match_value}”开头"
        if self.match_type == MATCH_TYPE_NAME_CONTAINS:
            return f"名称包含“{self.match_value}”"
        if self.match_type == MATCH_TYPE_NAME_SUFFIX:
            return f"名称以“{self.match_value}”结尾"
        if self.match_type == MATCH_TYPE_NAME_EXACT:
            return f"名称等于“{self.match_value}”"
        if self.match_type == MATCH_TYPE_MAC_CONTAINS:
            return f"MAC 地址包含“{self.match_value}”"
        return "所有 BLE 设备"

    def matches(self, device_name: str, address: str) -> bool:
        value = self.match_value.strip()
        if self.match_type == MATCH_TYPE_ALL or not value:
            return True
        if self.match_type == MATCH_TYPE_NAME_PREFIX:
            return device_name.casefold().startswith(value.casefold())
        if self.match_type == MATCH_TYPE_NAME_CONTAINS:
            return value.casefold() in device_name.casefold()
        if self.match_type == MATCH_TYPE_NAME_SUFFIX:
            return device_name.casefold().endswith(value.casefold())
        if self.match_type == MATCH_TYPE_NAME_EXACT:
            return device_name.casefold() == value.casefold()
        if self.match_type == MATCH_TYPE_MAC_CONTAINS:
            address_text = address.upper().replace("-", ":")
            value_text = value.upper().replace("-", ":")
            if value_text in address_text:
                return True
            mac_fragment = normalize_mac_fragment(value)
            return bool(mac_fragment) and mac_fragment in normalize_mac_fragment(address)
        return True


@dataclass(slots=True)
class LogEntry:
    tag: str
    message: str
    byte_len: int


@dataclass(slots=True, frozen=True)
class TxLogOptions:
    show_timestamp: bool = True
    show_hex: bool = True
    show_utf8: bool = True


@dataclass(slots=True)
class CommandConfig:
    mode: str
    interval_ms: int
    content: str


def get_app_directory() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def get_resource_path(relative_path: str | Path) -> Path:
    bundle_directory = getattr(sys, "_MEIPASS", None)
    base_directory = (
        Path(bundle_directory)
        if bundle_directory
        else Path(__file__).resolve().parent
    )
    return base_directory / Path(relative_path)


def get_application_icon() -> QIcon:
    return QIcon(str(get_resource_path(APP_ICON_RESOURCE)))


def register_application_fonts() -> tuple[str, ...]:
    """Register optional system CJK fonts and keep UI font fallback deterministic."""
    if not _REGISTERED_FONT_IDS:
        font_paths: list[Path] = []
        if sys.platform == "win32":
            windows_dir = Path(os.environ.get("SystemRoot", r"C:\Windows"))
            font_paths.extend(windows_dir / relative_path for relative_path in SYSTEM_CJK_FONT_RESOURCES)
        for path in font_paths:
            if not path.exists():
                continue
            font_id = QFontDatabase.addApplicationFont(str(path))
            if font_id >= 0:
                _REGISTERED_FONT_IDS.append(font_id)
    families: list[str] = []
    for font_id in _REGISTERED_FONT_IDS:
        for family in QFontDatabase.applicationFontFamilies(font_id):
            if family not in families:
                families.append(family)
    return tuple(families)


def configure_application(app: QApplication) -> None:
    app.setApplicationName(APP_DISPLAY_NAME)
    app.setApplicationDisplayName(APP_DISPLAY_NAME)
    app.setApplicationVersion(APP_VERSION)
    icon = get_application_icon()
    if not icon.isNull():
        app.setWindowIcon(icon)
    families = register_application_fonts()
    preferred_families = [
        family
        for family in ("Segoe UI Variable Text", "Segoe UI", "Microsoft YaHei UI")
        if family in families or family == "Segoe UI"
    ]
    app_font = QFont()
    app_font.setFamilies(preferred_families)
    app_font.setPointSize(10)
    app.setFont(app_font)


def sanitize_filename(name: str) -> str:
    safe_name = re.sub(r'[<>:"/\\|?*]+', "_", name.strip())
    safe_name = safe_name.replace(" ", "_")
    return safe_name or "device"


def normalize_mac_fragment(value: str) -> str:
    return re.sub(r"[^0-9A-F]", "", value.upper())


def default_project_configs() -> list[ProjectConfig]:
    return [
        ProjectConfig("DE26", MATCH_TYPE_NAME_PREFIX, "TLG", "DE26"),
        ProjectConfig("TEST", MATCH_TYPE_ALL, "", "TEST"),
    ]


def normalize_startup_animation_ms(value: object) -> int:
    try:
        duration_ms = int(value)
    except (TypeError, ValueError):
        return STARTUP_ANIMATION_DEFAULT_MS
    return max(
        STARTUP_ANIMATION_MIN_MS,
        min(duration_ms, STARTUP_ANIMATION_NORMAL_MAX_MS),
    )


def normalize_ui_scale(value: object) -> int:
    try:
        scale = int(value)
    except (TypeError, ValueError):
        return UI_SCALE_DEFAULT
    scale = round(scale / UI_SCALE_STEP) * UI_SCALE_STEP
    return max(UI_SCALE_MIN, min(scale, UI_SCALE_MAX))


def normalize_ui_theme_mode(value: object) -> str:
    mode = str(value).strip().lower() if value is not None else ""
    return mode if mode in UI_THEME_MODES else UI_THEME_SYSTEM


def read_windows_theme_mode(
    value_reader: Callable[..., object] | None = None,
) -> str:
    """Return the Windows app theme, defaulting safely to light when unavailable."""
    try:
        if value_reader is not None:
            try:
                value = value_reader("AppsUseLightTheme")
            except TypeError:
                value = value_reader()
        elif winreg is not None:
            key_path = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
                value, _value_type = winreg.QueryValueEx(key, "AppsUseLightTheme")
        else:
            value = 1
        return UI_THEME_LIGHT if int(value) != 0 else UI_THEME_DARK
    except (OSError, TypeError, ValueError):
        return UI_THEME_LIGHT


def resolve_ui_theme_mode(
    configured_mode: object,
    system_mode: object | None = None,
) -> str:
    mode = normalize_ui_theme_mode(configured_mode)
    if mode != UI_THEME_SYSTEM:
        return mode
    if system_mode is None:
        return read_windows_theme_mode()
    resolved = normalize_ui_theme_mode(system_mode)
    return resolved if resolved in {UI_THEME_LIGHT, UI_THEME_DARK} else UI_THEME_LIGHT


def random_startup_animation_ms(fast_mode: bool) -> int:
    maximum = (
        STARTUP_ANIMATION_FAST_MAX_MS
        if fast_mode
        else STARTUP_ANIMATION_NORMAL_MAX_MS
    )
    return random.randint(STARTUP_ANIMATION_MIN_MS, maximum)


def current_time_text() -> str:
    return datetime.now().strftime("%H:%M:%S.%f")[:-3]


def format_utf8_for_log(data: bytes) -> str:
    """Decode UTF-8 without putting clipboard-breaking control chars in Qt.

    BLE payloads are arbitrary bytes, not guaranteed text.  In particular a
    decoded NUL (``0x00``) makes Windows clipboard consumers treat the copied
    log as terminated.  Keep printable UTF-8 characters readable, but render
    every control character and invalid UTF-8 byte as visible escape text so
    selection, copy-all and saved logs remain complete and lossless.
    """
    decoded = data.decode("utf-8", errors="backslashreplace")
    safe_parts: list[str] = []
    for character in decoded:
        code_point = ord(character)
        if character == "\r":
            safe_parts.append("\\r")
        elif character == "\n":
            safe_parts.append("\\n")
        elif character == "\t":
            safe_parts.append("\\t")
        elif code_point < 0x20 or code_point == 0x7F:
            safe_parts.append(f"\\x{code_point:02X}")
        elif 0x80 <= code_point <= 0x9F:
            safe_parts.append(f"\\u{code_point:04X}")
        else:
            safe_parts.append(character)
    return "".join(safe_parts)


def format_bytes(
    data: bytes,
    show_hex: bool = True,
    show_utf8: bool = True,
) -> str:
    parts: list[str] = []
    if show_hex:
        parts.append(f"HEX: {data.hex(' ').upper()}")
    if show_utf8:
        parts.append(f"UTF8: {format_utf8_for_log(data)}")
    return LOG_SECTION_SEPARATOR.join(parts)


def format_tx_log(data: bytes, timestamp: str, options: TxLogOptions) -> str:
    prefix = f"[{timestamp}] " if options.show_timestamp else ""
    payload_text = format_bytes(data, options.show_hex, options.show_utf8)
    return f"{prefix}TX  {payload_text}".rstrip()


def format_rx_log(data: bytes, timestamp: str, options: TxLogOptions) -> str:
    prefix = f"[{timestamp}] " if options.show_timestamp else ""
    payload_text = format_bytes(data, options.show_hex, options.show_utf8)
    return f"{prefix}RX  {payload_text}".rstrip()


def format_lossless_rx_log(data: bytes, timestamp: str) -> str:
    """日志落盘始终保存完整HEX；UTF-8只是附加可读视图。"""
    return f"[{timestamp}] RX  {format_bytes(data, True, True)}"


def parse_payload(mode: str, raw_text: str) -> bytes:
    if mode == "HEX":
        cleaned = raw_text.strip()
        if not cleaned:
            raise ValueError("请输入要发送的 HEX 数据。")
        try:
            return bytes.fromhex(cleaned)
        except ValueError as exc:
            raise ValueError("HEX 数据格式错误，请使用类似 01 0A FF 的格式。") from exc

    if mode == "UTF-8":
        return raw_text.encode("utf-8")

    try:
        decoded = codecs.decode(raw_text, "unicode_escape")
    except Exception as exc:
        raise ValueError(r"字符串模式格式错误，可使用 \r \n \t \xAA 这类转义。") from exc
    return decoded.encode("utf-8")


def command_identity(command: CommandConfig) -> tuple[str, str]:
    content = command.content
    if command.mode == "HEX":
        content = re.sub(r"\s+", "", content).upper()
    return command.mode, content


class ButtonFeedbackFilter(QObject):
    """Adds a short release highlight to every button, including dialog buttons."""

    def eventFilter(self, watched, event) -> bool:
        try:
            button_is_enabled = isinstance(watched, QPushButton) and watched.isEnabled()
        except RuntimeError:
            return False
        if button_is_enabled:
            event_type = event.type()
            mouse_release = event_type == QEvent.MouseButtonRelease
            keyboard_release = event_type == QEvent.KeyRelease and event.key() in {
                Qt.Key_Space,
                Qt.Key_Return,
                Qt.Key_Enter,
            }
            if mouse_release or keyboard_release:
                self._flash(watched)
        return super().eventFilter(watched, event)

    @staticmethod
    def _refresh_style(button: QPushButton) -> None:
        button.style().unpolish(button)
        button.style().polish(button)
        button.update()

    def _flash(self, button: QPushButton) -> None:
        generation = int(button.property("clickFlashGeneration") or 0) + 1
        button.setProperty("clickFlashGeneration", generation)
        button.setProperty("clickFlash", True)
        self._refresh_style(button)
        QTimer.singleShot(
            180,
            lambda target=button, value=generation: self._clear_flash(target, value),
        )

    def _clear_flash(self, button: QPushButton, generation: int) -> None:
        try:
            if button.property("clickFlashGeneration") != generation:
                return
            button.setProperty("clickFlash", False)
            self._refresh_style(button)
        except RuntimeError:
            pass


class FlowLayout(QLayout):
    """A compact wrapping layout for action groups in narrow windows."""

    def __init__(
        self,
        parent: QWidget | None = None,
        horizontal_spacing: int = 6,
        vertical_spacing: int = 6,
    ) -> None:
        super().__init__(parent)
        self._items: list[QLayoutItem] = []
        self._horizontal_spacing = horizontal_spacing
        self._vertical_spacing = vertical_spacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item: QLayoutItem) -> None:
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int) -> QLayoutItem | None:
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index: int) -> QLayoutItem | None:
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self) -> Qt.Orientations:
        return Qt.Orientations()

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self._do_layout(QRect(0, 0, width, 0), test_only=True)

    def setGeometry(self, rect: QRect) -> None:
        super().setGeometry(rect)
        self._do_layout(rect, test_only=False)

    def sizeHint(self) -> QSize:
        if not self._items:
            return self.minimumSize()
        margins = self.contentsMargins()
        width = sum(item.sizeHint().width() for item in self._items)
        width += self._horizontal_spacing * (len(self._items) - 1)
        height = max(item.sizeHint().height() for item in self._items)
        return QSize(
            width + margins.left() + margins.right(),
            height + margins.top() + margins.bottom(),
        )

    def minimumSize(self) -> QSize:
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        margins = self.contentsMargins()
        return size + QSize(
            margins.left() + margins.right(),
            margins.top() + margins.bottom(),
        )

    def _do_layout(self, rect: QRect, test_only: bool) -> int:
        margins = self.contentsMargins()
        effective = rect.adjusted(
            margins.left(),
            margins.top(),
            -margins.right(),
            -margins.bottom(),
        )
        x = effective.x()
        y = effective.y()
        line_height = 0
        right = effective.right()
        for item in self._items:
            hint = item.sizeHint()
            next_x = x + hint.width()
            if line_height and next_x > right + 1:
                x = effective.x()
                y += line_height + self._vertical_spacing
                next_x = x + hint.width()
                line_height = 0
            if not test_only:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x = next_x + self._horizontal_spacing
            line_height = max(line_height, hint.height())
        return y + line_height - rect.y() + margins.bottom()


class FlowWidget(QWidget):
    """Widget wrapper that makes a height-for-width layout reliable in box layouts."""

    def __init__(
        self,
        parent: QWidget | None = None,
        horizontal_spacing: int = 6,
        vertical_spacing: int = 6,
    ) -> None:
        super().__init__(parent)
        self.flow_layout = FlowLayout(
            self,
            horizontal_spacing=horizontal_spacing,
            vertical_spacing=vertical_spacing,
        )
        policy = QSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def addWidget(self, widget: QWidget) -> None:
        self.flow_layout.addWidget(widget)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self.flow_layout.heightForWidth(max(1, width))

    def sizeHint(self) -> QSize:
        hint = self.flow_layout.sizeHint()
        return QSize(hint.width(), self.heightForWidth(hint.width()))

    def minimumSizeHint(self) -> QSize:
        return self.flow_layout.minimumSize()

    def resizeEvent(self, event) -> None:
        required_height = self.heightForWidth(event.size().width())
        if self.minimumHeight() != required_height:
            self.setMinimumHeight(required_height)
            self.updateGeometry()
        super().resizeEvent(event)


class ElidingLabel(QLabel):
    """Single-line label that keeps its full value for tooltips and tests."""

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        self._full_text = ""
        super().__init__("", parent)
        self.setWordWrap(False)
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setText(text)

    def setText(self, text: str) -> None:
        self._full_text = str(text)
        self.setToolTip(self._full_text)
        self._update_elision()

    def text(self) -> str:
        return self._full_text

    def displayed_text(self) -> str:
        return super().text()

    def _update_elision(self) -> None:
        width = max(24, self.contentsRect().width())
        super().setText(
            self.fontMetrics().elidedText(self._full_text, Qt.ElideRight, width)
        )

    def resizeEvent(self, event) -> None:
        self._update_elision()
        super().resizeEvent(event)


class ResponsiveHeader(QWidget):
    """Keep terminal information/actions inline until they truly overflow."""

    def __init__(
        self,
        info_widget: QWidget,
        actions_widget: QWidget,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.info_widget = info_widget
        self.actions_widget = actions_widget
        self._stacked = False
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setHorizontalSpacing(8)
        self._grid.setVerticalSpacing(6)
        self._grid.setColumnStretch(0, 1)
        self._place_widgets(False)

    @property
    def is_stacked(self) -> bool:
        return self._stacked

    def _place_widgets(self, stacked: bool) -> None:
        self._grid.removeWidget(self.info_widget)
        self._grid.removeWidget(self.actions_widget)
        self._stacked = stacked
        if stacked:
            self._grid.addWidget(self.info_widget, 0, 0)
            self._grid.addWidget(self.actions_widget, 1, 0, Qt.AlignLeft)
        else:
            self._grid.addWidget(self.info_widget, 0, 0)
            self._grid.addWidget(self.actions_widget, 0, 1, Qt.AlignRight)
        self.updateGeometry()

    def _required_inline_width(self) -> int:
        info_width = min(max(self.info_widget.minimumSizeHint().width(), 280), 480)
        return info_width + self.actions_widget.sizeHint().width() + 8

    def minimumSizeHint(self) -> QSize:
        info = self.info_widget.minimumSizeHint()
        actions = self.actions_widget.minimumSizeHint()
        return QSize(
            max(info.width(), actions.width()),
            info.height() + actions.height() + self._grid.verticalSpacing(),
        )

    def resizeEvent(self, event) -> None:
        should_stack = event.size().width() < self._required_inline_width()
        if should_stack != self._stacked:
            self._place_widgets(should_stack)
        super().resizeEvent(event)


class BleController(QObject):
    scan_finished = Signal(object)
    connected = Signal(object, str, str)
    disconnected = Signal(bool)
    pairing_changed = Signal(str, bool, str)
    pairing_prompt = Signal(object)
    log_message = Signal(str, str)
    raw_log = Signal(str, object, str)
    error_occurred = Signal(str)
    status_changed = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

        self._devices: dict[str, DeviceRecord] = {}
        self._client: BleakClient | None = None
        self._connected_device: DeviceRecord | None = None
        self._last_device: DeviceRecord | None = None
        self._last_address: str | None = None
        self._write_char = None
        self._notify_char = None
        self._shutting_down = False
        self._intentional_disconnect = False
        self._is_connected = False
        self._scan_cycle_active = False
        self._scan_future: concurrent.futures.Future | None = None
        self._pairing_addresses: set[str] = set()
        self._pairing_prompt_errors: dict[str, str] = {}
        self._log_options = TxLogOptions()
        self._write_lock: asyncio.Lock | None = None

    @property
    def is_connected(self) -> bool:
        return self._is_connected

    @property
    def last_device(self) -> DeviceRecord | None:
        return self._last_device

    def set_log_options(self, options: TxLogOptions) -> None:
        self._log_options = options

    def _run_loop(self) -> None:
        asyncio.set_event_loop(self._loop)
        self._write_lock = asyncio.Lock()
        self._loop.run_forever()

    def scan(self, project: ProjectConfig | None = None) -> None:
        if self._loop.is_closed() or self._scan_cycle_active:
            return
        future = asyncio.run_coroutine_threadsafe(self._scan(project), self._loop)
        self._scan_future = future
        future.add_done_callback(self._on_scan_done)

    def stop_scan(self) -> None:
        future = self._scan_future
        if future is not None and not future.done():
            future.cancel()

    def _on_scan_done(self, future: concurrent.futures.Future) -> None:
        if self._scan_future is future:
            self._scan_future = None

    def reset_scan_results(self) -> None:
        self._devices = {}
        self.scan_finished.emit([])

    def connect_to(self, address: str) -> None:
        asyncio.run_coroutine_threadsafe(self._connect(address), self._loop)

    def reconnect_last(self) -> None:
        if not self._last_address:
            self.error_occurred.emit("没有可重连的设备，请先扫描并连接。")
            return
        asyncio.run_coroutine_threadsafe(self._connect(self._last_address), self._loop)

    def disconnect_from_device(self) -> None:
        if self._loop.is_closed():
            return
        asyncio.run_coroutine_threadsafe(
            self._disconnect(emit_signal=True, user_requested=True),
            self._loop,
        )

    def pair_device(self, address: str) -> None:
        if self._loop.is_closed():
            return
        asyncio.run_coroutine_threadsafe(self._pair(address), self._loop)

    def unpair_device(self, address: str) -> None:
        if self._loop.is_closed():
            return
        asyncio.run_coroutine_threadsafe(self._unpair(address), self._loop)

    def send_payload(
        self,
        payload: bytes,
        log_options: TxLogOptions | None = None,
    ) -> None:
        if self._loop.is_closed():
            return
        options = log_options or self._log_options
        self._log_options = options
        asyncio.run_coroutine_threadsafe(self._send(payload, options), self._loop)

    async def _scan(self, project: ProjectConfig | None) -> None:
        self._scan_cycle_active = True
        try:
            discovered = await BleakScanner.discover(timeout=2.5, return_adv=True)
            for address, payload in discovered.items():
                device, advertisement = payload
                raw_name = (device.name or getattr(advertisement, "local_name", "") or "").strip()
                if project is not None and not project.matches(raw_name, address):
                    continue
                display_name = raw_name or "(无名称)"
                rssi_value = getattr(advertisement, "rssi", None)
                if rssi_value is None:
                    rssi_value = getattr(device, "rssi", None)
                rssi_text = str(rssi_value) if rssi_value is not None else "--"
                existing = self._devices.get(address)
                record = DeviceRecord(
                    name=display_name,
                    address=address,
                    rssi=rssi_text,
                    device=device,
                    paired=existing.paired if existing is not None else False,
                )
                if existing is None:
                    record.paired = await self._read_pairing_state(record)
                self._devices[address] = record

            records = sorted(
                self._devices.values(),
                key=lambda item: (item.name == "(无名称)", item.name, item.address),
            )
            self.scan_finished.emit(records)
        except Exception as exc:
            self.error_occurred.emit(f"扫描失败: {exc}")
        finally:
            self._scan_cycle_active = False

    async def _connect(self, address: str) -> None:
        record = self._resolve_record(address)
        if record is None:
            self.error_occurred.emit("设备不存在，请先重新扫描。")
            return

        await self._disconnect(emit_signal=False, user_requested=False)
        self.status_changed.emit(f"正在连接 {record.name} ...")

        client: BleakClient | None = None
        try:
            write_char = None
            notify_char = None
            characteristics = []
            for attempt in range(2):
                target = record.device if record.device is not None else record.address
                client_options = {}
                if sys.platform == "win32":
                    client_options["winrt"] = {"use_cached_services": False}
                client = BleakClient(
                    target,
                    disconnected_callback=self._handle_client_disconnected,
                    timeout=15.0,
                    pair=record.paired,
                    **client_options,
                )
                await client.connect()
                characteristics = self._collect_characteristics(client.services)
                write_char = self._pick_write_characteristic(characteristics)
                if write_char is not None:
                    notify_char = self._pick_notify_characteristic(characteristics)
                    break

                summary = self._describe_characteristics(characteristics)
                self.log_message.emit(
                    f"[{self._now()}] 未发现可写特征，当前 GATT 特征: {summary}",
                    "err",
                )
                if client.is_connected:
                    await client.disconnect()
                client = None

                if attempt == 0:
                    self.status_changed.emit("未找到可写特征，正在刷新 GATT 服务后重试...")
                    await asyncio.sleep(0.8)
                    try:
                        refreshed_device = await BleakScanner.find_device_by_address(
                            record.address,
                            timeout=3.0,
                        )
                        if refreshed_device is not None:
                            record.device = refreshed_device
                    except Exception as exc:
                        self.log_message.emit(
                            f"[{self._now()}] 刷新蓝牙设备信息失败，将使用原设备信息重试: {exc}",
                            "err",
                        )
                    continue

                raise RuntimeError(
                    "刷新 GATT 服务并重试后仍未找到可写特征。"
                    f"发现的特征: {summary}"
                )

            if client is None or write_char is None:
                raise RuntimeError("未找到可写特征，无法发送数据。")
            if notify_char is not None:
                await client.start_notify(notify_char, self._handle_notification)

            record.paired = await self._read_pairing_state(record)

            self._client = client
            self._connected_device = record
            self._last_device = record
            self._last_address = record.address
            self._write_char = write_char
            self._notify_char = notify_char
            self._is_connected = True

            notify_uuid = notify_char.uuid if notify_char is not None else "未找到通知特征"
            self.connected.emit(record, write_char.uuid, notify_uuid)
            self.status_changed.emit(f"[{self._now()}] 已连接 {record.name}")
            self.log_message.emit(f"[{self._now()}] 已连接设备: {record.name} ({record.address})", "sys")
            self.log_message.emit(f"[{self._now()}] 写特征 UUID: {write_char.uuid}", "sys")
            self.log_message.emit(f"[{self._now()}] 通知特征 UUID: {notify_uuid}", "sys")
        except Exception as exc:
            try:
                if client is not None and client.is_connected:
                    await client.disconnect()
            except Exception:
                pass
            self._clear_connection_state()
            self.error_occurred.emit(f"连接失败: {exc}")

    async def _pair(self, address: str) -> None:
        if address in self._pairing_addresses:
            return

        record = self._resolve_record(address)
        if record is None:
            self.error_occurred.emit("设备不存在，请先重新扫描。")
            return

        self._pairing_addresses.add(address)
        temporary_client: BleakClient | None = None
        try:
            if sys.platform == "win32":
                await self._pair_windows(record)
            else:
                active_client = self._client
                if (
                    active_client is not None
                    and self._connected_device is not None
                    and self._connected_device.address == address
                    and active_client.is_connected
                ):
                    await active_client.pair()
                else:
                    target = record.device if record.device is not None else record.address
                    temporary_client = BleakClient(target, timeout=30.0, pair=True)
                    await temporary_client.connect()

            self._set_pairing_state(address, True)
            message = f"[{self._now()}] 已配对 {record.name}"
            self.pairing_changed.emit(address, True, message)
            self.status_changed.emit(message)
            self.log_message.emit(
                f"[{self._now()}] 已配对设备: {record.name} ({record.address})",
                "sys",
            )
        except Exception as exc:
            self.error_occurred.emit(f"配对失败: {exc}")
        finally:
            if temporary_client is not None:
                try:
                    if temporary_client.is_connected:
                        await temporary_client.disconnect()
                except Exception:
                    pass
            self._pairing_addresses.discard(address)

    async def _pair_windows(self, record: DeviceRecord) -> None:
        from winrt.windows.devices.bluetooth import BluetoothLEDevice
        from winrt.windows.devices.enumeration import (
            DeviceInformation,
            DevicePairingKinds,
            DevicePairingProtectionLevel,
            DevicePairingResultStatus,
        )

        address_value = int(record.address.replace(":", "").replace("-", ""), 16)
        requester = await BluetoothLEDevice.from_bluetooth_address_async(address_value)
        if requester is None:
            raise RuntimeError("Windows 找不到该蓝牙设备，请重新扫描后再配对。")

        pending_requests: list[concurrent.futures.Future] = []
        pairing_token = None
        custom_pairing = None
        try:
            device_information = await DeviceInformation.create_from_id_async(
                requester.device_information.id
            )
            if device_information.pairing.is_paired:
                return
            if not device_information.pairing.can_pair:
                raise RuntimeError("设备不支持配对。")

            ceremonies = (
                DevicePairingKinds.CONFIRM_ONLY
                | DevicePairingKinds.DISPLAY_PIN
                | DevicePairingKinds.PROVIDE_PIN
                | DevicePairingKinds.CONFIRM_PIN_MATCH
            )
            custom_pairing = device_information.pairing.custom
            loop = asyncio.get_running_loop()

            def handle_pairing_requested(_sender, args) -> None:
                if args.pairing_kind == DevicePairingKinds.CONFIRM_ONLY:
                    args.accept()
                    return
                if args.pairing_kind == DevicePairingKinds.DISPLAY_PIN:
                    args.accept()
                    self.pairing_prompt.emit(
                        PairingPrompt(
                            device_name=record.name,
                            address=record.address,
                            kind="display_pin",
                            pin=str(args.pin),
                        )
                    )
                    return

                deferral = args.get_deferral()
                pending_requests.append(
                    asyncio.run_coroutine_threadsafe(
                        self._handle_pairing_request(record, args, deferral),
                        loop,
                    )
                )

            self._pairing_prompt_errors.pop(record.address, None)
            pairing_token = custom_pairing.add_pairing_requested(handle_pairing_requested)

            pairing_result = None
            for protection_level in (
                DevicePairingProtectionLevel.ENCRYPTION_AND_AUTHENTICATION,
                DevicePairingProtectionLevel.ENCRYPTION,
            ):
                pairing_result = await custom_pairing.pair_with_protection_level_async(
                    ceremonies,
                    protection_level,
                )
                if (
                    pairing_result.status
                    != DevicePairingResultStatus.PROTECTION_LEVEL_COULD_NOT_BE_MET
                ):
                    break
            else:
                pairing_result = await custom_pairing.pair_async(ceremonies)

            if pairing_result.status not in (
                DevicePairingResultStatus.PAIRED,
                DevicePairingResultStatus.ALREADY_PAIRED,
            ):
                prompt_error = self._pairing_prompt_errors.pop(record.address, "")
                if prompt_error:
                    raise RuntimeError(prompt_error)
                raise RuntimeError(f"Windows 配对未成功: {pairing_result.status.name}")
        finally:
            if custom_pairing is not None and pairing_token is not None:
                custom_pairing.remove_pairing_requested(pairing_token)
            for request in pending_requests:
                if not request.done():
                    request.cancel()
            self._pairing_prompt_errors.pop(record.address, None)
            requester.close()

    async def _handle_pairing_request(self, record, args, deferral) -> None:
        from winrt.windows.devices.enumeration import DevicePairingKinds

        try:
            if args.pairing_kind == DevicePairingKinds.CONFIRM_ONLY:
                args.accept()
                return

            if args.pairing_kind == DevicePairingKinds.DISPLAY_PIN:
                args.accept()
                self.pairing_prompt.emit(
                    PairingPrompt(
                        device_name=record.name,
                        address=record.address,
                        kind="display_pin",
                        pin=str(args.pin),
                    )
                )
                return

            response: concurrent.futures.Future = concurrent.futures.Future()
            if args.pairing_kind == DevicePairingKinds.PROVIDE_PIN:
                prompt = PairingPrompt(
                    device_name=record.name,
                    address=record.address,
                    kind="provide_pin",
                    response=response,
                )
            elif args.pairing_kind == DevicePairingKinds.CONFIRM_PIN_MATCH:
                prompt = PairingPrompt(
                    device_name=record.name,
                    address=record.address,
                    kind="confirm_pin_match",
                    pin=str(args.pin),
                    response=response,
                )
            else:
                self._pairing_prompt_errors[record.address] = "设备请求了不支持的配对方式。"
                return

            self.pairing_prompt.emit(prompt)
            try:
                user_response = await asyncio.wait_for(
                    asyncio.wrap_future(response),
                    timeout=90.0,
                )
            except TimeoutError:
                self._pairing_prompt_errors[record.address] = "Passkey 输入或确认超时。"
                return

            if args.pairing_kind == DevicePairingKinds.PROVIDE_PIN:
                pin = str(user_response or "").strip()
                if not pin:
                    self._pairing_prompt_errors[record.address] = "已取消 Passkey 输入。"
                    return
                args.accept_with_pin(pin)
                return

            if user_response is True:
                args.accept()
            else:
                self._pairing_prompt_errors[record.address] = "已取消 Passkey 确认。"
        except Exception as exc:
            self._pairing_prompt_errors[record.address] = f"处理 Passkey 时出错: {exc}"
        finally:
            deferral.complete()

    async def _unpair(self, address: str) -> None:
        if address in self._pairing_addresses:
            return

        record = self._resolve_record(address)
        if record is None:
            self.error_occurred.emit("设备不存在，请先重新扫描。")
            return

        self._pairing_addresses.add(address)
        active_client = self._client
        is_active = (
            active_client is not None
            and self._connected_device is not None
            and self._connected_device.address == address
        )
        temporary_client: BleakClient | None = None
        try:
            if is_active:
                self._intentional_disconnect = True
                await active_client.unpair()
                if active_client.is_connected:
                    await active_client.disconnect()
            else:
                target = record.device if record.device is not None else record.address
                temporary_client = BleakClient(target, timeout=30.0)
                await temporary_client.unpair()

            self._set_pairing_state(address, False)
            if is_active:
                self._clear_connection_state()

            message = f"[{self._now()}] 已删除 {record.name} 的配对"
            self.pairing_changed.emit(address, False, message)
            self.status_changed.emit(message)
            self.log_message.emit(
                f"[{self._now()}] 已删除设备配对: {record.name} ({record.address})",
                "sys",
            )
            if is_active:
                self.disconnected.emit(True)
        except Exception as exc:
            self.error_occurred.emit(f"删除配对失败: {exc}")
        finally:
            self._intentional_disconnect = False
            if temporary_client is not None:
                try:
                    if temporary_client.is_connected:
                        await temporary_client.disconnect()
                except Exception:
                    pass
            self._pairing_addresses.discard(address)

    async def _disconnect(self, emit_signal: bool, user_requested: bool) -> None:
        client = self._client
        notify_char = self._notify_char
        had_client = client is not None or self._is_connected

        if client is None:
            self._clear_connection_state()
            if emit_signal and had_client:
                self.status_changed.emit(f"[{self._now()}] 蓝牙断开。")
                self.disconnected.emit(user_requested)
            return

        self._intentional_disconnect = True
        try:
            if notify_char is not None and client.is_connected:
                try:
                    await client.stop_notify(notify_char)
                except Exception:
                    pass
            if client.is_connected:
                await client.disconnect()
        except Exception:
            pass
        finally:
            self._intentional_disconnect = False
            self._clear_connection_state()

        if emit_signal and had_client:
            self.status_changed.emit(f"[{self._now()}] 蓝牙断开。")
            self.disconnected.emit(user_requested)

    def _handle_client_disconnected(self, client: BleakClient) -> None:
        if self._client is not client:
            return
        if self._intentional_disconnect or self._shutting_down:
            return
        self._clear_connection_state()
        self.status_changed.emit(f"[{self._now()}] 蓝牙断开，可点击重连。")
        self.disconnected.emit(False)

    async def _send(self, payload: bytes, log_options: TxLogOptions) -> None:
        client = self._client
        write_char = self._write_char

        if client is None or write_char is None or not client.is_connected:
            self.error_occurred.emit("当前没有已连接设备。")
            return

        response = "write" in set(write_char.properties)
        try:
            lock = self._write_lock
            if lock is None:
                lock = asyncio.Lock()
                self._write_lock = lock
            async with lock:
                self.log_message.emit(format_tx_log(payload, self._now(), log_options), "tx")
                await client.write_gatt_char(write_char, payload, response=response)
        except Exception as exc:
            self.error_occurred.emit(f"发送失败: {exc}")

    def _handle_notification(self, _sender, data: bytearray) -> None:
        raw = bytes(data)
        timestamp = self._now()
        message = format_rx_log(raw, timestamp, self._log_options)
        self.log_message.emit(message, "rx")
        self.raw_log.emit(timestamp, raw, "rx")

    def _resolve_record(self, address: str) -> DeviceRecord | None:
        if address in self._devices:
            return self._devices[address]
        if self._last_device is not None and self._last_device.address == address:
            return self._last_device
        return None

    def _set_pairing_state(self, address: str, paired: bool) -> None:
        records = (
            self._devices.get(address),
            self._connected_device,
            self._last_device,
        )
        for record in records:
            if record is not None and record.address == address:
                record.paired = paired

    @staticmethod
    async def _read_pairing_state(record: DeviceRecord) -> bool:
        if sys.platform != "win32":
            return record.paired

        requester = None
        try:
            from winrt.windows.devices.bluetooth import BluetoothLEDevice

            address_value = int(record.address.replace(":", "").replace("-", ""), 16)
            requester = await BluetoothLEDevice.from_bluetooth_address_async(address_value)
            if requester is None:
                return record.paired
            return bool(requester.device_information.pairing.is_paired)
        except Exception:
            return record.paired
        finally:
            if requester is not None:
                requester.close()

    def _clear_connection_state(self) -> None:
        self._client = None
        self._connected_device = None
        self._write_char = None
        self._notify_char = None
        self._is_connected = False

    @staticmethod
    def _collect_characteristics(services) -> list:
        if not services:
            return []
        service_values = services.services.values() if hasattr(services, "services") else services
        characteristics = []
        for service in service_values:
            characteristics.extend(service.characteristics)
        return characteristics

    @staticmethod
    def _describe_characteristics(characteristics) -> str:
        if not characteristics:
            return "无"
        descriptions = []
        for char in characteristics:
            properties = ",".join(sorted(set(char.properties))) or "无属性"
            descriptions.append(f"{char.uuid}({properties})")
        text = "; ".join(descriptions)
        return text if len(text) <= 600 else f"{text[:597]}..."

    @staticmethod
    def _pick_write_characteristic(characteristics):
        preferred = ["6e400002", "fff2", "ffe1", "ff02"]
        for fragment in preferred:
            for char in characteristics:
                props = set(char.properties)
                if fragment in char.uuid.lower() and (
                    "write" in props or "write-without-response" in props
                ):
                    return char
        for char in characteristics:
            if "write" in set(char.properties):
                return char
        for char in characteristics:
            if "write-without-response" in set(char.properties):
                return char
        return None

    @staticmethod
    def _pick_notify_characteristic(characteristics):
        preferred = ["6e400003", "fff1", "ffe1", "ff01"]
        for fragment in preferred:
            for char in characteristics:
                props = set(char.properties)
                if fragment in char.uuid.lower() and (
                    "notify" in props or "indicate" in props
                ):
                    return char
        for char in characteristics:
            if "notify" in set(char.properties):
                return char
        for char in characteristics:
            if "indicate" in set(char.properties):
                return char
        return None

    @staticmethod
    def _now() -> str:
        return current_time_text()

    def shutdown(self) -> None:
        if self._shutting_down or self._loop.is_closed():
            return

        self._shutting_down = True
        try:
            future = asyncio.run_coroutine_threadsafe(
                self._disconnect(emit_signal=False, user_requested=True),
                self._loop,
            )
            future.result(timeout=5)
        except Exception:
            pass
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join(timeout=2)
        if not self._thread.is_alive() and not self._loop.is_closed():
            self._loop.close()


class StartupVideoPage(QWidget):
    finished = Signal()

    def __init__(self, short_video_path: Path, full_video_path: Path) -> None:
        super().__init__()
        self.setObjectName("startupVideoPage")
        self._video_paths = {
            STARTUP_ANIMATION_SHORT_MS: short_video_path,
            STARTUP_ANIMATION_FULL_MS: full_video_path,
        }
        self._finished = True
        self._duration_ms = STARTUP_ANIMATION_DEFAULT_MS

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.video_widget = QVideoWidget()
        self.video_widget.setObjectName("startupVideo")
        self.video_widget.setAspectRatioMode(
            Qt.AspectRatioMode.KeepAspectRatioByExpanding
        )
        layout.addWidget(self.video_widget)

        self.audio_output = QAudioOutput(self)
        self.player = QMediaPlayer(self)
        self.player.setAudioOutput(self.audio_output)
        self.player.setVideoOutput(self.video_widget)
        self.player.playbackStateChanged.connect(self._on_playback_state_changed)
        self.player.mediaStatusChanged.connect(self._on_media_status_changed)
        self.player.errorOccurred.connect(self._on_player_error)

        self._duration_timer = QTimer(self)
        self._duration_timer.setSingleShot(True)
        self._duration_timer.timeout.connect(self._finish)

        self._safety_timer = QTimer(self)
        self._safety_timer.setSingleShot(True)
        self._safety_timer.timeout.connect(self._finish)

    def play_for(self, duration_ms: int) -> None:
        self.stop()
        self._finished = False
        self._duration_ms = normalize_startup_animation_ms(duration_ms)
        video_key = (
            STARTUP_ANIMATION_SHORT_MS
            if self._duration_ms <= STARTUP_ANIMATION_SHORT_MS
            else STARTUP_ANIMATION_FULL_MS
        )
        video_path = self._video_paths[video_key]
        if not video_path.is_file():
            QTimer.singleShot(0, self._finish)
            return

        self.player.setPosition(0)
        self.player.setSource(QUrl.fromLocalFile(str(video_path)))
        self._safety_timer.start(self._duration_ms + 5000)
        self.player.play()

    def stop(self) -> None:
        self._duration_timer.stop()
        self._safety_timer.stop()
        self.player.stop()

    def _on_playback_state_changed(
        self,
        state: QMediaPlayer.PlaybackState,
    ) -> None:
        if (
            not self._finished
            and state == QMediaPlayer.PlaybackState.PlayingState
            and not self._duration_timer.isActive()
        ):
            self._duration_timer.start(self._duration_ms)

    def _on_media_status_changed(self, status: QMediaPlayer.MediaStatus) -> None:
        if status in (
            QMediaPlayer.MediaStatus.EndOfMedia,
            QMediaPlayer.MediaStatus.InvalidMedia,
        ):
            self._finish()

    def _on_player_error(self, *_args: object) -> None:
        self._finish()

    def _finish(self) -> None:
        if self._finished:
            return
        self._finished = True
        self.stop()
        self.finished.emit()


class CloudAccountDialog(QDialog):
    def __init__(self, client: CloudClient, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.client = client
        self.setObjectName("appDialog")
        self.setWindowTitle("BLE 云端账户")
        self.resize(460, 300)

        layout = QVBoxLayout(self)
        self.status_label = QLabel()
        self.status_label.setObjectName("sectionLabel")
        layout.addWidget(self.status_label)

        self.warning_label = QLabel(
            "安全警告：当前连接未启用 HTTPS，请勿在不可信网络中输入账号和密码。"
        )
        self.warning_label.setObjectName("warningLabel")
        self.warning_label.setWordWrap(True)
        self.warning_label.setVisible(client.uses_insecure_http)
        layout.addWidget(self.warning_label)

        self.login_form_widget = QWidget()
        form = QFormLayout(self.login_form_widget)
        self.login_type_box = QComboBox()
        self.login_type_box.addItem("账号登录", "username")
        self.login_type_box.addItem("邮箱登录", "email")
        self.identifier_input = QLineEdit()
        self.identifier_input.setPlaceholderText("账号")
        self.password_input = QLineEdit()
        self.password_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_input.setPlaceholderText("密码")
        form.addRow("登录方式", self.login_type_box)
        form.addRow("账号/邮箱", self.identifier_input)
        form.addRow("密码", self.password_input)
        layout.addWidget(self.login_form_widget)

        button_row = FlowWidget(horizontal_spacing=8, vertical_spacing=8)
        self.login_button = QPushButton("登录")
        self.login_button.setObjectName("accentButton")
        self.login_button.clicked.connect(self.login)
        self.logout_button = QPushButton("退出登录")
        self.logout_button.setObjectName("dangerButton")
        self.logout_button.clicked.connect(self.logout)
        self.close_button = QPushButton("关闭")
        self.close_button.clicked.connect(self.accept)
        button_row.addWidget(self.login_button)
        button_row.addWidget(self.logout_button)
        button_row.addWidget(self.close_button)
        layout.addWidget(button_row)
        self.refresh_status()

    def refresh_status(self) -> None:
        logged_in = self.client.is_logged_in
        if logged_in:
            self.status_label.setText(f"欢迎你 {self.client.username}")
        else:
            self.status_label.setText("当前未登录（BLE与本地文件功能可正常使用）")
        self.login_form_widget.setVisible(not logged_in)
        self.login_button.setVisible(not logged_in)
        self.logout_button.setVisible(logged_in)

    def login(self) -> None:
        try:
            self.client.login(
                self.identifier_input.text().strip(),
                self.password_input.text(),
                str(self.login_type_box.currentData()),
            )
        except (ValueError, CloudError) as exc:
            QMessageBox.critical(self, "登录失败", str(exc))
            return
        self.password_input.clear()
        self.refresh_status()
        QMessageBox.information(self, "登录成功", f"欢迎你 {self.client.username}")

    def logout(self) -> None:
        self.client.logout()
        self.refresh_status()


class UiSettingsDialog(QDialog):
    def __init__(
        self,
        text_scale: int,
        button_scale: int,
        theme_mode: str,
        on_preview: Callable[[int, int, str], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("appDialog")
        self.setWindowTitle("界面设置")
        self.resize(440, 290)
        self._original = (text_scale, button_scale, normalize_ui_theme_mode(theme_mode))
        self._on_preview = on_preview

        layout = QVBoxLayout(self)
        title = QLabel("界面显示")
        title.setObjectName("sectionLabel")
        hint = QLabel("调整主题、文字和按钮大小会实时预览；确认后写入全局设置。")
        hint.setObjectName("subTitleLabel")
        hint.setWordWrap(True)
        layout.addWidget(title)
        layout.addWidget(hint)

        form = QFormLayout()
        self.theme_box = QComboBox()
        self.theme_box.addItem("跟随 Windows", UI_THEME_SYSTEM)
        self.theme_box.addItem("浅色", UI_THEME_LIGHT)
        self.theme_box.addItem("深色", UI_THEME_DARK)
        theme_index = self.theme_box.findData(normalize_ui_theme_mode(theme_mode))
        self.theme_box.setCurrentIndex(max(0, theme_index))
        self.text_slider, self.text_value = self._create_scale_row(text_scale)
        self.button_slider, self.button_value = self._create_scale_row(button_scale)
        form.addRow("主题", self.theme_box)
        form.addRow("文字大小", self._row_widget(self.text_slider, self.text_value))
        form.addRow("按钮大小", self._row_widget(self.button_slider, self.button_value))
        layout.addLayout(form)

        reset_button = QPushButton("恢复默认")
        reset_button.setObjectName("secondaryButton")
        reset_button.clicked.connect(self.restore_defaults)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("确认")
        buttons.button(QDialogButtonBox.Cancel).setText("取消")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        action_row = QHBoxLayout()
        action_row.addWidget(reset_button)
        action_row.addStretch()
        action_row.addWidget(buttons)
        layout.addLayout(action_row)

        self.text_slider.valueChanged.connect(self._preview)
        self.button_slider.valueChanged.connect(self._preview)
        self.theme_box.currentIndexChanged.connect(self._preview)

    @staticmethod
    def _create_scale_row(value: int) -> tuple[QSlider, QLabel]:
        slider = QSlider(Qt.Horizontal)
        slider.setRange(UI_SCALE_MIN, UI_SCALE_MAX)
        slider.setSingleStep(UI_SCALE_STEP)
        slider.setPageStep(10)
        slider.setTickInterval(10)
        slider.setTickPosition(QSlider.TicksBelow)
        slider.setValue(normalize_ui_scale(value))
        value_label = QLabel(f"{slider.value()}%")
        value_label.setMinimumWidth(48)
        value_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        return slider, value_label

    @staticmethod
    def _row_widget(slider: QSlider, value_label: QLabel) -> QWidget:
        widget = QWidget()
        row = QHBoxLayout(widget)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(slider, 1)
        row.addWidget(value_label)
        return widget

    def values(self) -> tuple[int, int]:
        return (
            normalize_ui_scale(self.text_slider.value()),
            normalize_ui_scale(self.button_slider.value()),
        )

    def theme_mode(self) -> str:
        return normalize_ui_theme_mode(self.theme_box.currentData())

    def restore_defaults(self) -> None:
        self.text_slider.setValue(UI_SCALE_DEFAULT)
        self.button_slider.setValue(UI_SCALE_DEFAULT)
        index = self.theme_box.findData(UI_THEME_SYSTEM)
        self.theme_box.setCurrentIndex(max(0, index))

    def _preview(self, _value: int = 0) -> None:
        text_scale, button_scale = self.values()
        for slider, value in (
            (self.text_slider, text_scale),
            (self.button_slider, button_scale),
        ):
            if slider.value() != value:
                slider.blockSignals(True)
                slider.setValue(value)
                slider.blockSignals(False)
        self.text_value.setText(f"{text_scale}%")
        self.button_value.setText(f"{button_scale}%")
        self._on_preview(text_scale, button_scale, self.theme_mode())

    def reject(self) -> None:
        self._on_preview(*self._original)
        super().reject()


class AppTitleBar(QWidget):
    def __init__(
        self,
        on_settings: Callable[[], None],
        on_toggle_topmost: Callable[[bool], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("appTitleBar")
        self._full_title = APP_DISPLAY_NAME
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 3, 4, 3)
        layout.setSpacing(4)

        self.icon_label = QLabel()
        self.icon_label.setObjectName("titleBarIcon")
        self.icon_label.setPixmap(get_application_icon().pixmap(18, 18))
        self.title_label = QLabel(self._full_title)
        self.title_label.setObjectName("titleBarTitle")
        self.title_label.setMinimumWidth(40)
        self.title_label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)

        self.settings_button = QPushButton("设置")
        self.settings_button.setObjectName("titleBarAction")
        self.settings_button.setProperty("compact", True)
        self.settings_button.clicked.connect(on_settings)
        self.topmost_button = QPushButton("置顶")
        self.topmost_button.setObjectName("titleBarAction")
        self.topmost_button.setProperty("compact", True)
        self.topmost_button.setCheckable(True)
        self.topmost_button.toggled.connect(on_toggle_topmost)

        self.minimize_button = QPushButton("—")
        self.minimize_button.setObjectName("windowControlButton")
        self.minimize_button.setToolTip("最小化")
        self.minimize_button.clicked.connect(lambda: self.window().showMinimized())
        self.maximize_button = QPushButton("□")
        self.maximize_button.setObjectName("windowControlButton")
        self.maximize_button.setToolTip("最大化")
        self.maximize_button.clicked.connect(self.toggle_maximized)
        self.close_button = QPushButton("×")
        self.close_button.setObjectName("closeWindowButton")
        self.close_button.setToolTip("关闭")
        self.close_button.clicked.connect(lambda: self.window().close())

        layout.addWidget(self.icon_label)
        layout.addWidget(self.title_label)
        layout.addWidget(self.settings_button)
        layout.addWidget(self.topmost_button)
        layout.addStretch()
        layout.addSpacing(4)
        layout.addWidget(self.minimize_button)
        layout.addWidget(self.maximize_button)
        layout.addWidget(self.close_button)

    def set_topmost(self, enabled: bool) -> None:
        self.topmost_button.blockSignals(True)
        self.topmost_button.setChecked(enabled)
        self.topmost_button.setText("取消置顶" if enabled else "置顶")
        self.topmost_button.blockSignals(False)

    def set_maximized(self, maximized: bool) -> None:
        self.maximize_button.setText("❐" if maximized else "□")
        self.maximize_button.setToolTip("还原" if maximized else "最大化")

    def toggle_maximized(self) -> None:
        if self.window().isMaximized():
            self.window().showNormal()
        else:
            self.window().showMaximized()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.title_label.setText(self._full_title)
        if self.layout() is not None:
            self.layout().activate()
        available = max(40, self.title_label.width() - 6)
        self.title_label.setText(
            self.title_label.fontMetrics().elidedText(
                self._full_title,
                Qt.ElideRight,
                available,
            )
        )

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and not isinstance(
            self.childAt(event.position().toPoint()),
            QPushButton,
        ):
            self.toggle_maximized()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and not isinstance(
            self.childAt(event.position().toPoint()),
            QPushButton,
        ):
            handle = self.window().windowHandle()
            if handle is not None and handle.startSystemMove():
                event.accept()
                return
        super().mousePressEvent(event)


class HomePage(QWidget):
    def __init__(
        self,
        on_open_project: Callable[[str], None],
        on_add_project: Callable[[], None],
        on_account: Callable[[], None],
        on_import_projects: Callable[[], None],
        on_export_projects: Callable[[], None],
        on_cloud_import_projects: Callable[[], None],
        on_cloud_upload_projects: Callable[[], None],
        on_hachi: Callable[[], None],
        on_edit_project: Callable[[str], None],
        on_delete_project: Callable[[str], None],
        projects_file: Path,
    ) -> None:
        super().__init__()
        self.setObjectName("pageRoot")
        self._on_open_project = on_open_project
        self._on_edit_project = on_edit_project
        self._on_delete_project = on_delete_project
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        self.page_scroll = QScrollArea()
        self.page_scroll.setObjectName("pageScroll")
        self.page_scroll.setWidgetResizable(True)
        self.page_scroll.setFrameShape(QFrame.NoFrame)
        self.page_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.content_widget = QWidget()
        self.content_widget.setObjectName("pageRoot")
        layout = QVBoxLayout(self.content_widget)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(8)
        self.page_scroll.setWidget(self.content_widget)
        root_layout.addWidget(self.page_scroll)

        self.title_label = ElidingLabel(APP_DISPLAY_NAME)
        self.title_label.setObjectName("titleLabel")

        self.title_layout = QHBoxLayout()
        self.title_layout.setSpacing(0)
        self.title_layout.addWidget(self.title_label, 1)
        self.title_layout.addStretch()

        subtitle = QLabel("选择项目后进入设备扫描与连接流程，可按名称或 MAC 规则筛选设备。")
        subtitle.setObjectName("subTitleLabel")

        card = QFrame()
        card.setObjectName("card")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(0, 0, 0, 0)
        card_layout.setSpacing(0)

        self.projects_layout = QVBoxLayout()
        self.projects_layout.setSpacing(0)
        card_layout.addLayout(self.projects_layout)

        self.actions_widget = FlowWidget(horizontal_spacing=8, vertical_spacing=8)
        self.actions_layout = self.actions_widget.flow_layout
        self.actions_layout.setContentsMargins(8, 8, 8, 8)
        self.account_button = QPushButton("登录 / 账户")
        self.account_button.setObjectName("secondaryButton")
        self.account_button.clicked.connect(on_account)

        self.add_button = QPushButton("新增项目")
        self.add_button.setObjectName("accentButton")
        self.add_button.clicked.connect(on_add_project)

        self.import_button = QPushButton("本地导入项目")
        self.import_button.setObjectName("secondaryButton")
        self.import_button.clicked.connect(on_import_projects)

        self.export_button = QPushButton("本地导出项目")
        self.export_button.setObjectName("secondaryButton")
        self.export_button.clicked.connect(on_export_projects)

        self.hachi_button = QPushButton("哈气")
        self.hachi_button.setObjectName("secondaryButton")
        self.hachi_button.clicked.connect(on_hachi)

        self.cloud_import_button = QPushButton("云端导入项目")
        self.cloud_import_button.setObjectName("secondaryButton")
        self.cloud_import_button.clicked.connect(on_cloud_import_projects)

        self.cloud_upload_button = QPushButton("上传云端项目")
        self.cloud_upload_button.setObjectName("accentButton")
        self.cloud_upload_button.clicked.connect(on_cloud_upload_projects)

        self.actions_layout.addWidget(self.account_button)
        self.actions_layout.addWidget(self.add_button)
        self.actions_layout.addWidget(self.import_button)
        self.actions_layout.addWidget(self.export_button)
        self.actions_layout.addWidget(self.cloud_import_button)
        self.actions_layout.addWidget(self.cloud_upload_button)
        self.actions_layout.addWidget(self.hachi_button)
        card_layout.addWidget(self.actions_widget)

        self.hint = QLabel(f"项目配置文件: {projects_file}")
        self.hint.setObjectName("hintLabel")
        self.hint.setWordWrap(True)
        self.account_status = QLabel("离线模式")
        self.account_status.setObjectName("hintLabel")

        layout.addLayout(self.title_layout)
        layout.addWidget(subtitle)
        layout.addSpacing(4)
        layout.addWidget(card)
        layout.addSpacing(4)
        layout.addWidget(self.account_status)
        layout.addWidget(self.hint)
        layout.addStretch()

    def set_account_status(self, logged_in: bool, username: str = "") -> None:
        if logged_in:
            self.account_status.setText(f"欢迎你 {username}")
        else:
            self.account_status.setText("云端：离线模式（本地BLE功能不受影响）")

    def set_projects(self, projects: list[ProjectConfig]) -> None:
        while self.projects_layout.count():
            item = self.projects_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()

        if not projects:
            empty = QLabel("没有可用项目，请点击“新增项目”。")
            empty.setObjectName("hintLabel")
            self.projects_layout.addWidget(empty)
            return

        for project in projects:
            row = QFrame()
            row.setObjectName("rowCard")
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(12, 8, 8, 8)
            row_layout.setSpacing(8)

            info_layout = QVBoxLayout()
            info_layout.setSpacing(4)
            name_label = ElidingLabel(f"项目 {project.name}")
            name_label.setObjectName("deviceNameLabel")
            rule_label = ElidingLabel(project.match_summary())
            rule_label.setObjectName("rowHintLabel")
            info_layout.addWidget(name_label)
            info_layout.addWidget(rule_label)

            enter_button = QPushButton("进入")
            enter_button.setObjectName("accentButton")
            enter_button.clicked.connect(
                lambda _checked=False, name=project.name: self._on_open_project(name)
            )

            edit_button = QPushButton("编辑")
            edit_button.setObjectName("secondaryButton")
            edit_button.clicked.connect(
                lambda _checked=False, name=project.name: self._on_edit_project(name)
            )

            delete_button = QPushButton("删除")
            delete_button.setObjectName("dangerButton")
            delete_button.setEnabled(project.name not in {"DE26", "TEST"})
            delete_button.clicked.connect(
                lambda _checked=False, name=project.name: self._on_delete_project(name)
            )

            action_widget = QWidget()
            action_layout = QHBoxLayout(action_widget)
            action_layout.setContentsMargins(0, 0, 0, 0)
            action_layout.setSpacing(4)
            action_layout.addWidget(enter_button)
            action_layout.addWidget(edit_button)
            action_layout.addWidget(delete_button)
            action_widget.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Preferred)
            row_layout.addLayout(info_layout, 1)
            row_layout.addWidget(action_widget)
            self.projects_layout.addWidget(row)


class ProjectDialog(QDialog):
    def __init__(
        self,
        parent: QWidget | None = None,
        project: ProjectConfig | None = None,
        existing_names: set[str] | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("appDialog")
        self._existing_names = existing_names or set()
        self._project_id = project.project_id if project is not None else str(uuid4())
        self.setWindowTitle("项目配置")
        self.resize(420, 220)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("例如 DE26")

        self.match_type_box = QComboBox()
        for match_type, label in MATCH_TYPE_LABELS.items():
            self.match_type_box.addItem(label, match_type)
        self.match_type_box.currentIndexChanged.connect(self._update_match_hint)

        self.match_value_input = QLineEdit()
        self.match_value_input.setPlaceholderText("例如 TLG、D26、AA:BB 或 AA:BB:CC")

        self.match_hint = QLabel("")
        self.match_hint.setObjectName("hintLabel")
        self.match_hint.setWordWrap(True)

        form.addRow("项目名称", self.name_input)
        form.addRow("匹配方式", self.match_type_box)
        form.addRow("匹配内容", self.match_value_input)
        form.addRow("", self.match_hint)
        layout.addLayout(form)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        if project is not None:
            self.name_input.setText(project.name)
            index = self.match_type_box.findData(project.match_type)
            if index >= 0:
                self.match_type_box.setCurrentIndex(index)
            self.match_value_input.setText(project.match_value)

        self._update_match_hint()

    def project_config(self) -> ProjectConfig:
        return ProjectConfig(
            name=self.name_input.text(),
            match_type=self.match_type_box.currentData(),
            match_value=self.match_value_input.text(),
            project_id=self._project_id,
        ).normalized()

    def _update_match_hint(self) -> None:
        match_type = self.match_type_box.currentData()
        self.match_value_input.setEnabled(match_type != MATCH_TYPE_ALL)
        if match_type == MATCH_TYPE_NAME_PREFIX:
            self.match_hint.setText("只显示蓝牙名称以该内容开头的设备，例如 TLG。")
        elif match_type == MATCH_TYPE_NAME_CONTAINS:
            self.match_hint.setText("只显示蓝牙名称中包含该内容的设备，例如 26 或 SENSOR。")
        elif match_type == MATCH_TYPE_MAC_CONTAINS:
            self.match_hint.setText("只显示 MAC 地址中包含该片段的设备，例如 AA:BB 或 AA:BB:CC。")
        else:
            self.match_hint.setText("不筛选名称或 MAC，显示扫描到的所有 BLE 设备。")

    def _validate_and_accept(self) -> None:
        config = self.project_config()
        try:
            config.validate()
        except ValueError as exc:
            QMessageBox.warning(self, "项目配置", str(exc))
            return

        if config.name in self._existing_names:
            QMessageBox.warning(self, "项目配置", f"项目“{config.name}”已存在。")
            return

        self.accept()


class ScanPage(QWidget):
    def __init__(
        self,
        on_back,
        on_scan,
        on_connect,
        on_pair,
        on_unpair,
        on_enter,
        on_disconnect,
    ) -> None:
        super().__init__()
        self.setObjectName("pageRoot")
        self._on_connect = on_connect
        self._on_pair = on_pair
        self._on_unpair = on_unpair
        self._on_enter = on_enter
        self._on_disconnect = on_disconnect
        self._empty_text = "没有扫描到设备。"
        self._devices: list[DeviceRecord] = []
        self._connected_address: str | None = None
        self._terminal_address: str | None = None
        self._busy_action: str | None = None
        self._busy_address: str | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        navigation_row = QHBoxLayout()
        navigation_row.setSpacing(10)
        back_button = QPushButton("返回首页")
        back_button.setObjectName("secondaryButton")
        back_button.clicked.connect(on_back)

        self.title_label = ElidingLabel("项目 DE26")
        self.title_label.setObjectName("sectionLabel")

        self.scan_button = QPushButton("扫描设备")
        self.scan_button.setObjectName("accentButton")
        self.scan_button.clicked.connect(on_scan)

        navigation_row.addWidget(back_button)
        navigation_row.addWidget(self.title_label, 1)
        navigation_row.addWidget(self.scan_button, 0, Qt.AlignRight)

        self.status_label = QLabel("点击“扫描设备”开始查找 TLG 开头的 DE26 设备。")
        self.status_label.setObjectName("subTitleLabel")
        self.status_label.setWordWrap(True)

        filter_row = QHBoxLayout()
        filter_row.setSpacing(6)
        self.search_mode = QComboBox()
        self.search_mode.addItem("MAC包含", MATCH_TYPE_MAC_CONTAINS)
        self.search_mode.addItem("名称前缀", MATCH_TYPE_NAME_PREFIX)
        self.search_mode.addItem("名称包含", MATCH_TYPE_NAME_CONTAINS)
        self.search_mode.addItem("名称后缀", MATCH_TYPE_NAME_SUFFIX)
        self.search_mode.addItem("名称全匹配", MATCH_TYPE_NAME_EXACT)
        self.search_mode.setFixedWidth(105)
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("筛选当前扫描结果")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(lambda _value: self._render_devices())
        self.search_mode.currentIndexChanged.connect(lambda _index: self._render_devices())
        filter_row.addWidget(self.search_mode)
        filter_row.addWidget(self.search_input, 1)

        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setObjectName("deviceScroll")

        self.device_container = QWidget()
        self.device_layout = QVBoxLayout(self.device_container)
        self.device_layout.setContentsMargins(12, 12, 12, 12)
        self.device_layout.setSpacing(12)
        self.scroll_area.setWidget(self.device_container)

        layout.addLayout(navigation_row)
        layout.addWidget(self.status_label)
        layout.addLayout(filter_row)
        layout.addWidget(self.scroll_area, 1)

        self.show_devices([])

    def set_project_info(self, title: str, status_text: str, empty_text: str) -> None:
        self.title_label.setText(title)
        self.status_label.setText(status_text)
        self._empty_text = empty_text

    def set_status(self, text: str) -> None:
        self.status_label.setText(text)

    def set_scanning(self, scanning: bool) -> None:
        self.scan_button.setEnabled(self._busy_action is None)
        self.scan_button.setText("停止扫描" if scanning else "扫描设备")

    @property
    def busy_operation(self) -> tuple[str | None, str | None]:
        return self._busy_action, self._busy_address

    def begin_device_operation(self, action: str, address: str) -> bool:
        if self._busy_action is not None:
            return False
        if action not in {"connect", "pair"}:
            raise ValueError(f"Unsupported device operation: {action}")
        self._busy_action = action
        self._busy_address = address
        self.scan_button.setEnabled(False)
        self._render_devices()
        return True

    def finish_device_operation(
        self,
        action: str | None = None,
        address: str | None = None,
    ) -> bool:
        if self._busy_action is None:
            return False
        if action is not None and action != self._busy_action:
            return False
        if address is not None and address != self._busy_address:
            return False
        self._busy_action = None
        self._busy_address = None
        self.scan_button.setEnabled(True)
        self._render_devices()
        return True

    def set_connected_address(self, address: str | None) -> None:
        if self._connected_address == address:
            return
        self._connected_address = address
        self._render_devices()

    def set_terminal_address(self, address: str | None) -> None:
        if self._terminal_address == address:
            return
        self._terminal_address = address
        self._render_devices()

    def set_pairing_state(self, address: str, paired: bool) -> None:
        for device in self._devices:
            if device.address == address:
                device.paired = paired
                break
        self._render_devices()

    def _clear_device_rows(self) -> None:
        while self.device_layout.count():
            item = self.device_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()

    def show_devices(self, devices: list[DeviceRecord]) -> None:
        def rssi_value(device: DeviceRecord) -> int:
            try:
                return int(device.rssi)
            except (TypeError, ValueError):
                return -999

        self._devices = sorted(devices, key=rssi_value, reverse=True)
        self._render_devices()

    def _filtered_devices(self) -> list[DeviceRecord]:
        value = self.search_input.text().strip()
        if not value:
            return self._devices
        mode = str(self.search_mode.currentData())
        matcher = ProjectConfig("临时筛选", mode, value)
        return [
            device
            for device in self._devices
            if matcher.matches(device.name, device.address)
        ]

    def _render_devices(self) -> None:
        self._clear_device_rows()

        devices = self._filtered_devices()
        if not devices:
            empty = QLabel(self._empty_text)
            empty.setObjectName("hintLabel")
            empty.setAlignment(Qt.AlignCenter)
            self.device_layout.addWidget(empty)
            self.device_layout.addStretch()
            return

        for device in devices:
            row = QFrame()
            row.setObjectName("rowCard")

            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(12, 8, 8, 8)
            row_layout.setSpacing(8)

            info_layout = QVBoxLayout()
            info_layout.setSpacing(4)

            name_label = ElidingLabel(device.name)
            name_label.setObjectName("deviceNameLabel")
            connection_text = "已连接" if device.address == self._connected_address else "未连接"
            pairing_text = "已配对" if device.paired else "未配对"
            meta_label = ElidingLabel(
                f"地址: {device.address}    RSSI: {device.rssi}    "
                f"状态: {connection_text}    配对: {pairing_text}"
            )
            meta_label.setObjectName("rowHintLabel")

            info_layout.addWidget(name_label)
            info_layout.addWidget(meta_label)

            pairing_busy = (
                self._busy_action == "pair" and self._busy_address == device.address
            )
            pairing_button = QPushButton(
                "正在配对..." if pairing_busy else "删除配对" if device.paired else "配对"
            )
            pairing_button.setObjectName("busyButton" if pairing_busy else "secondaryButton")
            if device.paired:
                pairing_button.clicked.connect(
                    lambda _checked=False, addr=device.address: self._on_unpair(addr)
                )
            else:
                pairing_button.clicked.connect(
                    lambda _checked=False, addr=device.address: self._on_pair(addr)
                )
            pairing_button.setEnabled(self._busy_action is None)

            connected = device.address == self._connected_address
            enterable = connected or (
                device.paired and device.address == self._terminal_address
            )
            connecting_busy = (
                self._busy_action == "connect" and self._busy_address == device.address
            )
            connect_button = QPushButton("正在连接..." if connecting_busy else "连接")
            connect_button.setObjectName(
                "busyButton" if connecting_busy else "secondaryButton" if connected else "accentButton"
            )
            if not connected:
                connect_button.clicked.connect(
                    lambda _checked=False, addr=device.address: self._on_connect(addr)
                )
            connect_button.setEnabled(self._busy_action is None and not connected)

            action_widget = QWidget()
            action_layout = QHBoxLayout(action_widget)
            action_layout.setContentsMargins(0, 0, 0, 0)
            action_layout.setSpacing(4)
            action_layout.addWidget(pairing_button)
            action_layout.addWidget(connect_button)
            if enterable:
                enter_button = QPushButton("进入")
                enter_button.setObjectName("accentButton")
                enter_button.clicked.connect(
                    lambda _checked=False, addr=device.address: self._on_enter(addr)
                )
                enter_button.setEnabled(self._busy_action is None)

                action_layout.addWidget(enter_button)
            if connected:
                disconnect_button = QPushButton("断开连接")
                disconnect_button.setObjectName("secondaryButton")
                disconnect_button.clicked.connect(self._on_disconnect)
                disconnect_button.setEnabled(self._busy_action is None)

                action_layout.addWidget(disconnect_button)

            action_widget.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Preferred)

            row_layout.addLayout(info_layout, 1)
            row_layout.addWidget(action_widget)

            self.device_layout.addWidget(row)

        self.device_layout.addStretch()


class IntervalLineEdit(QLineEdit):
    """Compact non-negative millisecond editor without a business maximum."""

    def __init__(self, value: int = 1000) -> None:
        super().__init__()
        self.setValidator(QRegularExpressionValidator(QRegularExpression(r"\d*"), self))
        self.setValue(value)
        self.setToolTip("0 表示关闭定时；非0值最小为10 ms。鼠标滚轮每次调整10 ms。")

    def value(self) -> int:
        text = self.text().strip()
        return int(text) if text else 0

    def setValue(self, value: int) -> None:
        normalized = 0 if value <= 0 else max(10, int(value))
        self.setText(str(normalized))

    def wheelEvent(self, event) -> None:
        current = self.value()
        if event.angleDelta().y() > 0:
            self.setValue(10 if current == 0 else current + 10)
        else:
            self.setValue(0 if current <= 10 else max(10, current - 10))
        event.accept()


def compact_mode_selector_width(combo: QComboBox, text_scale: int) -> int:
    """Return the width of the widest mode label without an empty arrow gutter."""
    factor = normalize_ui_scale(text_scale) / 100
    widest_label = max(
        (
            combo.fontMetrics().horizontalAdvance(combo.itemText(index))
            for index in range(combo.count())
        ),
        default=0,
    )
    return max(round(48 * factor), widest_label + round(16 * factor))


class CommandRow(QFrame):
    QT_TIMER_MAX_MS = 2_000_000_000

    def __init__(
        self,
        dispatch_payload: Callable[[bytes, bool], bool],
        on_remove: Callable[["CommandRow"], None],
        config: CommandConfig | None = None,
    ) -> None:
        super().__init__()
        self._dispatch_payload = dispatch_payload
        self._on_remove = on_remove
        self._connected = False
        self.setObjectName("commandRow")

        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._handle_timer_timeout)
        self._timer_interval_ms = 0
        self._timer_remaining_ms = 0
        self._timer_chunk_ms = 0

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(4)

        command_line = QHBoxLayout()
        command_line.setSpacing(4)
        self.command_line = command_line

        self.mode_box = QComboBox()
        self.mode_box.addItems(SEND_MODES)
        self.mode_box.setProperty("compact", True)
        self.mode_box.setProperty("modeSelector", True)
        self.mode_box.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.mode_box.setCurrentText("字符串")

        self.content_input = QLineEdit()
        self.content_input.setObjectName("commandInput")
        self.content_input.setPlaceholderText("命令内容")
        self.content_input.setProperty("compact", True)
        self.content_input.setMinimumWidth(80)

        self.interval_spin = IntervalLineEdit(1000)
        self.interval_spin.setProperty("compact", True)
        self.interval_spin.setMinimumWidth(72)
        self.interval_spin.editingFinished.connect(self._normalize_interval)

        self.send_button = QPushButton("哈气")
        self.send_button.setObjectName("accentButton")
        self.send_button.setProperty("compact", True)
        self.send_button.clicked.connect(self._handle_send)

        self.timer_button = QPushButton("定时")
        self.timer_button.setObjectName("secondaryButton")
        self.timer_button.setProperty("compact", True)
        self.timer_button.clicked.connect(self._toggle_timer)

        self.delete_button = QPushButton("删除")
        self.delete_button.setObjectName("dangerButton")
        self.delete_button.setProperty("compact", True)
        self.delete_button.clicked.connect(lambda: self._on_remove(self))

        command_line.addWidget(self.mode_box)
        command_line.addWidget(self.content_input)
        command_line.addWidget(self.interval_spin)
        command_line.addWidget(self.send_button)
        command_line.addWidget(self.timer_button)
        command_line.addWidget(self.delete_button)
        command_line.addStretch()

        layout.addLayout(command_line)
        self.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Fixed)

        if isinstance(config, CommandConfig):
            self.load_config(config)
        self.set_connected(False)
        self.apply_ui_scale(UI_SCALE_DEFAULT, UI_SCALE_DEFAULT)

    def apply_ui_scale(self, text_scale: int, button_scale: int) -> None:
        del button_scale  # Button width follows QSS padding; data fields follow text scale.
        factor = normalize_ui_scale(text_scale) / 100
        self.mode_box.setFixedWidth(compact_mode_selector_width(self.mode_box, text_scale))
        self.content_input.setFixedWidth(max(150, round(188 * factor)))
        interval_digits = self.interval_spin.fontMetrics().horizontalAdvance("99999")
        self.interval_spin.setFixedWidth(interval_digits + round(18 * factor))
        self.refresh_minimum_width()

    def refresh_minimum_width(self) -> int:
        try:
            layout = self.layout()
        except RuntimeError:
            return 0
        if layout is None:
            return 0
        try:
            margins = layout.contentsMargins()
        except RuntimeError:
            return 0
        widgets = (
            self.mode_box,
            self.content_input,
            self.interval_spin,
            self.send_button,
            self.timer_button,
            self.delete_button,
        )
        try:
            widths = [
                max(
                    widget.minimumWidth(),
                    widget.minimumSizeHint().width(),
                    widget.sizeHint().width(),
                )
                for widget in widgets
            ]
        except RuntimeError:
            return 0
        width = (
            margins.left()
            + margins.right()
            + sum(widths)
            + self.command_line.spacing() * (len(widgets) - 1)
        )
        self.setMinimumWidth(width)
        self.updateGeometry()
        return width

    def load_config(self, config: CommandConfig) -> None:
        if config.mode in SEND_MODES:
            self.mode_box.setCurrentText(config.mode)
        interval = config.interval_ms
        self.interval_spin.setValue(0 if interval <= 0 else max(10, interval))
        self.content_input.setText(config.content)

    def to_config(self) -> CommandConfig:
        return CommandConfig(
            mode=self.mode_box.currentText(),
            interval_ms=self._validated_interval(),
            content=self.content_input.text(),
        )

    def set_connected(self, connected: bool) -> None:
        self._connected = connected
        if not connected:
            self.stop_timer()
        self.send_button.setEnabled(connected)
        self.timer_button.setEnabled(connected)

    def stop_timer(self) -> None:
        if self.timer.isActive():
            self.timer.stop()
        self.timer_button.setText("定时")
        self._timer_interval_ms = 0
        self._timer_remaining_ms = 0
        self._timer_chunk_ms = 0
        self._set_timer_button_active(False)

    def _toggle_timer(self) -> None:
        if self.timer.isActive():
            self.stop_timer()
            return

        if not self._connected:
            return

        payload = self._build_payload(show_error=True)
        if payload is None:
            return

        interval = self._validated_interval()
        if interval == 0:
            QMessageBox.information(self, "定时发送", "间隔为0时不启动定时发送。")
            return
        self.interval_spin.setValue(interval)
        self._timer_interval_ms = interval
        self._schedule_timer(interval)
        self.timer_button.setText("停止定时")
        self._set_timer_button_active(True)

    def _validated_interval(self) -> int:
        value = self.interval_spin.value()
        return 0 if value <= 0 else max(10, value)

    def _normalize_interval(self) -> None:
        self.interval_spin.setValue(self._validated_interval())

    def _schedule_timer(self, remaining_ms: int) -> None:
        self._timer_remaining_ms = max(0, remaining_ms)
        self._timer_chunk_ms = min(self._timer_remaining_ms, self.QT_TIMER_MAX_MS)
        if self._timer_chunk_ms > 0:
            self.timer.start(self._timer_chunk_ms)

    def _set_timer_button_active(self, active: bool) -> None:
        self.timer_button.setProperty("timerActive", active)
        self.timer_button.style().unpolish(self.timer_button)
        self.timer_button.style().polish(self.timer_button)
        self.timer_button.update()

    def _handle_send(self) -> None:
        payload = self._build_payload(show_error=True)
        if payload is None:
            return
        self._dispatch_payload(payload, False)

    def _handle_timer_timeout(self) -> None:
        if self._timer_interval_ms > 0 and self._timer_remaining_ms > self._timer_chunk_ms:
            self._schedule_timer(self._timer_remaining_ms - self._timer_chunk_ms)
            return
        payload = self._build_payload(show_error=False)
        if payload is None or not self._dispatch_payload(payload, True):
            self.stop_timer()
            return
        if self._timer_interval_ms > 0:
            self._schedule_timer(self._timer_interval_ms)

    def _build_payload(self, show_error: bool) -> bytes | None:
        try:
            return parse_payload(self.mode_box.currentText(), self.content_input.text())
        except ValueError as exc:
            if show_error:
                QMessageBox.critical(self, "命令发送", str(exc))
            return None


class TerminalPage(QWidget):
    def __init__(
        self,
        on_back,
        on_disconnect,
        on_manual_send,
        on_reconnect,
        on_pair,
        on_unpair,
        on_clear_log_cache,
        on_save_rx_toggled,
        dispatch_payload: Callable[[bytes, bool], bool],
        on_import_commands,
        on_export_commands,
        on_cloud_import_commands,
        on_cloud_upload_commands,
        on_share_logs=None,
    ) -> None:
        super().__init__()
        self.setObjectName("pageRoot")
        self._dispatch_payload = dispatch_payload
        self.command_rows: list[CommandRow] = []
        self._log_entries: list[LogEntry] = []
        self._visible_log_bytes = 0
        self._connected_state = False
        self._connected_name = ""
        self._connected_address = ""
        self._connected_rssi = "--"
        self._paired_state = False
        self._ui_text_scale = UI_SCALE_DEFAULT
        self._ui_button_scale = UI_SCALE_DEFAULT
        self._log_scroll_timer = QTimer(self)
        self._log_scroll_timer.setSingleShot(True)
        self._log_scroll_timer.timeout.connect(self._apply_log_scroll)
        self._command_scroll_timer = QTimer(self)
        self._command_scroll_timer.setSingleShot(True)
        self._command_scroll_timer.timeout.connect(self._apply_command_scroll)

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        self.page_scroll = QScrollArea()
        self.page_scroll.setObjectName("pageScroll")
        self.page_scroll.setWidgetResizable(True)
        self.page_scroll.setFrameShape(QFrame.NoFrame)
        self.page_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.content_widget = QWidget()
        self.content_widget.setObjectName("pageRoot")
        layout = QVBoxLayout(self.content_widget)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(8)
        layout.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        self.page_scroll.setWidget(self.content_widget)
        root_layout.addWidget(self.page_scroll)

        self.top_bar = QVBoxLayout()
        self.top_bar.setSpacing(6)
        info_widget = QWidget()
        info_row = QHBoxLayout(info_widget)
        info_row.setContentsMargins(0, 0, 0, 0)
        info_row.setSpacing(8)
        self.back_button = QPushButton("断开并返回")
        self.back_button.setObjectName("secondaryButton")
        self.back_button.clicked.connect(on_back)

        self.device_label = ElidingLabel("未连接设备")
        self.device_label.setObjectName("sectionLabel")

        self.save_rx_checkbox = QCheckBox("保存收到日志")
        self.save_rx_checkbox.setObjectName("saveCheckBox")
        self.save_rx_checkbox.toggled.connect(on_save_rx_toggled)

        self.clear_log_button = QPushButton("清空缓存")
        self.clear_log_button.setObjectName("secondaryButton")
        self.clear_log_button.setProperty("compact", True)
        self.clear_log_button.clicked.connect(on_clear_log_cache)

        self.share_log_button = QPushButton("分享日志")
        self.share_log_button.setObjectName("secondaryButton")
        self.share_log_button.setProperty("compact", True)
        self.share_log_button.setToolTip(
            "生成日志 TXT、复制为文件并在资源管理器中定位"
        )
        if on_share_logs is not None:
            self.share_log_button.clicked.connect(on_share_logs)
        self.share_log_button.setEnabled(False)

        self.reconnect_button = QPushButton("重连")
        self.reconnect_button.setObjectName("accentButton")
        self.reconnect_button.setProperty("compact", True)
        self.reconnect_button.clicked.connect(on_reconnect)

        self.disconnect_button = QPushButton("断开")
        self.disconnect_button.setObjectName("secondaryButton")
        self.disconnect_button.setProperty("compact", True)
        self.disconnect_button.clicked.connect(on_disconnect)

        self.pair_button = QPushButton("配对")
        self.pair_button.setObjectName("secondaryButton")
        self.pair_button.setProperty("compact", True)
        self.pair_button.clicked.connect(on_pair)

        self.unpair_button = QPushButton("删除配对")
        self.unpair_button.setObjectName("dangerButton")
        self.unpair_button.setProperty("compact", True)
        self.unpair_button.clicked.connect(on_unpair)

        info_row.addWidget(self.back_button)
        info_row.addWidget(self.device_label, 1)
        self.top_action_row = FlowWidget(horizontal_spacing=8, vertical_spacing=6)
        self.top_action_row.addWidget(self.clear_log_button)
        self.top_action_row.addWidget(self.save_rx_checkbox)
        self.top_action_row.addWidget(self.share_log_button)
        self.top_action_row.addWidget(self.disconnect_button)
        self.top_action_row.addWidget(self.pair_button)
        self.top_action_row.addWidget(self.unpair_button)
        self.top_action_row.addWidget(self.reconnect_button)
        self.top_action_row.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Preferred)
        self.log_action_row = self.top_action_row
        self.connection_action_row = self.top_action_row
        self.responsive_header = ResponsiveHeader(info_widget, self.top_action_row)
        self.top_bar.addWidget(self.responsive_header)

        self.uuid_label = QLabel("")
        self.uuid_label.setObjectName("subTitleLabel")
        self.uuid_label.setWordWrap(True)

        self.status_label = QLabel("连接成功后可收发数据。")
        self.status_label.setObjectName("subTitleLabel")
        self.status_label.setWordWrap(True)

        self.splitter = QSplitter(Qt.Horizontal)
        self.splitter.setChildrenCollapsible(False)

        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(10)

        self.log_output = QPlainTextEdit()
        self.log_output.setObjectName("logOutput")
        self.log_output.setReadOnly(True)

        send_card = QFrame()
        send_card.setObjectName("card")
        send_layout = QVBoxLayout(send_card)
        send_layout.setContentsMargins(14, 14, 14, 14)
        send_layout.setSpacing(8)

        mode_row = FlowWidget(horizontal_spacing=8, vertical_spacing=6)
        self.mode_box = QComboBox()
        self.mode_box.addItems(SEND_MODES)
        self.mode_box.setProperty("compact", True)
        self.mode_box.setProperty("modeSelector", True)
        self.mode_box.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.mode_box.setCurrentText("字符串")
        self.mode_box.setToolTip(r"字符串模式支持 \r \n \t \xAA 这类转义")

        self.show_timestamp_checkbox = QCheckBox("时间")
        self.show_hex_checkbox = QCheckBox("HEX")
        self.show_utf8_checkbox = QCheckBox("UTF-8")
        self.auto_scroll_checkbox = QCheckBox("滚动")
        for checkbox in (
            self.show_timestamp_checkbox,
            self.show_hex_checkbox,
            self.show_utf8_checkbox,
            self.auto_scroll_checkbox,
        ):
            checkbox.setObjectName("globalLogOptionCheckBox")
            checkbox.setChecked(True)
        self.auto_scroll_checkbox.toggled.connect(self._on_auto_scroll_toggled)

        mode_row.addWidget(self.mode_box)
        mode_row.addWidget(self.show_timestamp_checkbox)
        mode_row.addWidget(self.show_hex_checkbox)
        mode_row.addWidget(self.show_utf8_checkbox)
        mode_row.addWidget(self.auto_scroll_checkbox)

        self.input_box = QTextEdit()
        self.input_box.setObjectName("inputBox")
        self.input_box.setFixedHeight(72)

        self.manual_send_button = QPushButton("哈气")
        self.manual_send_button.setObjectName("accentButton")
        self.manual_send_button.clicked.connect(on_manual_send)

        send_layout.addWidget(mode_row)
        send_layout.addWidget(self.input_box)
        send_layout.addWidget(self.manual_send_button, alignment=Qt.AlignRight)

        left_layout.addWidget(self.log_output, 1)
        left_layout.addWidget(send_card)

        self.right_panel = QFrame()
        self.right_panel.setObjectName("card")
        right_layout = QVBoxLayout(self.right_panel)
        right_layout.setContentsMargins(12, 12, 12, 12)
        right_layout.setSpacing(6)

        self.command_header_scroll = QScrollArea()
        self.command_header_scroll.setObjectName("commandHeaderScroll")
        self.command_header_scroll.setFrameShape(QFrame.NoFrame)
        self.command_header_scroll.setWidgetResizable(True)
        self.command_header_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.command_header_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.command_header_scroll.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.command_header_widget = QWidget()
        command_title_layout = QHBoxLayout(self.command_header_widget)
        command_title_layout.setContentsMargins(0, 0, 0, 0)
        command_title_layout.setSpacing(4)
        command_title = QLabel("自定义命令")
        command_title.setObjectName("fieldLabel")

        self.add_button = QPushButton("新增")
        self.add_button.setObjectName("secondaryButton")
        self.add_button.setProperty("compact", True)
        self.add_button.clicked.connect(self.handle_add_command_row)

        self.import_button = QPushButton("本地导入")
        self.import_button.setObjectName("secondaryButton")
        self.import_button.setProperty("compact", True)
        self.import_button.clicked.connect(on_import_commands)

        self.export_button = QPushButton("本地导出")
        self.export_button.setObjectName("secondaryButton")
        self.export_button.setProperty("compact", True)
        self.export_button.clicked.connect(on_export_commands)

        self.cloud_import_button = QPushButton("云端导入")
        self.cloud_import_button.setObjectName("secondaryButton")
        self.cloud_import_button.setProperty("compact", True)
        self.cloud_import_button.clicked.connect(on_cloud_import_commands)

        self.cloud_upload_button = QPushButton("上传云端")
        self.cloud_upload_button.setObjectName("accentButton")
        self.cloud_upload_button.setProperty("compact", True)
        self.cloud_upload_button.clicked.connect(on_cloud_upload_commands)

        command_title_layout.addWidget(command_title)
        command_title_layout.addStretch()
        command_title_layout.addWidget(self.add_button)
        command_title_layout.addWidget(self.import_button)
        command_title_layout.addWidget(self.export_button)
        command_title_layout.addWidget(self.cloud_import_button)
        command_title_layout.addWidget(self.cloud_upload_button)
        self.command_header_scroll.setWidget(self.command_header_widget)

        command_hint = QLabel(f"文件: {COMMANDS_FILE_NAME}")
        command_hint.setObjectName("hintLabel")

        self.command_scroll = QScrollArea()
        self.command_scroll.setWidgetResizable(False)
        self.command_scroll.setObjectName("deviceScroll")
        self.command_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.command_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)

        self.command_container = QWidget()
        self.command_layout = QVBoxLayout(self.command_container)
        self.command_layout.setContentsMargins(0, 0, 0, 0)
        self.command_layout.setSpacing(4)
        self.command_layout.addStretch()
        self.command_scroll.setWidget(self.command_container)

        right_layout.addWidget(self.command_header_scroll)
        right_layout.addWidget(command_hint)
        right_layout.addWidget(self.command_scroll, 1)

        self.left_panel = left_panel
        left_panel.setMinimumWidth(176)
        self.right_panel.setMinimumWidth(260)
        self.splitter.addWidget(left_panel)
        self.splitter.addWidget(self.right_panel)
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([580, 580])

        layout.addLayout(self.top_bar)
        layout.addWidget(self.uuid_label)
        layout.addWidget(self.status_label)
        layout.addWidget(self.splitter, 1)

        self.add_command_row()
        self.set_ui_scale(self._ui_text_scale, self._ui_button_scale)
        self.set_pairing_state(False, has_device=False)
        self.set_connection_state(False, can_reconnect=False)

    def set_connection_info(self, record: DeviceRecord, write_uuid: str, notify_uuid: str) -> None:
        self._connected_name = record.name
        self._connected_address = record.address
        self._connected_rssi = record.rssi
        self.set_pairing_state(record.paired, has_device=True)
        self._refresh_device_label()
        self.uuid_label.setText(f"写特征: {write_uuid}    通知特征: {notify_uuid}")

    def update_connected_rssi(self, rssi: str) -> None:
        self._connected_rssi = rssi
        self._refresh_device_label()

    def _refresh_device_label(self) -> None:
        if not self._connected_address:
            self.device_label.setText("未连接设备")
            return
        self.device_label.setText(
            f"{self._connected_name}  |  {self._connected_address}  |  "
            f"RSSI: {self._connected_rssi}  |  {'已配对' if self._paired_state else '未配对'}"
        )

    @property
    def current_address(self) -> str:
        return self._connected_address

    @property
    def current_device_name(self) -> str:
        return self._connected_name or "BLE设备"

    def current_log_text(self) -> str:
        return "\n".join(entry.message for entry in self._log_entries)

    def set_pairing_state(self, paired: bool, has_device: bool = True) -> None:
        self._paired_state = paired
        self.pair_button.setEnabled(has_device and not paired)
        self.unpair_button.setEnabled(has_device and paired)
        self._refresh_device_label()

    def set_status(self, text: str) -> None:
        self.status_label.setText(text)

    def set_connection_state(self, connected: bool, can_reconnect: bool) -> None:
        self._connected_state = connected
        self.mode_box.setEnabled(connected)
        self.input_box.setEnabled(connected)
        self.manual_send_button.setEnabled(connected)
        self.disconnect_button.setEnabled(connected)
        self.reconnect_button.setEnabled(can_reconnect)
        for row in self.command_rows:
            row.set_connected(connected)

    def add_log(self, message: str, tag: str = "sys") -> None:
        entry = LogEntry(tag=tag, message=message, byte_len=len(f"{message}\n".encode("utf-8")))
        self._log_entries.append(entry)
        self._visible_log_bytes += entry.byte_len
        self.share_log_button.setEnabled(True)

        trimmed = False
        while self._visible_log_bytes > MAX_VISIBLE_LOG_BYTES and len(self._log_entries) > 1:
            removed = self._log_entries.pop(0)
            self._visible_log_bytes -= removed.byte_len
            trimmed = True

        if trimmed:
            self._render_log_entries()
        else:
            self._append_log_entry(entry)
        if self.auto_scroll_checkbox.isChecked():
            self._scroll_log_to_bottom()

    def clear_logs(self) -> None:
        self._log_entries.clear()
        self._visible_log_bytes = 0
        self.log_output.clear()
        self.share_log_button.setEnabled(False)

    def _render_log_entries(self) -> None:
        current_cursor = self.log_output.textCursor()
        anchor = current_cursor.anchor()
        position = current_cursor.position()
        scroll_value = self.log_output.verticalScrollBar().value()
        self.log_output.clear()
        for entry in self._log_entries:
            self._append_log_entry(entry)
        document_end = max(0, self.log_output.document().characterCount() - 1)
        restored_cursor = QTextCursor(self.log_output.document())
        restored_cursor.setPosition(min(anchor, document_end))
        restored_cursor.setPosition(
            min(position, document_end),
            QTextCursor.MoveMode.KeepAnchor,
        )
        self.log_output.setTextCursor(restored_cursor)
        self.log_output.verticalScrollBar().setValue(scroll_value)

    def _on_auto_scroll_toggled(self, enabled: bool) -> None:
        if enabled:
            self._scroll_log_to_bottom()

    def _append_log_entry(self, entry: LogEntry) -> None:
        # Use a document-only cursor so incoming BLE data does not move the
        # user's visible caret, clear their selection, or force the view down.
        cursor = QTextCursor(self.log_output.document())
        cursor.movePosition(QTextCursor.MoveOperation.End)
        if self.log_output.document().characterCount() > 1:
            cursor.insertBlock()

        window = self.window()
        theme = getattr(window, "active_theme", lambda: LIGHT_THEME)()
        if entry.tag == "tx":
            base_color = theme.log_tx
            utf8_color = theme.log_tx_utf8
        elif entry.tag == "rx":
            base_color = theme.log_rx
            utf8_color = theme.log_rx_utf8
        elif entry.tag == "err":
            base_color = theme.log_error
            utf8_color = theme.log_error
        else:
            base_color = theme.log_text
            utf8_color = theme.log_text

        spans: list[tuple[int, int, str, bool]] = []
        timestamp_match = LOG_TIMESTAMP_PATTERN.match(entry.message)
        if timestamp_match is not None:
            spans.append(
                (
                    timestamp_match.start(),
                    timestamp_match.end(),
                    theme.log_timestamp,
                    True,
                )
            )
        for separator_match in re.finditer(
            re.escape(LOG_SECTION_SEPARATOR),
            entry.message,
        ):
            spans.append(
                (
                    separator_match.start(),
                    separator_match.end(),
                    theme.log_separator,
                    True,
                )
            )
        if entry.tag in {"tx", "rx"}:
            utf8_start = entry.message.find("UTF8:")
            if utf8_start >= 0:
                spans.append(
                    (
                        utf8_start,
                        len(entry.message),
                        utf8_color,
                        False,
                    )
                )

        position = 0
        for start, end, color, bold in sorted(spans):
            if start < position:
                continue
            self._insert_log_text(cursor, entry.message[position:start], base_color)
            self._insert_log_text(cursor, entry.message[start:end], color, bold)
            position = end
        self._insert_log_text(cursor, entry.message[position:], base_color)

    @staticmethod
    def _insert_log_text(
        cursor: QTextCursor,
        text: str,
        color: str,
        bold: bool = False,
    ) -> None:
        if not text:
            return
        text_format = QTextCharFormat()
        text_format.setForeground(QColor(color))
        if bold:
            text_format.setFontWeight(QFont.Weight.DemiBold)
        cursor.insertText(text, text_format)

    def _scroll_log_to_bottom(self) -> None:
        self._log_scroll_timer.start(0)

    def _apply_log_scroll(self) -> None:
        scroll_bar = self.log_output.verticalScrollBar()
        scroll_bar.setValue(scroll_bar.maximum())

    def _scroll_commands_to_bottom(self) -> None:
        self._command_scroll_timer.start(0)

    def _apply_command_scroll(self) -> None:
        try:
            scroll_bar = self.command_scroll.verticalScrollBar()
            scroll_bar.setValue(scroll_bar.maximum())
        except RuntimeError:
            return

    def refresh_command_geometry(self) -> None:
        try:
            rows = list(self.command_rows)
            viewport = self.command_scroll.viewport()
        except RuntimeError:
            return
        row_widths = []
        for row in rows:
            try:
                width = row.refresh_minimum_width()
            except RuntimeError:
                continue
            if width > 0:
                row_widths.append(width)
        row_height = 0
        if row_widths:
            self.command_container.setMinimumWidth(max(row_widths))
        for row in rows:
            try:
                row_height += row.sizeHint().height()
            except RuntimeError:
                continue
        row_height += max(0, len(rows) - 1) * self.command_layout.spacing()
        row_height += 12
        self.command_container.resize(
            max(self.command_container.minimumWidth(), viewport.width()),
            max(row_height, viewport.height()),
        )

        header_layout = self.command_header_widget.layout()
        header_width = 0
        header_height = 0
        if header_layout is not None:
            margins = header_layout.contentsMargins()
            header_width = margins.left() + margins.right()
            visible_items = 0
            for index in range(header_layout.count()):
                item = header_layout.itemAt(index)
                widget = item.widget()
                if widget is None:
                    continue
                hint = widget.sizeHint()
                header_width += hint.width()
                header_height = max(header_height, hint.height())
                visible_items += 1
            header_width += max(0, visible_items - 1) * header_layout.spacing()
        self.command_header_widget.setMinimumWidth(header_width)
        scroll_height = self.command_header_scroll.horizontalScrollBar().sizeHint().height()
        self.command_header_scroll.setFixedHeight(max(32, header_height + scroll_height + 4))

    def set_ui_scale(self, text_scale: int, button_scale: int) -> None:
        self._ui_text_scale = normalize_ui_scale(text_scale)
        self._ui_button_scale = normalize_ui_scale(button_scale)
        self.mode_box.setFixedWidth(
            compact_mode_selector_width(self.mode_box, self._ui_text_scale)
        )
        for row in self.command_rows:
            row.apply_ui_scale(self._ui_text_scale, self._ui_button_scale)
        self.refresh_command_geometry()

    def get_input(self) -> str:
        return self.input_box.toPlainText()

    def get_tx_log_options(self) -> TxLogOptions:
        return TxLogOptions(
            show_timestamp=self.show_timestamp_checkbox.isChecked(),
            show_hex=self.show_hex_checkbox.isChecked(),
            show_utf8=self.show_utf8_checkbox.isChecked(),
        )

    def set_tx_log_options(self, options: TxLogOptions) -> None:
        self.show_timestamp_checkbox.setChecked(options.show_timestamp)
        self.show_hex_checkbox.setChecked(options.show_hex)
        self.show_utf8_checkbox.setChecked(options.show_utf8)

    def clear_input(self) -> None:
        self.input_box.clear()

    def stop_all_timers(self) -> None:
        for row in self.command_rows:
            row.stop_timer()

    def get_command_configs(self) -> list[CommandConfig]:
        return [row.to_config() for row in self.command_rows]

    def load_command_configs(self, configs: list[CommandConfig]) -> None:
        self.clear_command_rows()
        if not configs:
            self.add_command_row()
            return
        for config in configs:
            self.add_command_row(config)
        self.refresh_command_geometry()

    def clear_command_rows(self) -> None:
        existing_rows = list(self.command_rows)
        self.command_rows.clear()
        for row in existing_rows:
            row.stop_timer()
            row.setParent(None)
            row.deleteLater()

    def handle_add_command_row(self) -> None:
        self.add_command_row()

    def add_command_row(self, config: CommandConfig | None = None) -> None:
        row = CommandRow(self._dispatch_payload, self.remove_command_row, config)
        row.apply_ui_scale(self._ui_text_scale, self._ui_button_scale)
        row.set_connected(self._connected_state)
        self.command_rows.append(row)
        self.command_layout.insertWidget(self.command_layout.count() - 1, row)
        self.refresh_command_geometry()
        self._scroll_commands_to_bottom()

    def remove_command_row(self, row: CommandRow) -> None:
        row.stop_timer()
        if row in self.command_rows:
            self.command_rows.remove(row)
        row.setParent(None)
        row.deleteLater()
        if not self.command_rows:
            self.add_command_row()
        else:
            self.refresh_command_geometry()


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowSystemMenuHint
            | Qt.WindowType.WindowMinMaxButtonsHint
        )
        self.setWindowTitle(APP_DISPLAY_NAME)
        self.setMinimumSize(MIN_WINDOW_WIDTH, MIN_WINDOW_HEIGHT)
        self.resize(1180, 780)
        self._closing = False
        self._button_feedback_filter = ButtonFeedbackFilter(self)
        app = QApplication.instance()
        if app is not None:
            configure_application(app)
            self.setWindowIcon(app.windowIcon())
            app.installEventFilter(self._button_feedback_filter)
            app.installEventFilter(self)
        else:
            self.setWindowIcon(get_application_icon())
        self._projects: list[ProjectConfig] = []
        self._project_commands: dict[
            str, tuple[list[CommandConfig], TxLogOptions]
        ] = {}
        self._current_project: ProjectConfig | None = None
        self._scan_running = False
        self._startup_animation_fast = False
        self._startup_animation_ms = STARTUP_ANIMATION_DEFAULT_MS
        self._always_on_top = False
        self._auto_scroll_logs = True
        self._ui_text_scale = UI_SCALE_DEFAULT
        self._ui_button_scale = UI_SCALE_DEFAULT
        self._ui_theme_mode = UI_THEME_SYSTEM
        self._resolved_theme = resolve_ui_theme_mode(self._ui_theme_mode)
        self._startup_animation_started = False
        self._clear_logs_on_next_connect = True
        self._stay_on_scan_after_connect_address: str | None = None
        self._active_device: DeviceRecord | None = None
        self._rx_history: list[str] = []
        self._rx_log_handle: TextIO | None = None
        self._rx_log_path: Path | None = None

        self.app_dir = get_app_directory()
        self.cloud = CloudClient(self.app_dir)
        self.commands_path = self.app_dir / COMMANDS_FILE_NAME
        self.projects_dir = self.app_dir / PROJECTS_DIR_NAME
        self.projects_path = self.projects_dir / PROJECTS_FILE_NAME
        self.logs_dir = self.app_dir / "LOG"
        self._projects = self.load_project_configs()
        self._startup_animation_ms = random_startup_animation_ms(
            self._startup_animation_fast
        )
        self._current_project = self._projects[0] if self._projects else None
        self.scan_timer = QTimer(self)
        self.scan_timer.setInterval(3000)
        self.scan_timer.timeout.connect(self._scan_tick)

        self.controller = BleController()
        self.controller.scan_finished.connect(self.on_scan_results)
        self.controller.connected.connect(self.on_device_connected)
        self.controller.disconnected.connect(self.on_device_disconnected)
        self.controller.pairing_changed.connect(self.on_pairing_changed)
        self.controller.pairing_prompt.connect(self.on_pairing_prompt)
        self.controller.log_message.connect(self.on_ble_log)
        self.controller.raw_log.connect(self.on_ble_raw_log)
        self.controller.error_occurred.connect(self.on_ble_error)
        self.controller.status_changed.connect(self.on_ble_status)

        self.window_root = QWidget()
        self.window_root.setObjectName("windowRoot")
        window_layout = QVBoxLayout(self.window_root)
        window_layout.setContentsMargins(0, 0, 0, 0)
        window_layout.setSpacing(0)
        self.title_bar = AppTitleBar(
            self.configure_ui_settings,
            self.toggle_always_on_top,
        )
        self.stack = QStackedWidget()
        window_layout.addWidget(self.title_bar)
        window_layout.addWidget(self.stack, 1)
        self.setCentralWidget(self.window_root)

        self.startup_page = StartupVideoPage(
            get_resource_path(STARTUP_VIDEO_SHORT_RESOURCE),
            get_resource_path(STARTUP_VIDEO_FULL_RESOURCE),
        )
        self.startup_page.finished.connect(self.on_startup_animation_finished)
        self.home_page = HomePage(
            self.open_project,
            self.add_project,
            self.configure_cloud_account,
            self.import_projects,
            self.export_projects,
            self.cloud_import_projects,
            self.cloud_upload_projects,
            self.configure_startup_animation,
            self.edit_project,
            self.delete_project,
            self.projects_path,
        )
        self.scan_page = ScanPage(
            self.show_home,
            self.scan_devices,
            self.connect_device,
            self.pair_device,
            self.unpair_device,
            self.enter_connected_device,
            self.disconnect_and_back,
        )
        self.terminal_page = TerminalPage(
            self.disconnect_and_back,
            self.disconnect_only,
            self.send_data,
            self.reconnect_device,
            self.pair_active_device,
            self.unpair_active_device,
            self.clear_log_cache,
            self.on_save_rx_logs_toggled,
            self.dispatch_payload,
            self.import_commands,
            self.export_commands,
            self.cloud_import_commands,
            self.cloud_upload_commands,
            self.copy_and_reveal_logs,
        )
        self.terminal_page.auto_scroll_checkbox.setChecked(self._auto_scroll_logs)
        self.terminal_page.auto_scroll_checkbox.toggled.connect(
            self.on_auto_scroll_logs_changed
        )
        for checkbox in (
            self.terminal_page.show_timestamp_checkbox,
            self.terminal_page.show_hex_checkbox,
            self.terminal_page.show_utf8_checkbox,
        ):
            checkbox.toggled.connect(self.on_log_options_changed)

        self.stack.addWidget(self.startup_page)
        self.stack.addWidget(self.home_page)
        self.stack.addWidget(self.scan_page)
        self.stack.addWidget(self.terminal_page)

        self.apply_styles()
        self.home_page.set_projects(self._projects)
        self._update_cloud_status()
        self._load_initial_project_commands()
        self.title_bar.set_topmost(self._always_on_top)
        if self._always_on_top:
            self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.show_home()
        self.stack.setCurrentWidget(self.startup_page)
        if self.cloud.is_logged_in:
            QTimer.singleShot(100, self._restore_cloud_session)

    @staticmethod
    def _with_time(text: str) -> str:
        return f"[{current_time_text()}] {text}"

    def configure_ui_settings(self) -> None:
        dialog = UiSettingsDialog(
            self._ui_text_scale,
            self._ui_button_scale,
            self._ui_theme_mode,
            self._preview_ui_scale,
            self,
        )
        if dialog.exec() != QDialog.Accepted:
            return
        self._ui_text_scale, self._ui_button_scale = dialog.values()
        self._ui_theme_mode = dialog.theme_mode()
        self._resolved_theme = resolve_ui_theme_mode(self._ui_theme_mode)
        self.apply_styles()
        self.save_project_configs(show_feedback=False)

    def _preview_ui_scale(
        self,
        text_scale: int,
        button_scale: int,
        theme_mode: str | None = None,
    ) -> None:
        self._ui_text_scale = normalize_ui_scale(text_scale)
        self._ui_button_scale = normalize_ui_scale(button_scale)
        if theme_mode is not None:
            self._ui_theme_mode = normalize_ui_theme_mode(theme_mode)
        self._resolved_theme = resolve_ui_theme_mode(self._ui_theme_mode)
        self.apply_styles()

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange and hasattr(self, "title_bar"):
            self.title_bar.set_maximized(self.isMaximized())
            QTimer.singleShot(0, self._apply_windows_resizable_frame)
        theme_events = {
            QEvent.Type.ApplicationPaletteChange,
            QEvent.Type.PaletteChange,
        }
        if hasattr(QEvent.Type, "ThemeChange"):
            theme_events.add(QEvent.Type.ThemeChange)
        if (
            event.type() in theme_events
            and getattr(self, "_ui_theme_mode", UI_THEME_SYSTEM) == UI_THEME_SYSTEM
        ):
            self._handle_system_theme_changed()

    def _handle_system_theme_changed(self) -> None:
        resolved = resolve_ui_theme_mode(self._ui_theme_mode)
        if resolved != self._resolved_theme:
            self._resolved_theme = resolved
            self.apply_styles()

    def _is_resize_enabled(self) -> bool:
        return not self.isMaximized() and not self.isFullScreen()

    def _apply_windows_resizable_frame(self) -> None:
        apply_windows_resizable_style(int(self.winId()))

    def _hit_test_resize_at_global(self, global_point: QPoint) -> int | None:
        local_point = self.mapFromGlobal(global_point)
        return resize_hit_test(
            local_point,
            self.width(),
            self.height(),
            RESIZE_BORDER_PX,
            self._is_resize_enabled(),
        )

    def eventFilter(self, watched, event) -> bool:
        if (
            event.type() == QEvent.Type.MouseButtonPress
            and self._is_resize_enabled()
            and hasattr(event, "button")
            and event.button() == Qt.MouseButton.LeftButton
        ):
            if not isinstance(watched, QWidget):
                return super().eventFilter(watched, event)
            try:
                watched_window = watched.window()
            except RuntimeError:
                watched_window = None
            if watched_window is self:
                if hasattr(event, "position"):
                    local_point = watched.mapTo(self, event.position().toPoint())
                    hit_code = resize_hit_test(
                        local_point,
                        self.width(),
                        self.height(),
                        RESIZE_BORDER_PX,
                        self._is_resize_enabled(),
                    )
                elif hasattr(event, "globalPosition"):
                    hit_code = self._hit_test_resize_at_global(
                        event.globalPosition().toPoint()
                    )
                else:
                    hit_code = self._hit_test_resize_at_global(event.globalPos())
                edges = resize_edges_for_hit(hit_code)
                handle = self.windowHandle()
                if hit_code is not None and handle is not None and handle.startSystemResize(edges):
                    event.accept()
                    return True
        return super().eventFilter(watched, event)

    def nativeEvent(self, event_type, message):
        if isinstance(event_type, str):
            event_type_key = event_type.encode()
        else:
            try:
                event_type_key = bytes(event_type)
            except (TypeError, ValueError):
                event_type_key = b""
        if sys.platform == "win32" and event_type_key in {
            b"windows_generic_MSG",
            b"windows_dispatcher_MSG",
        }:
            msg = wintypes.MSG.from_address(int(message))
            if (
                msg.message == 0x001A  # WM_SETTINGCHANGE
                and self._ui_theme_mode == UI_THEME_SYSTEM
            ):
                QTimer.singleShot(0, self._handle_system_theme_changed)
            if msg.message == 0x0084:  # WM_NCHITTEST
                native_point = native_screen_point_from_lparam(int(msg.lParam))
                native_geometry = get_win32_window_geometry(
                    int(msg.hWnd or int(self.winId()))
                )
                if native_geometry is not None:
                    window_origin, window_width, window_height, dpi = native_geometry
                    resize_hit = native_resize_hit_test(
                        native_point,
                        window_origin,
                        window_width,
                        window_height,
                        dpi,
                        self._is_resize_enabled(),
                    )
                    if resize_hit is not None:
                        return True, resize_hit

                # Qt global coordinates are device-independent; never build
                # them from the native lParam on a mixed-DPI desktop.
                global_point = QCursor.pos()
                maximize_origin = self.title_bar.maximize_button.mapToGlobal(QPoint())
                maximize_rect = QRect(
                    maximize_origin,
                    self.title_bar.maximize_button.size(),
                )
                if maximize_rect.contains(global_point):
                    return True, HTMAXBUTTON  # Enables Windows 11 Snap Layouts.

                title_origin = self.title_bar.mapToGlobal(QPoint())
                title_rect = QRect(title_origin, self.title_bar.size())
                if title_rect.contains(global_point):
                    child = QApplication.widgetAt(global_point)
                    if not isinstance(child, QPushButton):
                        return True, HTCAPTION
        return super().nativeEvent(event_type, message)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._apply_windows_resizable_frame()
        if self._startup_animation_started:
            return
        self._startup_animation_started = True
        QTimer.singleShot(0, self.start_startup_animation)

    def start_startup_animation(self) -> None:
        if self._closing:
            return
        self.stack.setCurrentWidget(self.startup_page)
        self.startup_page.play_for(self._startup_animation_ms)

    def on_startup_animation_finished(self) -> None:
        if not self._closing:
            self.show_home()

    def _update_cloud_status(self) -> None:
        self.home_page.set_account_status(
            self.cloud.is_logged_in,
            self.cloud.username,
        )

    def _restore_cloud_session(self) -> None:
        self.cloud.restore()
        self._update_cloud_status()

    def configure_cloud_account(self) -> None:
        CloudAccountDialog(self.cloud, self).exec()
        self._update_cloud_status()

    def _require_cloud_login(self) -> bool:
        if self.cloud.is_logged_in:
            return True
        dialog = CloudAccountDialog(self.cloud, self)
        dialog.exec()
        self._update_cloud_status()
        return self.cloud.is_logged_in

    @staticmethod
    def _command_to_json(command: CommandConfig, index: int) -> dict[str, object]:
        return {
            "id": f"command-{index + 1}-{uuid4().hex[:8]}",
            "mode": pc_mode_to_cloud(command.mode),
            "intervalMs": command.interval_ms,
            "content": command.content,
        }

    @staticmethod
    def _command_from_json(value: object, index: int) -> CommandConfig | None:
        if not isinstance(value, dict):
            return None
        try:
            interval_ms = int(value.get("intervalMs", value.get("interval_ms", 1000)))
        except (TypeError, ValueError):
            return None
        if interval_ms < 0 or 0 < interval_ms < 10:
            interval_ms = 10
        mode = cloud_mode_to_pc(str(value.get("mode", "HEX")))
        return CommandConfig(
            mode=mode,
            interval_ms=interval_ms,
            content=str(value.get("content", "")),
        )

    @staticmethod
    def _options_from_json(value: object) -> TxLogOptions:
        show_timestamp, show_hex, show_utf8 = display_options_from_json(value)
        return TxLogOptions(show_timestamp, show_hex, show_utf8)

    def _snapshot_current_project(self, persist: bool = False) -> None:
        if self._current_project is None or not hasattr(self, "terminal_page"):
            return
        self._project_commands[self._current_project.project_id] = (
            self.terminal_page.get_command_configs(),
            self.terminal_page.get_tx_log_options(),
        )
        if persist:
            self.save_project_configs(show_feedback=False)

    def _load_project_state(self, project_name: str) -> None:
        project = self._find_project(project_name)
        project_id = project.project_id if project is not None else project_name
        commands, options = self._project_commands.get(
            project_id,
            ([], TxLogOptions()),
        )
        self.terminal_page.set_tx_log_options(options)
        self.terminal_page.load_command_configs(
            [
                CommandConfig(item.mode, item.interval_ms, item.content)
                for item in commands
            ]
        )

    def _load_initial_project_commands(self) -> None:
        if self._current_project is None:
            self.terminal_page.load_command_configs([])
            return
        if self._current_project.project_id in self._project_commands:
            self._load_project_state(self._current_project.name)
            return
        # 首次升级兼容：原全局 commands.txt 迁移到 DE26，但保留原文件作备份。
        if self.commands_path.exists() and self._current_project.name == "DE26":
            self.load_commands(show_feedback=False, show_missing=False, startup=True)
            self._snapshot_current_project(persist=True)
            return
        self._load_project_state(self._current_project.name)

    def _command_payload(self) -> dict[str, object]:
        project_name = self._current_project.name if self._current_project else ""
        project_id = self._current_project.project_id if self._current_project else ""
        return {
            "sourceProjectId": project_id or None,
            "sourceProjectName": project_name or None,
            "displayOptions": display_options_to_json(
                self.terminal_page.get_tx_log_options()
            ),
            "commands": [
                self._command_to_json(command, index)
                for index, command in enumerate(self.terminal_page.get_command_configs())
            ],
        }

    def _project_bundle_payload(self) -> dict[str, object]:
        self._snapshot_current_project()
        projects: list[dict[str, object]] = []
        for project_index, project in enumerate(self._projects):
            commands, options = self._project_commands.get(
                project.project_id,
                ([], TxLogOptions()),
            )
            projects.append(
                {
                    "id": project.project_id,
                    "name": project.name,
                    "matchType": project.match_type,
                    "matchValue": project.match_value,
                    "displayOptions": display_options_to_json(options),
                    "commands": [
                        self._command_to_json(command, command_index)
                        for command_index, command in enumerate(commands)
                    ],
                }
            )
        return {"projects": projects}

    def _project_payload(self, project: ProjectConfig) -> dict[str, object]:
        self._snapshot_current_project()
        commands, options = self._project_commands.get(
            project.project_id,
            ([], TxLogOptions()),
        )
        return {
            "project": {
                "id": project.project_id,
                "name": project.name,
                "matchType": project.match_type,
                "matchValue": project.match_value,
                "displayOptions": display_options_to_json(options),
                "commands": [
                    self._command_to_json(command, index)
                    for index, command in enumerate(commands)
                ],
            }
        }

    def _parse_project_payload(
        self,
        payload: object,
    ) -> tuple[ProjectConfig, list[CommandConfig], TxLogOptions]:
        if not isinstance(payload, dict) or not isinstance(payload.get("project"), dict):
            raise ValueError("云端项目内容无效")
        raw = payload["project"]
        project = ProjectConfig(
            name=str(raw.get("name", "")).strip(),
            match_type=str(raw.get("matchType", MATCH_TYPE_ALL)),
            match_value=str(raw.get("matchValue", "")),
            project_id=str(raw.get("id", "")).strip() or str(uuid4()),
        ).normalized()
        project.validate()
        values = raw.get("commands", [])
        commands = [
            command
            for index, value in enumerate(values if isinstance(values, list) else [])
            if (command := self._command_from_json(value, index)) is not None
        ]
        return project, commands, self._options_from_json(raw.get("displayOptions"))

    @staticmethod
    def _merge_commands(
        target: list[CommandConfig],
        incoming: list[CommandConfig],
    ) -> list[CommandConfig]:
        merged = [CommandConfig(item.mode, item.interval_ms, item.content) for item in target]
        seen = {command_identity(item) for item in merged}
        for item in incoming:
            key = command_identity(item)
            if key not in seen:
                merged.append(CommandConfig(item.mode, item.interval_ms, item.content))
                seen.add(key)
        return merged

    def _choose_local_project(self, title: str) -> ProjectConfig | None:
        if not self._projects:
            QMessageBox.information(self, title, "当前没有本地项目。")
            return None
        names = [project.name for project in self._projects]
        selected, accepted = QInputDialog.getItem(self, title, "选择本地项目：", names, 0, False)
        return self._find_project(selected) if accepted else None

    def _unique_project_name(self, preferred: str, ignored_id: str = "") -> str:
        existing = {
            project.name.casefold()
            for project in self._projects
            if project.project_id != ignored_id
        }
        if preferred.casefold() not in existing:
            return preferred
        number = 2
        while f"{preferred} ({number})".casefold() in existing:
            number += 1
        return f"{preferred} ({number})"

    def _preview_import(self, title: str, project_count: int, command_count: int) -> str | None:
        box = QMessageBox(self)
        box.setWindowTitle(title)
        box.setIcon(QMessageBox.Icon.Question)
        box.setText(f"检测到 {project_count} 个项目、{command_count} 条命令。")
        box.setInformativeText(
            "“替换”会先备份当前配置；“合并”会按项目名和命令内容去重，"
            "同名项目默认保留本地设置。"
        )
        replace_button = box.addButton("替换", QMessageBox.ButtonRole.AcceptRole)
        merge_button = box.addButton("合并", QMessageBox.ButtonRole.ActionRole)
        box.addButton("取消", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is replace_button:
            return "replace"
        if box.clickedButton() is merge_button:
            return "merge"
        return None

    def _backup_local_state(self) -> None:
        backup_dir = self.app_dir / "backups"
        backup_dir.mkdir(parents=True, exist_ok=True)
        backup_path = backup_dir / f"ble_projects_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
        backup_path.write_text(
            encode_document("PROJECT_BUNDLE", self._project_bundle_payload()),
            encoding="utf-8",
        )

    def _apply_command_payload(self, payload: object) -> None:
        if not isinstance(payload, dict):
            raise ValueError("命令列表内容无效")
        raw_commands = payload.get("commands", [])
        if not isinstance(raw_commands, list):
            raise ValueError("命令列表缺少 commands 数组")
        imported = [
            command
            for index, value in enumerate(raw_commands)
            if (command := self._command_from_json(value, index)) is not None
        ]
        action = self._preview_import("导入命令列表", 1, len(imported))
        if action is None:
            return
        if action == "replace":
            self._backup_local_state()
            commands = imported
        else:
            commands = self._merge_commands(
                self.terminal_page.get_command_configs(),
                imported,
            )
        self.terminal_page.load_command_configs(commands)
        self._snapshot_current_project(persist=True)
        QMessageBox.information(self, "导入命令", f"当前项目共有 {len(commands)} 条命令。")

    def _apply_project_bundle(self, payload: object) -> None:
        if not isinstance(payload, dict) or not isinstance(payload.get("projects"), list):
            raise ValueError("项目包缺少 projects 数组")
        imported_projects: list[
            tuple[ProjectConfig, list[CommandConfig], TxLogOptions]
        ] = []
        command_count = 0
        for project_index, raw in enumerate(payload["projects"]):
            if not isinstance(raw, dict):
                continue
            project = ProjectConfig(
                name=str(raw.get("name", "")).strip(),
                match_type=str(raw.get("matchType", raw.get("match_type", MATCH_TYPE_ALL))),
                match_value=str(raw.get("matchValue", raw.get("match_value", ""))),
                project_id=str(raw.get("id", "")).strip() or str(uuid4()),
            ).normalized()
            project.validate()
            raw_commands = raw.get("commands", [])
            commands = [
                command
                for index, value in enumerate(raw_commands if isinstance(raw_commands, list) else [])
                if (command := self._command_from_json(value, index)) is not None
            ]
            command_count += len(commands)
            imported_projects.append(
                (project, commands, self._options_from_json(raw.get("displayOptions")))
            )
        action = self._preview_import(
            "导入项目包",
            len(imported_projects),
            command_count,
        )
        if action is None:
            return
        if action == "replace":
            self._backup_local_state()
            self._projects = [item[0] for item in imported_projects]
            self._project_commands = {
                item[0].project_id: (item[1], item[2]) for item in imported_projects
            }
        else:
            by_name = {project.name: project for project in self._projects}
            for project, commands, options in imported_projects:
                if project.name not in by_name:
                    self._projects.append(project)
                    self._project_commands[project.project_id] = (commands, options)
                    by_name[project.name] = project
                    continue
                local_project = by_name[project.name]
                local_commands, local_options = self._project_commands.get(
                    local_project.project_id,
                    ([], TxLogOptions()),
                )
                seen = {
                    command_identity(item)
                    for item in local_commands
                }
                for item in commands:
                    key = command_identity(item)
                    if key not in seen:
                        local_commands.append(item)
                        seen.add(key)
                self._project_commands[local_project.project_id] = (
                    local_commands,
                    local_options,
                )
        self._current_project = self._projects[0] if self._projects else None
        if self._current_project:
            self._load_project_state(self._current_project.name)
        self.save_project_configs(show_feedback=False)
        self._refresh_projects_home()
        QMessageBox.information(
            self,
            "导入项目包",
            f"当前共有 {len(self._projects)} 个项目。",
        )

    def _apply_single_project(
        self,
        imported_project: ProjectConfig,
        commands: list[CommandConfig],
        options: TxLogOptions,
        title: str,
    ) -> None:
        actions = ["新增为本地项目", "合并命令到已有项目", "替换已有项目"]
        action, accepted = QInputDialog.getItem(
            self,
            title,
            "导入方式：",
            actions,
            0,
            False,
        )
        if not accepted:
            return

        target: ProjectConfig | None = None
        if action != actions[0]:
            target = self._choose_local_project(title)
            if target is None:
                return

        self._backup_local_state()
        if action == actions[0]:
            imported_project.project_id = str(uuid4())
            imported_project.name = self._unique_project_name(imported_project.name)
            self._projects.append(imported_project)
            self._project_commands[imported_project.project_id] = (commands, options)
            selected_project = imported_project
        elif action == actions[1] and target is not None:
            local_commands, local_options = self._project_commands.get(
                target.project_id,
                ([], TxLogOptions()),
            )
            self._project_commands[target.project_id] = (
                self._merge_commands(local_commands, commands),
                local_options,
            )
            selected_project = target
        elif target is not None:
            target.name = self._unique_project_name(imported_project.name, target.project_id)
            target.match_type = imported_project.match_type
            target.match_value = imported_project.match_value
            self._project_commands[target.project_id] = (commands, options)
            selected_project = target
        else:
            return

        self._current_project = selected_project
        self._load_project_state(selected_project.name)
        self.save_project_configs(show_feedback=False)
        self._refresh_projects_home()
        QMessageBox.information(
            self,
            title,
            f"项目“{selected_project.name}”已导入。",
        )

    def _choose_cloud_item(self, item_type: str) -> dict[str, object] | None:
        items = self.cloud.list_items(item_type)
        if not items:
            QMessageBox.information(self, "云端资料", "云端暂时没有可导入的资料。")
            return None
        labels = [
            f"{item['name']} · r{item['revision']} · {item.get('commandCount', 0)}条命令"
            for item in items
        ]
        selected, accepted = QInputDialog.getItem(
            self,
            "选择云端资料",
            "请选择：",
            labels,
            0,
            False,
        )
        if not accepted:
            return None
        return items[labels.index(selected)]

    def _upload_cloud_payload(self, item_type: str, payload: dict[str, object]) -> None:
        items = self.cloud.list_items(item_type)
        box = QMessageBox(self)
        box.setWindowTitle("上传云端")
        box.setText("请选择上传方式")
        new_button = box.addButton("新建一份", QMessageBox.ButtonRole.AcceptRole)
        overwrite_button = box.addButton("覆盖已有", QMessageBox.ButtonRole.ActionRole)
        overwrite_button.setEnabled(bool(items))
        box.addButton("取消", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is new_button:
            name, accepted = QInputDialog.getText(self, "上传云端", "资料名称：")
            if not accepted or not name.strip():
                return
            self.cloud.create_item(item_type, name.strip(), payload)
            QMessageBox.information(self, "上传云端", "已创建新的云端资料。")
            return
        if box.clickedButton() is overwrite_button:
            selected = self._choose_cloud_item(item_type)
            if not selected:
                return
            self.cloud.update_item(
                str(selected["id"]),
                str(selected["name"]),
                payload,
                int(selected["revision"]),
            )
            QMessageBox.information(self, "上传云端", "云端资料已覆盖。")

    def _upload_project_payload(self, payload: dict[str, object]) -> None:
        items = self.cloud.list_items("PROJECT")
        box = QMessageBox(self)
        box.setWindowTitle("上传云端项目")
        box.setText("请选择上传方式")
        new_button = box.addButton("新建云端项目", QMessageBox.ButtonRole.AcceptRole)
        overwrite_button = box.addButton("覆盖已有项目", QMessageBox.ButtonRole.ActionRole)
        merge_button = box.addButton("合并到已有项目", QMessageBox.ButtonRole.ActionRole)
        overwrite_button.setEnabled(bool(items))
        merge_button.setEnabled(bool(items))
        box.addButton("取消", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is new_button:
            default_name = ""
            if isinstance(payload.get("project"), dict):
                default_name = str(payload["project"].get("name", ""))
            name, accepted = QInputDialog.getText(
                self,
                "上传云端项目",
                "云端项目名称：",
                QLineEdit.EchoMode.Normal,
                default_name,
            )
            if accepted and name.strip():
                self.cloud.create_item("PROJECT", name.strip(), payload)
                QMessageBox.information(self, "上传云端项目", "已创建云端项目。")
            return
        if box.clickedButton() not in {overwrite_button, merge_button}:
            return
        selected = self._choose_cloud_item("PROJECT")
        if not selected:
            return
        upload_payload = payload
        if box.clickedButton() is merge_button:
            detail = self.cloud.get_item(str(selected["id"]))
            cloud_project, cloud_commands, cloud_options = self._parse_project_payload(
                detail.get("payload")
            )
            _local_project, local_commands, _local_options = self._parse_project_payload(payload)
            upload_payload = {
                "project": {
                    "id": cloud_project.project_id,
                    "name": cloud_project.name,
                    "matchType": cloud_project.match_type,
                    "matchValue": cloud_project.match_value,
                    "displayOptions": display_options_to_json(cloud_options),
                    "commands": [
                        self._command_to_json(command, index)
                        for index, command in enumerate(
                            self._merge_commands(cloud_commands, local_commands)
                        )
                    ],
                }
            }
        self.cloud.update_item(
            str(selected["id"]),
            str(selected["name"]),
            upload_payload,
            int(selected["revision"]),
        )
        QMessageBox.information(self, "上传云端项目", "云端项目已更新。")

    def import_projects(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "导入项目",
            str(self.app_dir),
            "WZH BLE项目 (*.txt *.json);;所有文件 (*.*)",
        )
        if not path:
            return
        try:
            text = Path(path).read_text(encoding="utf-8-sig")
            item_type, payload = decode_document(text)
            if item_type == "PROJECT_BUNDLE":
                values = payload.get("projects") if isinstance(payload, dict) else None
                candidates = [item for item in values or [] if isinstance(item, dict)]
                if not candidates:
                    raise ValueError("旧项目包中没有可导入的项目")
                names = [str(item.get("name") or f"项目{index + 1}") for index, item in enumerate(candidates)]
                selected, accepted = QInputDialog.getItem(
                    self,
                    "导入旧项目包",
                    "选择其中一个项目：",
                    names,
                    0,
                    False,
                )
                if not accepted:
                    return
                payload = {"project": candidates[names.index(selected)]}
                item_type = "PROJECT"
            if item_type != "PROJECT":
                raise ValueError("请选择单项目文件")
            project, commands, options = self._parse_project_payload(payload)
            self._apply_single_project(project, commands, options, "本地导入项目")
        except Exception as exc:
            QMessageBox.critical(self, "导入项目", str(exc))

    def load_project_configs(self) -> list[ProjectConfig]:
        defaults = default_project_configs()
        if not self.projects_path.exists():
            try:
                self._write_project_file(defaults)
            except Exception as exc:
                QMessageBox.warning(
                    self,
                    "项目配置",
                    f"创建默认外部项目配置失败，将仅在本次运行中使用默认项目。\n文件: {self.projects_path}\n错误: {exc}",
                )
            return defaults

        try:
            raw_data = json.loads(self.projects_path.read_text(encoding="utf-8"))
            if isinstance(raw_data, dict):
                settings = raw_data.get("settings", {})
                if isinstance(settings, dict):
                    if STARTUP_ANIMATION_FAST_SETTING_KEY in settings:
                        self._startup_animation_fast = bool(
                            settings.get(STARTUP_ANIMATION_FAST_SETTING_KEY)
                        )
                    else:
                        # 兼容 V1.1：原 0.5 秒设置等价于 hajimi 快速模式。
                        legacy_duration = normalize_startup_animation_ms(
                            settings.get(STARTUP_ANIMATION_SETTING_KEY)
                        )
                        self._startup_animation_fast = (
                            legacy_duration == STARTUP_ANIMATION_SHORT_MS
                        )
                    self._always_on_top = bool(settings.get("always_on_top", False))
                    self._auto_scroll_logs = bool(
                        settings.get(AUTO_SCROLL_LOG_SETTING_KEY, True)
                    )
                    self._ui_text_scale = normalize_ui_scale(
                        settings.get(UI_TEXT_SCALE_SETTING_KEY, UI_SCALE_DEFAULT)
                    )
                    self._ui_button_scale = normalize_ui_scale(
                        settings.get(UI_BUTTON_SCALE_SETTING_KEY, UI_SCALE_DEFAULT)
                    )
                    self._ui_theme_mode = normalize_ui_theme_mode(
                        settings.get(UI_THEME_MODE_SETTING_KEY, UI_THEME_SYSTEM)
                    )
                    self._resolved_theme = resolve_ui_theme_mode(self._ui_theme_mode)
            raw_projects = raw_data.get("projects", raw_data) if isinstance(raw_data, dict) else raw_data
            if not isinstance(raw_projects, list):
                raise ValueError("项目配置文件格式应为列表或包含 projects 列表的对象。")

            projects: list[ProjectConfig] = []
            seen_names: set[str] = set()
            for item in raw_projects:
                project = ProjectConfig.from_dict(item)
                if project.name in seen_names:
                    continue
                projects.append(project)
                seen_names.add(project.name)
                if isinstance(item, dict):
                    raw_commands = item.get("commands", [])
                    commands = [
                        command
                        for index, value in enumerate(
                            raw_commands if isinstance(raw_commands, list) else []
                        )
                        if (command := self._command_from_json(value, index)) is not None
                    ]
                    options = self._options_from_json(item.get("display_options"))
                    self._project_commands[project.project_id] = (commands, options)

            if projects:
                return projects
            raise ValueError("项目配置文件中没有有效项目。")
        except Exception as exc:
            QMessageBox.warning(
                self,
                "项目配置",
                f"读取外部项目配置失败，将使用默认项目。\n文件: {self.projects_path}\n错误: {exc}",
            )
            return defaults

    def _write_project_file(self, projects: list[ProjectConfig]) -> None:
        self.projects_dir.mkdir(parents=True, exist_ok=True)
        self._snapshot_current_project()
        serialized_projects: list[dict[str, object]] = []
        for project in projects:
            commands, options = self._project_commands.get(
                project.project_id,
                ([], TxLogOptions()),
            )
            serialized_projects.append(
                {
                    **project.to_dict(),
                    "display_options": display_options_to_json(options),
                    "commands": [
                        self._command_to_json(command, index)
                        for index, command in enumerate(commands)
                    ],
                }
            )
        data = {
            "projects": serialized_projects,
            "settings": {
                STARTUP_ANIMATION_FAST_SETTING_KEY: self._startup_animation_fast,
                "always_on_top": self._always_on_top,
                AUTO_SCROLL_LOG_SETTING_KEY: self._auto_scroll_logs,
                UI_TEXT_SCALE_SETTING_KEY: self._ui_text_scale,
                UI_BUTTON_SCALE_SETTING_KEY: self._ui_button_scale,
                UI_THEME_MODE_SETTING_KEY: self._ui_theme_mode,
            },
        }
        self.projects_path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def save_project_configs(self, show_feedback: bool) -> bool:
        try:
            self._write_project_file(self._projects)
        except Exception as exc:
            QMessageBox.critical(self, "项目配置", f"保存项目配置失败: {exc}")
            return False

        if show_feedback:
            QMessageBox.information(self, "项目配置", f"项目配置已导出到:\n{self.projects_path}")
        return True

    def export_projects(self) -> None:
        self._snapshot_current_project()
        project = self._choose_local_project("本地导出项目")
        if project is None:
            return
        safe_name = re.sub(r'[<>:"/\\|?*]+', "_", project.name).strip(" .") or "project"
        default_path = self.app_dir / f"WZH_BLE_PROJECT_V2_{safe_name}.txt"
        path, _ = QFileDialog.getSaveFileName(
            self,
            "导出项目",
            str(default_path),
            "WZH BLE项目 (*.txt)",
        )
        if not path:
            return
        try:
            Path(path).write_text(
                encode_document("PROJECT", self._project_payload(project)),
                encoding="utf-8",
            )
        except Exception as exc:
            QMessageBox.critical(self, "导出项目", str(exc))
            return
        QMessageBox.information(self, "导出项目", f"项目已保存到：\n{path}")

    def cloud_import_projects(self) -> None:
        if not self._require_cloud_login():
            return
        try:
            selected = self._choose_cloud_item("PROJECT")
            if not selected:
                return
            detail = self.cloud.get_item(str(selected["id"]))
            cloud_project, commands, options = self._parse_project_payload(detail.get("payload"))
            self._apply_single_project(
                cloud_project,
                commands,
                options,
                "云端导入项目",
            )
        except CloudError as exc:
            self._update_cloud_status()
            QMessageBox.critical(self, "云端导入", str(exc))

    def cloud_upload_projects(self) -> None:
        if not self._require_cloud_login():
            return
        try:
            project = self._choose_local_project("上传云端项目")
            if project is None:
                return
            self._upload_project_payload(self._project_payload(project))
        except CloudError as exc:
            self._update_cloud_status()
            QMessageBox.critical(self, "上传云端", str(exc))

    def toggle_always_on_top(self, enabled: bool) -> None:
        self._always_on_top = enabled
        was_maximized = self.isMaximized()
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, enabled)
        self.title_bar.set_topmost(enabled)
        self.save_project_configs(show_feedback=False)
        if was_maximized:
            self.showMaximized()
        else:
            self.show()
        QTimer.singleShot(0, self._apply_windows_resizable_frame)

    def on_auto_scroll_logs_changed(self, enabled: bool) -> None:
        self._auto_scroll_logs = enabled
        self.save_project_configs(show_feedback=False)

    def configure_startup_animation(self) -> None:
        code, accepted = QInputDialog.getText(
            self,
            "哈气",
            "请输入口令：",
            QLineEdit.EchoMode.Normal,
        )
        if not accepted:
            return

        normalized_code = code.strip().casefold()
        if normalized_code == "hajimi":
            fast_mode = True
        elif normalized_code == "haqi":
            fast_mode = False
        else:
            QMessageBox.warning(self, "哈气", "哈气失败")
            return

        previous_fast_mode = self._startup_animation_fast
        previous_duration_ms = self._startup_animation_ms
        self._startup_animation_fast = fast_mode
        self._startup_animation_ms = random_startup_animation_ms(fast_mode)
        if not self.save_project_configs(show_feedback=False):
            self._startup_animation_fast = previous_fast_mode
            self._startup_animation_ms = previous_duration_ms
            return
        QMessageBox.information(self, "哈气", "哈气成功")

    def _find_project(self, name: str) -> ProjectConfig | None:
        for project in self._projects:
            if project.name == name:
                return project
        return None

    def _refresh_projects_home(self) -> None:
        self.home_page.set_projects(self._projects)

    def add_project(self) -> None:
        dialog = ProjectDialog(self, existing_names={project.name for project in self._projects})
        if dialog.exec() != QDialog.Accepted:
            return
        project = dialog.project_config()
        self._projects.append(project)
        self._project_commands[project.project_id] = ([], TxLogOptions())
        self.save_project_configs(show_feedback=False)
        self._refresh_projects_home()

    def edit_project(self, name: str) -> None:
        project = self._find_project(name)
        if project is None:
            QMessageBox.warning(self, "项目配置", f"未找到项目: {name}")
            return

        existing_names = {item.name for item in self._projects if item.name != name}
        dialog = ProjectDialog(self, project=project, existing_names=existing_names)
        if dialog.exec() != QDialog.Accepted:
            return

        updated = dialog.project_config()
        previous_state = self._project_commands.get(
            project.project_id,
            ([], TxLogOptions()),
        )
        for index, item in enumerate(self._projects):
            if item.name == name:
                self._projects[index] = updated
                break
        self._project_commands[updated.project_id] = previous_state
        if self._current_project is not None and self._current_project.name == name:
            self._current_project = updated
        self.save_project_configs(show_feedback=False)
        self._refresh_projects_home()

    def delete_project(self, name: str) -> None:
        if name in {"DE26", "TEST"}:
            QMessageBox.information(self, "项目配置", "默认项目不能删除，可点击编辑修改匹配规则。")
            return
        project = self._find_project(name)
        if project is None:
            return
        if (
            QMessageBox.question(self, "删除项目", f"确定删除项目“{name}”？")
            != QMessageBox.Yes
        ):
            return

        self._projects = [item for item in self._projects if item.name != name]
        self._project_commands.pop(project.project_id, None)
        if self._current_project is not None and self._current_project.name == name:
            self._current_project = self._projects[0] if self._projects else None
        self.save_project_configs(show_feedback=False)
        self._refresh_projects_home()

    def active_theme(self) -> ThemeTokens:
        self._resolved_theme = resolve_ui_theme_mode(self._ui_theme_mode)
        return DESKTOP_THEMES.get(self._resolved_theme, LIGHT_THEME)

    def apply_styles(self) -> None:
        theme = self.active_theme()
        sans_family = '"Segoe UI Variable Text", "Segoe UI", "Microsoft YaHei UI"'
        mono_family = '"Cascadia Mono", Consolas, "Microsoft YaHei UI"'
        base_style = (
            """
            QWidget {
                background: transparent;
                color: {theme.text};
                font-family: {sans_family};
                font-size: 14px;
                selection-background-color: {theme.selection_bg};
                selection-color: {theme.selection_text};
            }
            QMainWindow,
            QStackedWidget,
            QWidget#windowRoot,
            QWidget#pageRoot,
            QDialog,
            QMessageBox,
            QInputDialog {
                background: {theme.canvas};
            }
            QWidget#startupVideoPage,
            QVideoWidget#startupVideo {
                background: #000000;
            }
            QLabel,
            QCheckBox {
                background: transparent;
            }
            QFrame#card {
                background: {theme.surface_1};
                border: 1px solid {theme.border};
                border-radius: 9px;
            }
            QFrame#rowCard {
                background: {theme.surface_1};
                border: none;
                border-bottom: 1px solid {theme.border};
                border-radius: 0px;
            }
            QFrame#rowCard:hover {
                background: {theme.surface_1};
            }
            QFrame#commandRow {
                background: {theme.surface_1};
                border: 1px solid {theme.border};
                border-radius: 8px;
            }
            QFrame#commandRow:hover {
                background: {theme.surface_1};
                border-color: {theme.border_strong};
            }
            QLabel#titleLabel {
                color: {theme.text};
                font-size: 20px;
                font-weight: 400;
                letter-spacing: 0px;
            }
            QLabel#sectionLabel {
                color: {theme.text};
                font-size: 18px;
                font-weight: 600;
            }
            QLabel#warningLabel {
                color: {theme.text};
                background: {theme.surface_1};
                border-left: 3px solid {theme.warning};
                padding: 8px;
            }
            QLabel#subTitleLabel {
                color: {theme.text_muted};
                font-size: 13px;
            }
            QLabel#hintLabel {
                color: {theme.text_subtle};
                font-size: 12px;
            }
            QLabel#deviceNameLabel {
                color: {theme.text};
                font-size: 15px;
                font-weight: 600;
            }
            QLabel#rowHintLabel {
                color: {theme.text_muted};
                font-size: 12px;
            }
            QLabel#fieldLabel {
                color: {theme.text};
                font-size: 14px;
                font-weight: 600;
            }
            QPushButton {
                min-height: 16px;
                background: {theme.canvas};
                color: {theme.primary};
                border: 1px solid {theme.primary};
                border-radius: 6px;
                padding: 7px 12px;
                font-size: 13px;
                font-weight: 400;
            }
            QPushButton:hover {
                background: {theme.surface_hover};
                border-color: {theme.primary_hover};
                color: {theme.primary_hover};
            }
            QPushButton:pressed {
                background: {theme.primary_pressed};
                border-color: {theme.primary_pressed};
                color: {theme.selection_text};
            }
            QPushButton:focus {
                border: 2px solid {theme.primary};
                padding: 6px 11px;
            }
            QPushButton[clickFlash="true"] {
                background: {theme.primary_pressed};
                border-color: {theme.primary_pressed};
                color: {theme.selection_text};
            }
            QPushButton[compact="true"] {
                min-height: 18px;
                border-radius: 5px;
                padding: 2px 9px;
                font-size: 12px;
                font-weight: 400;
            }
            QPushButton[compact="true"]:focus {
                padding: 1px 8px;
            }
            QPushButton:default {
                background: {theme.primary};
                color: {theme.selection_text};
                border-color: {theme.primary};
            }
            QPushButton#accentButton {
                background: {theme.primary};
                color: {theme.selection_text};
                border-color: {theme.primary};
            }
            QPushButton#accentButton:hover {
                background: {theme.primary_hover};
                color: {theme.selection_text};
                border-color: {theme.primary_hover};
            }
            QPushButton#accentButton:pressed {
                background: {theme.primary_pressed};
                color: {theme.selection_text};
                border-color: {theme.primary_pressed};
            }
            QPushButton#accentButton:focus {
                border: 2px solid {theme.primary_hover};
                color: {theme.selection_text};
                padding: 6px 11px;
            }
            QPushButton#accentButton[clickFlash="true"] {
                background: {theme.primary_pressed};
                color: {theme.selection_text};
                border-color: {theme.primary_pressed};
            }
            QPushButton#secondaryButton {
                background: {theme.secondary};
                color: {theme.text};
                border-color: {theme.border};
            }
            QPushButton#secondaryButton:hover {
                background: {theme.secondary_hover};
                border-color: {theme.border_strong};
            }
            QPushButton#secondaryButton:pressed {
                background: {theme.secondary_pressed};
                border-color: {theme.border_strong};
            }
            QPushButton#secondaryButton:focus {
                border: 2px solid {theme.primary};
                padding: 6px 11px;
            }
            QPushButton#secondaryButton[clickFlash="true"] {
                background: {theme.secondary_pressed};
                border-color: {theme.primary};
                color: {theme.text};
            }
            QPushButton#secondaryButton[timerActive="true"] {
                background: {theme.log_tx};
                color: #FFFFFF;
                border-color: {theme.log_tx};
            }
            QPushButton#secondaryButton[timerActive="true"]:hover {
                background: {theme.log_tx_utf8};
                border-color: {theme.log_tx_utf8};
            }
            QPushButton#secondaryButton[timerActive="true"]:pressed {
                background: {theme.log_tx};
                color: #FFFFFF;
                border-color: {theme.log_tx};
            }
            QPushButton#secondaryButton[timerActive="true"][clickFlash="true"] {
                background: {theme.warning};
                color: #161616;
                border-color: {theme.warning};
            }
            QPushButton#dangerButton {
                background: {theme.danger};
                color: #FFFFFF;
                border-color: {theme.danger};
            }
            QPushButton#dangerButton:hover {
                background: {theme.danger_hover};
                color: #FFFFFF;
                border-color: {theme.danger_hover};
            }
            QPushButton#dangerButton:pressed {
                background: {theme.danger_pressed};
                color: #FFFFFF;
                border-color: {theme.danger_pressed};
            }
            QPushButton#dangerButton:focus {
                border: 2px solid {theme.primary};
                padding: 6px 11px;
            }
            QPushButton#accentButton[compact="true"]:focus,
            QPushButton#secondaryButton[compact="true"]:focus,
            QPushButton#dangerButton[compact="true"]:focus {
                padding: 1px 8px;
            }
            QPushButton#dangerButton[clickFlash="true"] {
                background: {theme.danger_pressed};
                color: #FFFFFF;
                border-color: {theme.danger_pressed};
            }
            QPushButton:disabled,
            QPushButton#accentButton:disabled,
            QPushButton#secondaryButton:disabled,
            QPushButton#dangerButton:disabled {
                background: {theme.disabled_bg};
                color: {theme.disabled_text};
                border-color: {theme.disabled_bg};
            }
            QPushButton#busyButton,
            QPushButton#busyButton:disabled {
                background: {theme.warning};
                color: #161616;
                border-color: {theme.warning};
            }
            QScrollArea#deviceScroll {
                background: {theme.surface_1};
                border: 1px solid {theme.border};
                border-radius: 9px;
            }
            QPlainTextEdit#logOutput {
                background: {theme.log_bg};
                color: {theme.log_text};
                border: 1px solid {theme.border};
                border-radius: 9px;
                padding: 8px;
                selection-background-color: {theme.selection_bg};
                font-family: {mono_family};
                font-size: 12px;
            }
            QPlainTextEdit#logOutput:focus {
                border-color: {theme.primary};
            }
            QLineEdit,
            QTextEdit#inputBox {
                font-family: {mono_family};
            }
            QTextEdit#inputBox,
            QComboBox,
            QLineEdit,
            QSpinBox {
                background: {theme.surface_1};
                color: {theme.text};
                border: 1px solid {theme.border};
                border-radius: 6px;
                padding: 7px 10px;
                min-height: 20px;
                selection-background-color: {theme.selection_bg};
            }
            QTextEdit#inputBox {
                padding: 10px;
            }
            QTextEdit#inputBox:hover,
            QComboBox:hover,
            QLineEdit:hover,
            QSpinBox:hover {
                border-color: {theme.border_strong};
                background: {theme.surface_1};
            }
            QTextEdit#inputBox:focus,
            QComboBox:focus,
            QLineEdit:focus,
            QSpinBox:focus {
                border: 2px solid {theme.primary};
                background: {theme.surface_1};
            }
            QComboBox[compact="true"],
            QLineEdit[compact="true"],
            QSpinBox[compact="true"] {
                border-radius: 5px;
                padding: 3px 7px;
                min-height: 18px;
                font-size: 12px;
            }
            QComboBox::drop-down {
                width: 24px;
                border: none;
                background: {theme.surface_2};
                border-top-right-radius: 6px;
                border-bottom-right-radius: 6px;
            }
            QComboBox[modeSelector="true"] {
                padding-left: 6px;
                padding-right: 6px;
            }
            QComboBox[modeSelector="true"]::drop-down {
                width: 0px;
                background: transparent;
            }
            QComboBox QAbstractItemView {
                background: {theme.canvas};
                color: {theme.text};
                border: 1px solid {theme.border_strong};
                border-radius: 8px;
                padding: 5px;
                selection-background-color: {theme.selection_bg};
                outline: none;
            }
            QSpinBox::up-button,
            QSpinBox::down-button {
                width: 18px;
                background: {theme.surface_2};
                border: none;
            }
            QCheckBox#saveCheckBox {
                color: {theme.text_muted};
                spacing: 8px;
            }
            QCheckBox#saveCheckBox:hover {
                color: {theme.text};
            }
            QCheckBox#saveCheckBox:focus {
                color: {theme.primary};
            }
            QCheckBox#globalLogOptionCheckBox {
                color: {theme.text_muted};
                spacing: 5px;
                font-size: 12px;
            }
            QCheckBox#globalLogOptionCheckBox:hover {
                color: {theme.text};
            }
            QCheckBox#globalLogOptionCheckBox:focus {
                color: {theme.primary};
            }
            QCheckBox#globalLogOptionCheckBox::indicator {
                width: 15px;
                height: 15px;
            }
            QSplitter::handle {
                background: {theme.surface_2};
                width: 6px;
                margin: 4px 1px;
                border-radius: 3px;
            }
            QSplitter::handle:hover {
                background: {theme.primary};
            }
            QSplitter::handle:focus {
                background: {theme.primary_hover};
            }
            QScrollBar:vertical {
                background: {theme.surface_1};
                width: 11px;
                margin: 2px;
                border-radius: 5px;
            }
            QScrollBar::handle:vertical {
                background: {theme.border_strong};
                min-height: 32px;
                border-radius: 5px;
            }
            QScrollBar::handle:vertical:hover {
                background: {theme.text_muted};
            }
            QScrollBar:horizontal {
                background: {theme.surface_1};
                height: 11px;
                margin: 2px;
                border-radius: 5px;
            }
            QScrollBar::handle:horizontal {
                background: {theme.border_strong};
                min-width: 32px;
                border-radius: 5px;
            }
            QScrollBar::handle:horizontal:hover {
                background: {theme.text_muted};
            }
            QScrollBar::add-line,
            QScrollBar::sub-line {
                width: 0px;
                height: 0px;
                background: transparent;
            }
            QScrollBar::add-page,
            QScrollBar::sub-page {
                background: transparent;
            }
            QDialogButtonBox QPushButton {
                min-width: 86px;
            }
            QToolTip {
                background: {theme.tooltip_bg};
                color: {theme.tooltip_text};
                border: 1px solid {theme.border_strong};
                border-radius: 8px;
                padding: 6px 8px;
            }
            QScrollArea#pageScroll {
                background: {theme.canvas};
                border: none;
            }
            QScrollArea#pageScroll > QWidget > QWidget {
                background: {theme.canvas};
            }
            QScrollArea#commandHeaderScroll,
            QScrollArea#commandHeaderScroll > QWidget > QWidget {
                background: transparent;
                border: none;
            }
            """
        )
        for name in ThemeTokens.__dataclass_fields__:
            base_style = base_style.replace(
                "{theme." + name + "}",
                str(getattr(theme, name)),
            )
        base_style = base_style.replace("{sans_family}", sans_family)
        base_style = base_style.replace("{mono_family}", mono_family)

        text_scale = self._ui_text_scale / 100
        button_scale = self._ui_button_scale / 100
        scaled_text = lambda value: max(8, round(value * text_scale))
        scaled_button = lambda value: max(1, round(value * button_scale))
        dynamic_style = f"""
            QWidget {{
                font-size: {scaled_text(14)}px;
            }}
            QWidget#appTitleBar {{
                background: {theme.canvas};
                border-bottom: 1px solid {theme.border};
                min-height: {scaled_button(32)}px;
            }}
            QLabel#titleBarTitle {{
                color: {theme.text};
                font-size: {scaled_text(12)}px;
                font-weight: 500;
            }}
            QLabel#titleLabel {{ font-size: {scaled_text(20)}px; }}
            QLabel#sectionLabel {{ font-size: {scaled_text(18)}px; }}
            QLabel#subTitleLabel {{ font-size: {scaled_text(13)}px; }}
            QLabel#hintLabel {{ font-size: {scaled_text(12)}px; }}
            QLabel#deviceNameLabel {{ font-size: {scaled_text(15)}px; }}
            QLabel#rowHintLabel {{ font-size: {scaled_text(12)}px; }}
            QLabel#fieldLabel {{ font-size: {scaled_text(14)}px; }}
            QPushButton {{
                min-height: {scaled_button(16)}px;
                padding: {scaled_button(7)}px {scaled_button(12)}px;
                font-size: {scaled_text(13)}px;
            }}
            QPushButton:focus,
            QPushButton#accentButton:focus,
            QPushButton#secondaryButton:focus,
            QPushButton#dangerButton:focus {{
                padding: {scaled_button(6)}px {scaled_button(11)}px;
            }}
            QPushButton[compact="true"] {{
                min-height: {scaled_button(18)}px;
                padding: {scaled_button(2)}px {scaled_button(9)}px;
                font-size: {scaled_text(12)}px;
            }}
            QPushButton[compact="true"]:focus,
            QPushButton#accentButton[compact="true"]:focus,
            QPushButton#secondaryButton[compact="true"]:focus,
            QPushButton#dangerButton[compact="true"]:focus {{
                padding: {scaled_button(1)}px {scaled_button(8)}px;
            }}
            QPushButton#titleBarAction {{
                background: {theme.canvas};
                color: {theme.primary};
                border: 1px solid {theme.primary};
                border-radius: 5px;
                min-height: {scaled_button(20)}px;
                padding: {scaled_button(2)}px {scaled_button(9)}px;
                font-size: {scaled_text(12)}px;
            }}
            QPushButton#titleBarAction:hover,
            QPushButton#titleBarAction:checked {{
                background: {theme.primary};
                border-color: {theme.primary};
                color: {theme.selection_text};
            }}
            QPushButton#windowControlButton,
            QPushButton#closeWindowButton {{
                background: transparent;
                color: {theme.text};
                border: none;
                border-radius: 0;
                min-width: {scaled_button(32)}px;
                min-height: {scaled_button(22)}px;
                padding: {scaled_button(2)}px {scaled_button(8)}px;
                font-size: {scaled_text(14)}px;
            }}
            QPushButton#windowControlButton:hover {{ background: {theme.surface_2}; }}
            QPushButton#closeWindowButton:hover {{
                background: #C42B1C;
                color: {theme.selection_text};
            }}
            QPlainTextEdit#logOutput {{ font-size: {scaled_text(12)}px; }}
            QComboBox[compact="true"],
            QLineEdit[compact="true"],
            QSpinBox[compact="true"],
            QCheckBox#globalLogOptionCheckBox {{
                font-size: {scaled_text(12)}px;
            }}
        """
        self.setProperty("themeMode", self._resolved_theme)
        self.setStyleSheet(base_style + dynamic_style)
        if hasattr(self, "terminal_page"):
            self.terminal_page.set_ui_scale(
                self._ui_text_scale,
                self._ui_button_scale,
            )
            self.terminal_page._render_log_entries()

    def show_home(self) -> None:
        self._snapshot_current_project(persist=True)
        self.stop_scan_updates(clear_devices=False)
        self._refresh_projects_home()
        self.stack.setCurrentWidget(self.home_page)

    def open_project(self, name: str) -> None:
        project = self._find_project(name)
        if project is None:
            QMessageBox.warning(self, "项目配置", f"未找到项目: {name}")
            return
        if self._current_project is not None and self._current_project.name != name:
            self._snapshot_current_project()
        self._current_project = project
        self._load_project_state(project.name)
        self.stop_scan_updates(clear_devices=True)
        match_summary = project.match_summary()
        self.scan_page.set_project_info(
            title=f"项目 {project.name}",
            status_text=f"点击“扫描设备”开始查找 {match_summary} 的设备。",
            empty_text=f"没有扫描到 {match_summary} 的设备。",
        )
        self.stack.setCurrentWidget(self.scan_page)

    def scan_devices(self) -> None:
        if self._scan_running:
            self.stop_scan_updates(clear_devices=False)
            self.scan_page.set_status("已停止扫描，当前列表保留最后一次 RSSI。")
            return

        self._scan_running = True
        self.controller.reset_scan_results()
        self.scan_page.set_scanning(True)
        match_summary = self._current_project.match_summary() if self._current_project else "所有 BLE 设备"
        self.scan_page.set_status(f"正在扫描 {match_summary}，结果每3秒按信号强度更新...")
        self._scan_tick()
        self.scan_timer.start()

    def _scan_tick(self) -> None:
        self.controller.scan(project=self._current_project)

    def stop_scan_updates(self, clear_devices: bool) -> None:
        self.scan_timer.stop()
        self.controller.stop_scan()
        self._scan_running = False
        self.scan_page.set_scanning(False)
        if clear_devices:
            self.controller.reset_scan_results()

    def connect_device(self, address: str, stay_on_scan: bool = False) -> None:
        if not self.scan_page.begin_device_operation("connect", address):
            return
        self._stay_on_scan_after_connect_address = address if stay_on_scan else None
        self._clear_logs_on_next_connect = True
        self.stop_scan_updates(clear_devices=False)
        self.scan_page.set_status(f"正在连接 {address} ...")
        self.controller.connect_to(address)

    def reconnect_device(self) -> None:
        self._clear_logs_on_next_connect = False
        self.stop_scan_updates(clear_devices=False)
        self.terminal_page.set_connection_state(False, can_reconnect=False)
        self.terminal_page.set_status(self._with_time("正在重连蓝牙设备..."))
        self.terminal_page.add_log(self._with_time("正在重连蓝牙设备..."), "sys")
        self.controller.reconnect_last()

    def pair_device(self, address: str) -> None:
        if not self.scan_page.begin_device_operation("pair", address):
            return
        self.stop_scan_updates(clear_devices=False)
        self.scan_page.set_status(f"正在配对 {address} ...")
        self.controller.pair_device(address)

    def unpair_device(self, address: str) -> None:
        self.stop_scan_updates(clear_devices=False)
        self.scan_page.set_status(f"正在删除 {address} 的配对 ...")
        self.controller.unpair_device(address)

    def pair_active_device(self) -> None:
        address = self.terminal_page.current_address
        if address:
            self.terminal_page.set_status(self._with_time("正在配对蓝牙设备..."))
            self.controller.pair_device(address)

    def unpair_active_device(self) -> None:
        address = self.terminal_page.current_address
        if address:
            self.terminal_page.set_status(self._with_time("正在删除蓝牙设备配对..."))
            self.controller.unpair_device(address)

    def clear_log_cache(self) -> None:
        self.terminal_page.clear_logs()
        self._rx_history.clear()
        self.terminal_page.set_status("已清空当前日志缓存。")

    def _create_shared_log_file(self) -> Path | None:
        log_text = self.terminal_page.current_log_text()
        if not log_text:
            QMessageBox.information(self, "分享日志", "当前没有可分享的日志。")
            return None
        try:
            share_dir = self.logs_dir / SHARE_LOG_DIR_NAME
            share_dir.mkdir(parents=True, exist_ok=True)
            cutoff = time.time() - SHARE_LOG_MAX_AGE_SECONDS
            for cached_file in share_dir.glob("*.txt"):
                try:
                    if cached_file.stat().st_mtime < cutoff:
                        cached_file.unlink()
                except OSError:
                    continue
            device_name = sanitize_filename(
                self.terminal_page.current_device_name
            )[:48]
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
            path = share_dir / f"{device_name}_{timestamp}.txt"
            path.write_text(log_text, encoding="utf-8")
            return path
        except OSError as exc:
            QMessageBox.critical(self, "分享日志", f"创建分享文件失败：{exc}")
            return None

    @staticmethod
    def _copy_shared_file_to_clipboard(path: Path) -> None:
        mime_data = QMimeData()
        mime_data.setUrls([QUrl.fromLocalFile(str(path.resolve()))])
        QApplication.clipboard().setMimeData(mime_data)

    def _copy_and_reveal_shared_file(self, path: Path) -> bool:
        try:
            self._copy_shared_file_to_clipboard(path)
        except RuntimeError as exc:
            QMessageBox.critical(self, "分享日志", f"复制日志文件失败：{exc}")
            return False
        if not reveal_file_in_explorer(path):
            QMessageBox.warning(
                self,
                "分享日志",
                "日志 TXT 已复制为文件，但无法打开资源管理器。\n"
                f"文件位置：{path}",
            )
            return False
        return True

    def copy_and_reveal_logs(self) -> None:
        path = self._create_shared_log_file()
        if path is None or not self._copy_and_reveal_shared_file(path):
            return
        QMessageBox.information(
            self,
            "分享日志",
            "日志 TXT 已复制为文件并在资源管理器中定位。\n"
            "可直接粘贴或拖入微信、企业微信或 QQ。",
        )

    def disconnect_and_back(self) -> None:
        self.terminal_page.stop_all_timers()
        self._close_rx_log_capture()
        if self._active_device is not None:
            self.scan_page.set_pairing_state(
                self._active_device.address,
                self._active_device.paired,
            )
        self.controller.disconnect_from_device()
        self.stack.setCurrentWidget(self.scan_page)

    def enter_connected_device(self, address: str) -> None:
        if (
            self._active_device is None
            or self._active_device.address != address
            or self.terminal_page.current_address != address
        ):
            self.scan_page.set_terminal_address(None)
            self.scan_page.set_status("该设备还没有可进入的终端会话，请先连接。")
            return
        self.terminal_page.set_connection_state(
            self.controller.is_connected,
            can_reconnect=(
                not self.controller.is_connected
                and self.controller.last_device is not None
            ),
        )
        self.stack.setCurrentWidget(self.terminal_page)

    def disconnect_only(self) -> None:
        if not self.controller.is_connected:
            return
        self.terminal_page.stop_all_timers()
        self._close_rx_log_capture()
        self.terminal_page.set_connection_state(False, can_reconnect=False)
        self.terminal_page.set_status(self._with_time("正在断开蓝牙设备..."))
        self.controller.disconnect_from_device()

    def send_data(self) -> None:
        raw_text = self.terminal_page.get_input()
        if not raw_text.strip():
            QMessageBox.warning(self, "发送数据", "请输入要发送的数据。")
            return

        try:
            payload = parse_payload(self.terminal_page.mode_box.currentText(), raw_text)
        except ValueError as exc:
            QMessageBox.critical(self, "发送数据", str(exc))
            return

        self.dispatch_payload(payload, False)

    def on_log_options_changed(self, _checked: bool = False) -> None:
        self.controller.set_log_options(self.terminal_page.get_tx_log_options())

    def dispatch_payload(
        self,
        payload: bytes,
        silent: bool,
        log_options: TxLogOptions | None = None,
    ) -> bool:
        if not self.controller.is_connected:
            if not silent and not self._closing:
                QMessageBox.warning(self, "发送数据", "当前设备未连接。")
            return False
        options = log_options or self.terminal_page.get_tx_log_options()
        self.controller.send_payload(payload, options)
        return True

    def on_scan_results(self, devices: list[DeviceRecord]) -> None:
        if self._active_device is not None:
            for device in devices:
                if device.address == self._active_device.address:
                    device.paired = self._active_device.paired
                    self._active_device.rssi = device.rssi
                    self.terminal_page.update_connected_rssi(device.rssi)
                    break
        self.scan_page.show_devices(devices)

    def on_device_connected(self, record: DeviceRecord, write_uuid: str, notify_uuid: str) -> None:
        stay_on_scan = self._stay_on_scan_after_connect_address == record.address
        self._stay_on_scan_after_connect_address = None
        self.stop_scan_updates(clear_devices=False)
        self.scan_page.finish_device_operation("connect", record.address)
        reconnecting = not self._clear_logs_on_next_connect
        if self._clear_logs_on_next_connect:
            self.terminal_page.clear_logs()
            self.terminal_page.clear_input()
            self.terminal_page.stop_all_timers()
        self._rx_history.clear()
        self._close_rx_log_capture()

        self._active_device = record
        self.scan_page.set_connected_address(record.address)
        self.scan_page.set_terminal_address(record.address)
        self.terminal_page.set_connection_info(record, write_uuid, notify_uuid)
        if reconnecting:
            self.terminal_page.set_status(self._with_time("蓝牙重连成功，可继续发送和接收数据。"))
            self.terminal_page.add_log(
                self._with_time(f"蓝牙重连成功: {record.name} ({record.address})"),
                "sys",
            )
        else:
            self.terminal_page.set_status(self._with_time("已连接，可发送和接收数据。"))
        self.terminal_page.set_connection_state(True, can_reconnect=False)
        if stay_on_scan:
            self.scan_page.set_status(
                f"已配对并连接 {record.name}，点击“进入”打开连接页面。"
            )
        else:
            self.stack.setCurrentWidget(self.terminal_page)

        if self.terminal_page.save_rx_checkbox.isChecked() and (
            self._clear_logs_on_next_connect or self._rx_log_handle is None
        ):
            self._start_rx_log_capture()

    def on_device_disconnected(self, user_requested: bool) -> None:
        self._stay_on_scan_after_connect_address = None
        self.terminal_page.stop_all_timers()
        self.scan_page.finish_device_operation()
        self.scan_page.set_connected_address(None)
        self.terminal_page.set_connection_state(False, can_reconnect=self.controller.last_device is not None)
        if user_requested:
            self.terminal_page.set_status(self._with_time("蓝牙断开。"))
            self.terminal_page.add_log(self._with_time("蓝牙断开。"), "sys")
            self._close_rx_log_capture()
        else:
            self.terminal_page.set_status(self._with_time("蓝牙断开，可点击重连。"))
            self.terminal_page.add_log(self._with_time("蓝牙断开，可点击重连。"), "err")
            self.stack.setCurrentWidget(self.terminal_page)

    def on_pairing_changed(self, address: str, paired: bool, message: str) -> None:
        paired_from_scan = (
            paired
            and self.stack.currentWidget() is self.scan_page
            and self.scan_page.busy_operation == ("pair", address)
        )
        self.scan_page.finish_device_operation("pair", address)
        self.scan_page.set_pairing_state(address, paired)
        if not paired and self.terminal_page.current_address == address:
            self.scan_page.set_terminal_address(None)
        if self._active_device is not None and self._active_device.address == address:
            self._active_device.paired = paired
        if self.terminal_page.current_address == address:
            self.terminal_page.set_pairing_state(paired, has_device=True)
            self.terminal_page.set_status(message)
        if paired_from_scan:
            self.connect_device(address, stay_on_scan=True)

    def on_pairing_prompt(self, prompt: PairingPrompt) -> None:
        if self._closing:
            if prompt.response is not None and not prompt.response.done():
                prompt.response.set_result(None)
            return

        if prompt.kind == "display_pin":
            QMessageBox.information(
                self,
                "蓝牙 Passkey",
                f"请在设备“{prompt.device_name}”上输入以下 Passkey：\n\n{prompt.pin}",
            )
            return

        if prompt.kind == "provide_pin":
            pin, accepted = QInputDialog.getText(
                self,
                "输入蓝牙 Passkey",
                f"请输入设备“{prompt.device_name}”显示的 Passkey 或 PIN：",
                QLineEdit.Normal,
            )
            response = pin if accepted and pin.strip() else None
        elif prompt.kind == "confirm_pin_match":
            response = (
                QMessageBox.question(
                    self,
                    "确认蓝牙 Passkey",
                    f"设备“{prompt.device_name}”显示的数字是否为：\n\n{prompt.pin}",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No,
                )
                == QMessageBox.Yes
            )
        else:
            response = None

        if prompt.response is not None and not prompt.response.done():
            prompt.response.set_result(response)

    def on_ble_log(self, message: str, tag: str) -> None:
        self.terminal_page.add_log(message, tag)

    def on_ble_raw_log(self, timestamp: str, payload: object, tag: str) -> None:
        if tag != "rx" or not isinstance(payload, bytes):
            return
        message = format_lossless_rx_log(payload, timestamp)
        self._rx_history.append(message)
        if self.terminal_page.save_rx_checkbox.isChecked():
            if self._rx_log_handle is None:
                self._start_rx_log_capture()
            self._append_rx_log_line(message)

    def on_ble_error(self, message: str) -> None:
        self._stay_on_scan_after_connect_address = None
        self.scan_page.finish_device_operation()
        if message.startswith("扫描失败:"):
            self.stop_scan_updates(clear_devices=False)
        self.scan_page.set_scanning(False)
        self.scan_page.set_status(message)
        self.terminal_page.set_status(message)
        self.terminal_page.add_log(message, "err")
        if not self.controller.is_connected:
            self.terminal_page.set_connection_state(
                False,
                can_reconnect=self.controller.last_device is not None,
            )
        if not self._closing:
            QMessageBox.critical(self, APP_DISPLAY_NAME, message)

    def on_ble_status(self, message: str) -> None:
        self.scan_page.set_status(message)
        self.terminal_page.set_status(message)

    def on_save_rx_logs_toggled(self, checked: bool) -> None:
        if checked:
            self._start_rx_log_capture()
            if self._rx_log_path is not None and not self._closing:
                QMessageBox.information(self, "保存日志", f"收到日志将保存到:\n{self._rx_log_path}")
        else:
            self._close_rx_log_capture()

    def load_commands(
        self,
        show_feedback: bool,
        show_missing: bool,
        startup: bool = False,
    ) -> None:
        if not self.commands_path.exists():
            if show_missing:
                QMessageBox.warning(self, "导入命令", f"未找到命令文件:\n{self.commands_path}")
            return

        configs: list[CommandConfig] = []
        invalid_lines: list[int] = []
        imported_log_options = TxLogOptions()
        has_imported_log_options = False

        try:
            raw_text = self.commands_path.read_text(encoding="utf-8")
            if raw_text.lstrip("\ufeff \t\r\n").startswith(
                (COMMAND_LIST_MAGIC, COMMAND_LIST_MAGIC_V1)
            ):
                item_type, payload = decode_document(raw_text, "COMMAND_LIST")
                if item_type != "COMMAND_LIST":
                    raise ValueError("命令文件类型错误")
                raw_commands = payload.get("commands", [])
                configs = [
                    command
                    for command_index, value in enumerate(raw_commands)
                    if (
                        command := self._command_from_json(
                            value,
                            command_index,
                        )
                    )
                    is not None
                ]
                self.terminal_page.set_tx_log_options(
                    self._options_from_json(payload.get("displayOptions"))
                )
                self.terminal_page.load_command_configs(configs)
                if show_feedback:
                    QMessageBox.information(
                        self,
                        "导入命令",
                        f"已加载 {len(configs)} 条命令。",
                    )
                return
            lines = raw_text.splitlines()
        except Exception as exc:
            QMessageBox.critical(self, "导入命令", f"读取命令文件失败: {exc}")
            return

        for index, line in enumerate(lines, start=1):
            if not line.strip():
                continue
            parts = line.split("\t", 5)
            if len(parts) == 4 and parts[0] == COMMAND_LOG_OPTIONS_HEADER:
                flag_values = parts[1:]
                if any(value not in {"0", "1"} for value in flag_values):
                    invalid_lines.append(index)
                    continue
                imported_log_options = TxLogOptions(
                    show_timestamp=flag_values[0] == "1",
                    show_hex=flag_values[1] == "1",
                    show_utf8=flag_values[2] == "1",
                )
                has_imported_log_options = True
                continue

            if len(parts) == 6:
                (
                    mode,
                    interval_text,
                    timestamp_text,
                    hex_text,
                    utf8_text,
                    content,
                ) = parts
                flag_values = (timestamp_text, hex_text, utf8_text)
                if any(value not in {"0", "1"} for value in flag_values):
                    invalid_lines.append(index)
                    continue
                if not has_imported_log_options:
                    imported_log_options = TxLogOptions(
                        show_timestamp=timestamp_text == "1",
                        show_hex=hex_text == "1",
                        show_utf8=utf8_text == "1",
                    )
                    has_imported_log_options = True
            else:
                command_parts = line.split("\t", 2)
                if len(command_parts) != 3:
                    invalid_lines.append(index)
                    continue
                mode, interval_text, content = command_parts

            if mode not in SEND_MODES:
                invalid_lines.append(index)
                continue
            try:
                interval_ms = int(interval_text)
            except ValueError:
                invalid_lines.append(index)
                continue
            if interval_ms < 0:
                invalid_lines.append(index)
                continue
            if 0 < interval_ms < 10:
                interval_ms = 10
            configs.append(
                CommandConfig(
                    mode=mode,
                    interval_ms=interval_ms,
                    content=content,
                )
            )

        self.terminal_page.set_tx_log_options(imported_log_options)
        self.terminal_page.load_command_configs(configs)

        if invalid_lines:
            preview = ", ".join(str(line_no) for line_no in invalid_lines[:10])
            suffix = " ..." if len(invalid_lines) > 10 else ""
            text = f"以下行格式无效，已跳过: {preview}{suffix}"
            if startup:
                QTimer.singleShot(0, lambda: QMessageBox.warning(self, "命令文件", text))
            else:
                QMessageBox.warning(self, "导入命令", text)

        if show_feedback:
            QMessageBox.information(self, "导入命令", f"已加载 {len(configs)} 条命令。")

    def import_commands(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "导入命令列表",
            str(self.app_dir),
            "WZH BLE命令列表 (*.txt *.json);;所有文件 (*.*)",
        )
        if not path:
            return
        try:
            text = Path(path).read_text(encoding="utf-8-sig")
            item_type, payload = decode_document(text, "COMMAND_LIST")
            if item_type != "COMMAND_LIST":
                raise ValueError("请选择命令列表文件")
            self._apply_command_payload(payload)
        except Exception as exc:
            QMessageBox.critical(self, "导入命令", str(exc))

    def export_commands(self) -> None:
        project_name = self._current_project.name if self._current_project else "commands"
        default_path = self.app_dir / f"{sanitize_filename(project_name)}_COMMAND_LIST_V2.txt"
        path, _ = QFileDialog.getSaveFileName(
            self,
            "导出命令列表",
            str(default_path),
            "WZH BLE命令列表 (*.txt)",
        )
        if not path:
            return
        try:
            Path(path).write_text(
                encode_document("COMMAND_LIST", self._command_payload()),
                encoding="utf-8",
            )
        except Exception as exc:
            QMessageBox.critical(self, "导出命令", f"保存命令文件失败: {exc}")
            return
        QMessageBox.information(self, "导出命令", f"命令已导出到:\n{path}")

    def cloud_import_commands(self) -> None:
        if not self._require_cloud_login():
            return
        try:
            selected = self._choose_cloud_item("PROJECT")
            if selected:
                detail = self.cloud.get_item(str(selected["id"]))
                _project, commands, _options = self._parse_project_payload(
                    detail.get("payload")
                )
                self._apply_command_payload(
                    {
                        "commands": [
                            self._command_to_json(command, index)
                            for index, command in enumerate(commands)
                        ]
                    }
                )
        except CloudError as exc:
            self._update_cloud_status()
            QMessageBox.critical(self, "云端导入", str(exc))

    def cloud_upload_commands(self) -> None:
        if not self._require_cloud_login():
            return
        try:
            if self._current_project is None:
                QMessageBox.warning(self, "上传云端", "当前没有项目。")
                return
            self._snapshot_current_project()
            self._upload_project_payload(self._project_payload(self._current_project))
        except CloudError as exc:
            self._update_cloud_status()
            QMessageBox.critical(self, "上传云端", str(exc))

    def _start_rx_log_capture(self) -> None:
        self._close_rx_log_capture()

        record = self._active_device or self.controller.last_device
        if record is None:
            return

        try:
            self.logs_dir.mkdir(parents=True, exist_ok=True)
            file_name = f"{sanitize_filename(record.name)}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
            self._rx_log_path = self.logs_dir / file_name
            self._rx_log_handle = self._rx_log_path.open("w", encoding="utf-8", newline="\n")
            for line in self._rx_history:
                self._rx_log_handle.write(line + "\n")
            self._rx_log_handle.flush()
        except Exception as exc:
            self._rx_log_path = None
            self._rx_log_handle = None
            if self.terminal_page.save_rx_checkbox.isChecked():
                self.terminal_page.save_rx_checkbox.blockSignals(True)
                self.terminal_page.save_rx_checkbox.setChecked(False)
                self.terminal_page.save_rx_checkbox.blockSignals(False)
            QMessageBox.critical(self, "保存日志", f"创建日志文件失败: {exc}")

    def _append_rx_log_line(self, line: str) -> None:
        if self._rx_log_handle is None:
            return
        try:
            self._rx_log_handle.write(line + "\n")
            self._rx_log_handle.flush()
        except Exception as exc:
            self._close_rx_log_capture()
            if self.terminal_page.save_rx_checkbox.isChecked():
                self.terminal_page.save_rx_checkbox.blockSignals(True)
                self.terminal_page.save_rx_checkbox.setChecked(False)
                self.terminal_page.save_rx_checkbox.blockSignals(False)
            QMessageBox.critical(self, "保存日志", f"写入日志失败: {exc}")

    def _close_rx_log_capture(self) -> None:
        if self._rx_log_handle is not None:
            try:
                self._rx_log_handle.close()
            except Exception:
                pass
        self._rx_log_handle = None
        self._rx_log_path = None

    def closeEvent(self, event: QCloseEvent) -> None:
        self._closing = True
        self._snapshot_current_project(persist=True)
        self.startup_page.stop()
        self.stop_scan_updates(clear_devices=False)
        self._close_rx_log_capture()
        self.controller.shutdown()
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self._button_feedback_filter)
        super().closeEvent(event)


def main() -> int:
    app = QApplication(sys.argv)
    configure_application(app)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
