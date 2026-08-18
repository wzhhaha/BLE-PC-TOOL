"""WZH BLE 云端同步与跨端 TXT 格式。

该模块只依赖 Python 标准库，因此开发环境和 PyInstaller 版本都不需要
额外安装 HTTP 客户端。BLE 扫描、连接与本地文件功能不依赖本模块登录。
"""

from __future__ import annotations

import base64
import ctypes
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path
from typing import Any


DEFAULT_SERVER_URL = "http://175.178.184.119:8080"
COMMAND_LIST_MAGIC = "# WZH_BLE_COMMAND_LIST_V2"
COMMAND_LIST_MAGIC_V1 = "# WZH_BLE_COMMAND_LIST_V1"
PROJECT_MAGIC = "# WZH_BLE_PROJECT_V2"
PROJECT_BUNDLE_MAGIC = "# WZH_BLE_PROJECT_BUNDLE_V1"
SETTINGS_FILE_NAME = "ble_cloud_settings.json"
MAX_FILE_BYTES = 2 * 1024 * 1024


class CloudError(RuntimeError):
    def __init__(self, message: str, status: int = 0) -> None:
        super().__init__(message)
        self.status = status


@dataclass(slots=True)
class CloudSession:
    token: str
    expires_at: str
    user: dict[str, Any]


class _DataBlob(ctypes.Structure):
    _fields_ = [
        ("cbData", wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_byte)),
    ]


def _to_blob(data: bytes) -> tuple[_DataBlob, ctypes.Array[ctypes.c_char]]:
    buffer = ctypes.create_string_buffer(data)
    blob = _DataBlob(
        len(data),
        ctypes.cast(buffer, ctypes.POINTER(ctypes.c_byte)),
    )
    return blob, buffer


def protect_token(token: str) -> str:
    """使用 Windows DPAPI 绑定当前 Windows 用户保存会话令牌。"""
    if not token:
        return ""
    if os.name != "nt":
        return base64.b64encode(token.encode("utf-8")).decode("ascii")
    source, source_buffer = _to_blob(token.encode("utf-8"))
    output = _DataBlob()
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    if not crypt32.CryptProtectData(
        ctypes.byref(source),
        "WZH BLE session",
        None,
        None,
        None,
        0,
        ctypes.byref(output),
    ):
        raise CloudError("Windows DPAPI 无法保存登录会话")
    try:
        encrypted = ctypes.string_at(output.pbData, output.cbData)
        return base64.b64encode(encrypted).decode("ascii")
    finally:
        kernel32.LocalFree(output.pbData)
        del source_buffer


def unprotect_token(value: str) -> str:
    if not value:
        return ""
    encrypted = base64.b64decode(value)
    if os.name != "nt":
        return encrypted.decode("utf-8")
    source, source_buffer = _to_blob(encrypted)
    output = _DataBlob()
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    if not crypt32.CryptUnprotectData(
        ctypes.byref(source),
        None,
        None,
        None,
        None,
        0,
        ctypes.byref(output),
    ):
        return ""
    try:
        return ctypes.string_at(output.pbData, output.cbData).decode("utf-8")
    finally:
        kernel32.LocalFree(output.pbData)
        del source_buffer


def normalize_server_url(value: str) -> str:
    value = value.strip().rstrip("/")
    if not value:
        return DEFAULT_SERVER_URL
    parsed = urllib.parse.urlparse(value)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("服务器地址必须是完整的 http:// 或 https:// 地址")
    return value


