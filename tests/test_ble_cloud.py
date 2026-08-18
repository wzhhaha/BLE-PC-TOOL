import tempfile
import unittest
from pathlib import Path

import ble_cloud


class BleCloudFormatTests(unittest.TestCase):
    def test_command_list_round_trip_preserves_unicode_and_escaped_content(self):
        payload = {
            "sourceProjectId": "DE26",
            "sourceProjectName": "测试项目",
            "displayOptions": {
                "showTimestamp": True,
                "showHex": True,
                "showUtf8": True,
            },
            "commands": [
                {
                    "id": "one",
                    "mode": "ESCAPED_STRING",
                    "intervalMs": 25,
                    "content": r"AT\r\n\xAA",
                }
            ],
        }
        text = ble_cloud.encode_document("COMMAND_LIST", payload)
        item_type, decoded = ble_cloud.decode_document(text, "COMMAND_LIST")
        self.assertEqual(item_type, "COMMAND_LIST")
        self.assertEqual(decoded, payload)

    def test_legacy_three_and_six_column_files_are_supported(self):
        three = "UTF-8\t10\tAT+TEST"
        item_type, payload = ble_cloud.decode_document(three, "COMMAND_LIST")
        self.assertEqual(item_type, "COMMAND_LIST")
        self.assertEqual(payload["commands"][0]["content"], "AT+TEST")

        six = "# BLE_TOOL_LOG_OPTIONS\t0\t1\t1\nHEX\t50\t0\t1\t1\tAA BB"
        item_type, payload = ble_cloud.decode_document(six, "COMMAND_LIST")
        self.assertEqual(item_type, "COMMAND_LIST")
        self.assertFalse(payload["displayOptions"]["showTimestamp"])
        self.assertTrue(payload["displayOptions"]["showUtf8"])

    def test_project_bundle_round_trip_keeps_per_project_commands(self):
        payload = {
            "projects": [
                {
                    "id": "project-1",
                    "name": "DE26",
                    "matchType": "name_prefix",
                    "matchValue": "TLG",
                    "displayOptions": {
                        "showTimestamp": True,
                        "showHex": True,
                        "showUtf8": False,
                    },
                    "commands": [
                        {
                            "id": "cmd-1",
                            "mode": "UTF8",
                            "intervalMs": 100,
                            "content": "APP+GET APN",
                        }
                    ],
                }
            ]
        }
        text = ble_cloud.encode_document("PROJECT_BUNDLE", payload)
        item_type, decoded = ble_cloud.decode_document(text, "PROJECT_BUNDLE")
        self.assertEqual(item_type, "PROJECT_BUNDLE")
        self.assertEqual(decoded["projects"][0]["commands"][0]["content"], "APP+GET APN")

    def test_single_project_v2_round_trip(self):
        payload = {
            "project": {
                "id": "project-1",
                "name": "DE26",
                "matchType": "name_suffix",
                "matchValue": "-BLE",
                "displayOptions": {
                    "showTimestamp": True,
                    "showHex": True,
                    "showUtf8": False,
                },
                "commands": [
                    {
                        "id": "cmd-1",
                        "mode": "HEX",
                        "intervalMs": 0,
                        "content": "AA 55",
                    }
                ],
            }
        }
        text = ble_cloud.encode_document("PROJECT", payload)
        item_type, decoded = ble_cloud.decode_document(text, "PROJECT")
        self.assertEqual(item_type, "PROJECT")
        self.assertEqual(decoded, payload)


if __name__ == "__main__":
    unittest.main()
