from __future__ import annotations

import pathlib
import sys
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[1]
AGENT_DIR = ROOT / "agent"
if str(AGENT_DIR) not in sys.path:
    sys.path.insert(0, str(AGENT_DIR))

from tools.desktop.desktop_refs import DesktopRef, DesktopRefStore
from tools.desktop.desktop_security import get_allowed_app, is_password_like
from tools.desktop.desktop_tools import desktop_launch_app, desktop_type_ref
from tools.tool_result import ToolResult


class Phase5StaticTests(unittest.TestCase):
    def test_desktop_ref_store_generates_snapshot_and_ref_ids(self) -> None:
        store = DesktopRefStore()
        snapshot_id = store.new_snapshot("无标题 - 记事本", 123)
        self.assertEqual(snapshot_id, "dsnap-0001")
        self.assertEqual(store.next_ref_id(), "dref_001")

    def test_new_snapshot_expires_old_refs(self) -> None:
        store = DesktopRefStore()
        first_snapshot = store.new_snapshot("无标题 - 记事本", 123)
        ref = DesktopRef(
            ref=store.next_ref_id(),
            snapshot_id=first_snapshot,
            name="文本编辑器",
            control_type="Edit",
            auto_id="15",
            runtime_id="1.2.3",
            class_name="RichEditD2DPT",
            tree_path=[0],
            bounding_box={"x": 0, "y": 0, "w": 100, "h": 100},
            window_title="无标题 - 记事本",
            window_handle=123,
            enabled=True,
            visible=True,
            editable=True,
            is_password=False,
            interactable=True,
            value="",
            source="uia",
            raw=None,
        )
        store.add_ref(ref)
        self.assertIsNone(store.get_ref("dref_001", first_snapshot)[1])
        store.new_snapshot("无标题 - 记事本", 123)
        _, error = store.get_ref("dref_001", first_snapshot)
        self.assertEqual(error["internal_code"], "REF_NOT_FOUND")

    def test_snapshot_id_mismatch_returns_ref_expired(self) -> None:
        store = DesktopRefStore()
        snapshot_id = store.new_snapshot("无标题 - 记事本", 123)
        ref = DesktopRef(
            ref=store.next_ref_id(),
            snapshot_id=snapshot_id,
            name="文本编辑器",
            control_type="Edit",
            auto_id="15",
            runtime_id="1.2.3",
            class_name="RichEditD2DPT",
            tree_path=[0],
            bounding_box={"x": 0, "y": 0, "w": 100, "h": 100},
            window_title="无标题 - 记事本",
            window_handle=123,
            enabled=True,
            visible=True,
            editable=True,
            is_password=False,
            interactable=True,
            value="",
            source="uia",
            raw=None,
        )
        store.add_ref(ref)
        _, error = store.get_ref("dref_001", "dsnap-9999")
        self.assertEqual(error["internal_code"], "REF_EXPIRED")

    def test_meeting_code_is_not_password_by_keyword_alone(self) -> None:
        self.assertFalse(is_password_like("会议码", None, "Edit"))
        self.assertFalse(is_password_like("Meeting Code", None, "Edit"))
        self.assertTrue(is_password_like("Verification Code", None, "Edit"))
        self.assertTrue(is_password_like("密码", None, "Edit"))

    def test_non_whitelist_app_is_blocked(self) -> None:
        self.assertIsNone(get_allowed_app("cmd"))
        result = desktop_launch_app("cmd")
        self.assertEqual(result.status, "failed")
        self.assertEqual(result.error["code"], "APP_NOT_ALLOWED")

    def test_tool_result_has_no_ok_field(self) -> None:
        payload = ToolResult(status="success", message="done").to_dict()
        self.assertNotIn("ok", payload)
        self.assertEqual(payload["status"], "success")

    def test_skills_do_not_reference_desktop_find_control(self) -> None:
        skills_dir = AGENT_DIR / "skills"
        offenders = []
        for path in skills_dir.glob("*.py"):
            if path.name == "__init__.py":
                continue
            if "desktop_find_control" in path.read_text(encoding="utf-8"):
                offenders.append(path.name)
        self.assertEqual(offenders, [])

    def test_tencent_probe_does_not_operate_meeting_controls(self) -> None:
        text = (AGENT_DIR / "skills" / "tencent_meeting_probe_skill.py").read_text(encoding="utf-8")
        self.assertNotIn("desktop_click_ref", text)
        self.assertNotIn("desktop_type_ref", text)


if __name__ == "__main__":
    unittest.main()