class CloudClient:
    def __init__(self, app_dir: Path) -> None:
        self.settings_path = app_dir / SETTINGS_FILE_NAME
        self.server_url = DEFAULT_SERVER_URL
        self.session: CloudSession | None = None
        self._load()

    @property
    def is_logged_in(self) -> bool:
        return bool(self.session and self.session.token)

    @property
    def username(self) -> str:
        if not self.session:
            return ""
        user = self.session.user
        return str(user.get("displayName") or user.get("username") or user.get("email") or "")

    @property
    def uses_insecure_http(self) -> bool:
        return self.server_url.lower().startswith("http://")

    def set_server_url(self, value: str) -> None:
        self.server_url = normalize_server_url(value)
        self._save()

    def login(
        self,
        identifier: str,
        password: str,
        login_type: str = "username",
        remember_me: bool = True,
    ) -> CloudSession:
        result = self._request(
            "POST",
            "/api/v1/auth/client/login",
            {
                "loginType": login_type,
                "identifier": identifier,
                "password": password,
                "rememberMe": remember_me,
            },
            authenticated=False,
        )
        self.session = CloudSession(
            token=str(result["token"]),
            expires_at=str(result["expiresAt"]),
            user=dict(result["user"]),
        )
        self._save()
        return self.session

    def restore(self) -> bool:
        if not self.is_logged_in:
            return False
        try:
            self.session.user = dict(self._request("GET", "/api/v1/auth/me"))
            self._save()
            return True
        except CloudError as exc:
            if exc.status == 401:
                self.clear_session()
                return False
            return True

    def logout(self) -> None:
        if self.is_logged_in:
            try:
                self._request("POST", "/api/v1/auth/client/logout")
            except CloudError:
                pass
        self.clear_session()

    def clear_session(self) -> None:
        self.session = None
        self._save()

    def list_items(self, item_type: str) -> list[dict[str, Any]]:
        query = urllib.parse.urlencode({"type": item_type, "page": 1, "pageSize": 100})
        result = self._request("GET", f"/api/v1/ble/library-items?{query}")
        return list(result.get("items", []))

    def get_item(self, item_id: str) -> dict[str, Any]:
        return dict(self._request("GET", f"/api/v1/ble/library-items/{item_id}"))

    def create_item(
        self,
        item_type: str,
        name: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        return dict(
            self._request(
                "POST",
                "/api/v1/ble/library-items",
                {"type": item_type, "name": name, "payload": payload},
            )
        )

    def update_item(
        self,
        item_id: str,
        name: str,
        payload: dict[str, Any],
        revision: int,
    ) -> dict[str, Any]:
        return dict(
            self._request(
                "PUT",
                f"/api/v1/ble/library-items/{item_id}",
                {"name": name, "payload": payload, "revision": revision},
            )
        )

    def _request(
        self,
        method: str,
        path: str,
        body: dict[str, Any] | None = None,
        authenticated: bool = True,
    ) -> Any:
        headers = {
            "Accept": "application/json",
            "User-Agent": "WZH-BLE-PC/2.0",
        }
        data = None
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json; charset=utf-8"
        if authenticated:
            if not self.session:
                raise CloudError("请先登录后再使用云端功能", 401)
            headers["Authorization"] = f"Bearer {self.session.token}"
        request = urllib.request.Request(
            f"{self.server_url}{path}",
            data=data,
            headers=headers,
            method=method,
        )
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                raw = response.read()
                return json.loads(raw.decode("utf-8")) if raw else None
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            try:
                error = json.loads(raw.decode("utf-8"))
                message_value = error.get("message", f"服务器返回 {exc.code}")
                message = (
                    "；".join(str(item) for item in message_value)
                    if isinstance(message_value, list)
                    else str(message_value)
                )
            except Exception:
                message = f"服务器返回 {exc.code}"
            if exc.code == 401 and authenticated:
                self.clear_session()
                message = "登录会话已失效，已切换到离线模式"
            raise CloudError(message, exc.code) from exc
        except urllib.error.URLError as exc:
            raise CloudError(f"无法连接服务器：{exc.reason}") from exc

    def _load(self) -> None:
        if not self.settings_path.exists():
            return
        try:
            data = json.loads(self.settings_path.read_text(encoding="utf-8"))
            self.server_url = normalize_server_url(str(data.get("serverUrl", DEFAULT_SERVER_URL)))
            token = unprotect_token(str(data.get("protectedToken", "")))
            user = data.get("user")
            if token and isinstance(user, dict):
                self.session = CloudSession(
                    token=token,
                    expires_at=str(data.get("expiresAt", "")),
                    user=user,
                )
        except Exception:
            self.server_url = DEFAULT_SERVER_URL
            self.session = None

    def _save(self) -> None:
        data: dict[str, Any] = {"serverUrl": self.server_url}
        if self.session:
            data.update(
                {
                    "protectedToken": protect_token(self.session.token),
                    "expiresAt": self.session.expires_at,
                    "user": self.session.user,
                }
            )
        self.settings_path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )


def display_options_to_json(options: Any) -> dict[str, bool]:
    return {
        "showTimestamp": bool(options.show_timestamp),
        "showHex": bool(options.show_hex),
        "showUtf8": bool(options.show_utf8),
    }


def display_options_from_json(data: object) -> tuple[bool, bool, bool]:
    value = data if isinstance(data, dict) else {}
    return (
        bool(value.get("showTimestamp", True)),
        bool(value.get("showHex", True)),
        bool(value.get("showUtf8", False)),
    )


def pc_mode_to_cloud(mode: str) -> str:
    return {
        "HEX": "HEX",
        "UTF-8": "UTF8",
        "字符串": "ESCAPED_STRING",
    }.get(mode, "HEX")


def cloud_mode_to_pc(mode: str) -> str:
    return {
        "HEX": "HEX",
        "UTF8": "UTF-8",
        "ESCAPED_STRING": "字符串",
    }.get(mode, "HEX")


def encode_document(item_type: str, payload: dict[str, Any]) -> str:
    magic = {
        "COMMAND_LIST": COMMAND_LIST_MAGIC,
        "PROJECT": PROJECT_MAGIC,
        "PROJECT_BUNDLE": PROJECT_BUNDLE_MAGIC,
    }.get(item_type)
    if magic is None:
        raise ValueError(f"不支持的文档类型: {item_type}")
    return f"{magic}\n{json.dumps(payload, ensure_ascii=False, indent=2)}\n"


def decode_document(text: str, expected_type: str | None = None) -> tuple[str, dict[str, Any]]:
    stripped = text.lstrip("\ufeff \t\r\n")
    first, separator, remainder = stripped.partition("\n")
    if first.strip() in {COMMAND_LIST_MAGIC, COMMAND_LIST_MAGIC_V1}:
        return "COMMAND_LIST", _require_object(json.loads(remainder))
    if first.strip() == PROJECT_MAGIC:
        return "PROJECT", _require_object(json.loads(remainder))
    if first.strip() == PROJECT_BUNDLE_MAGIC:
        return "PROJECT_BUNDLE", _require_object(json.loads(remainder))

    parsed: Any = None
    try:
        parsed = json.loads(stripped)
    except json.JSONDecodeError:
        pass
    if isinstance(parsed, dict) and isinstance(parsed.get("projects"), list):
        return "PROJECT_BUNDLE", _legacy_projects_payload(parsed)
    if expected_type in {"PROJECT", "PROJECT_BUNDLE"}:
        raise ValueError("该文件不是有效的项目包")
    return "COMMAND_LIST", _legacy_command_payload(stripped)


def _require_object(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError("TXT中的JSON必须是对象")
    return value


def _legacy_projects_payload(value: dict[str, Any]) -> dict[str, Any]:
    projects = []
    for index, raw in enumerate(value.get("projects", [])):
        if not isinstance(raw, dict):
            continue
        projects.append(
            {
                "id": str(raw.get("id") or f"legacy-project-{index + 1}"),
                "name": str(raw.get("name") or f"项目{index + 1}"),
                "matchType": str(raw.get("matchType") or raw.get("match_type") or "all"),
                "matchValue": str(raw.get("matchValue") or raw.get("match_value") or ""),
                "displayOptions": {
                    "showTimestamp": True,
                    "showHex": True,
                    "showUtf8": False,
                },
                "commands": list(raw.get("commands") or []),
            }
        )
    return {"projects": projects}


def _legacy_command_payload(text: str) -> dict[str, Any]:
    options = {"showTimestamp": True, "showHex": True, "showUtf8": False}
    commands = []
    for line_number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        parts = line.split("\t", 5)
        if len(parts) == 4 and parts[0] == "# BLE_TOOL_LOG_OPTIONS":
            options = {
                "showTimestamp": parts[1] == "1",
                "showHex": parts[2] == "1",
                "showUtf8": parts[3] == "1",
            }
            continue
        if len(parts) == 6:
            mode, interval, timestamp, show_hex, show_utf8, content = parts
            options = {
                "showTimestamp": timestamp == "1",
                "showHex": show_hex == "1",
                "showUtf8": show_utf8 == "1",
            }
        else:
            command_parts = line.split("\t", 2)
            if len(command_parts) != 3:
                raise ValueError(f"第{line_number}行不是三列或六列命令格式")
            mode, interval, content = command_parts
        commands.append(
            {
                "id": f"legacy-command-{line_number}",
                "mode": pc_mode_to_cloud(mode),
                "intervalMs": int(interval),
                "content": content,
            }
        )
    return {
        "sourceProjectId": None,
        "sourceProjectName": None,
        "displayOptions": options,
        "commands": commands,
    }
