from __future__ import annotations

import pathlib
import sys
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[1]
AGENT_DIR = ROOT / "agent"
if str(AGENT_DIR) not in sys.path:
    sys.path.insert(0, str(AGENT_DIR))
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from logger_utils import SensitiveDataFilter
from skill_dispatcher import build_skill_call
from skills.tencent_meeting_probe_skill import TencentMeetingProbeSkill
from tools.desktop.desktop_refs import DesktopRef, DesktopRefStore
from tools.desktop.desktop_security import get_allowed_app, is_password_like, resolve_app_executables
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

    def test_phase6_meeting_inputs_route_to_real_skills(self) -> None:
        expectations = {
            "加入腾讯会议，会议码1234": "Meeting_Join_Skill",
            "加入会议 1234": "Meeting_Join_Skill",
            "输入会议码1234": "Meeting_Join_Skill",
            "进入会议": "Meeting_Join_Skill",
            "参加会议": "Meeting_Join_Skill",
            "创建一个腾讯会议": "Meeting_Create_Quick_Skill",
            "开一个腾讯会议": "Meeting_Create_Quick_Skill",
            "快速会议": "Meeting_Create_Quick_Skill",
            "马上开会": "Meeting_Create_Quick_Skill",
            "开会": "Meeting_Create_Quick_Skill",
            "搜索腾讯会议并加入，会议码1234": "Meeting_Join_Skill",
            "查看控件后创建一个腾讯会议": "Meeting_Create_Quick_Skill",
            "预约一个主题为项目评审的腾讯会议": "UnsupportedTargetSkill",
            "识别腾讯会议后预约一个主题为项目评审的会议": "UnsupportedTargetSkill",
            "预定一个会议": "UnsupportedTargetSkill",
            "预约明天下午3点的会议": "UnsupportedTargetSkill",
            "搜索一部热门电影并播放相关视频": "Movie_Play_Skill",
        }
        for user_input, expected_skill in expectations.items():
            with self.subTest(user_input=user_input):
                payload = build_skill_call("task-test", user_input)
                self.assertEqual(payload["skill_name"], expected_skill)
                if "预约" in user_input or "预定" in user_input:
                    self.assertEqual(payload["params"]["target"], "meeting_schedule")

    def test_tencent_probe_inputs_still_route_to_probe(self) -> None:
        for user_input in (
            "探测腾讯会议",
            "识别腾讯会议",
            "搜索腾讯会议",
            "查找腾讯会议",
            "检测腾讯会议",
            "打开腾讯会议",
            "查看腾讯会议控件",
            "检查腾讯会议控件",
            "识别腾讯会议控件",
            "查看腾讯会议窗口",
            "扫描腾讯会议窗口",
            "腾讯会议控件探测",
            "腾讯会议窗口探测",
        ):
            payload = build_skill_call("task-test", user_input)
            self.assertEqual(payload["skill_name"], "TencentMeetingProbeSkill")

    def test_meeting_business_intent_wins_over_probe_words(self) -> None:
        expectations = {
            "查找腾讯会议并加入": "Meeting_Join_Skill",
            "识别腾讯会议后输入会议码1234": "Meeting_Join_Skill",
            "探测腾讯会议并创建会议": "Meeting_Create_Quick_Skill",
            "识别腾讯会议后进入会议": "Meeting_Join_Skill",
            "查找腾讯会议后参加会议": "Meeting_Join_Skill",
        }
        for user_input in (
            "查找腾讯会议并加入",
            "识别腾讯会议后输入会议码1234",
            "探测腾讯会议并创建会议",
            "识别腾讯会议后进入会议",
            "查找腾讯会议后参加会议",
        ):
            payload = build_skill_call("task-test", user_input)
            self.assertEqual(payload["skill_name"], expectations[user_input])

    def test_logger_sanitizes_nested_image_base64(self) -> None:
        payload = {"final_observation": {"screenshot_thumbnail": "data:image/webp;base64,abcdef"}}
        safe = SensitiveDataFilter.sanitize(payload)
        self.assertEqual(safe["final_observation"]["screenshot_thumbnail"], "<base64:29 chars>")

    def test_tencent_meeting_config_contains_paths_and_titles(self) -> None:
        config = get_allowed_app("tencent_meeting")
        self.assertIsNotNone(config)
        assert config is not None
        self.assertIn("WeMeet", config["title_keywords"])
        self.assertIn("wemeetapp.exe", config["process_names"])
        self.assertTrue(any("%LOCALAPPDATA%" in path for path in config["exe_candidates"]))
        self.assertIsInstance(resolve_app_executables("tencent_meeting"), list)

    def test_meeting_candidate_has_standard_structure(self) -> None:
        skill = TencentMeetingProbeSkill()
        desktop = {
            "controls": [
                {
                    "ref": "dref_003",
                    "snapshot_id": "dsnap-0001",
                    "name": "加入会议",
                    "control_type": "Button",
                    "auto_id": "btnJoinMeeting",
                    "class_name": "Button",
                    "enabled": True,
                    "visible": True,
                    "interactable": True,
                    "editable": False,
                    "is_password": False,
                    "source": "uia",
                    "bounding_box": {"x": 1, "y": 2, "w": 3, "h": 4},
                }
            ]
        }
        candidate = skill._meeting_candidates(desktop)[0]
        expected_keys = {
            "candidate_type",
            "ref",
            "snapshot_id",
            "name",
            "control_type",
            "auto_id",
            "class_name",
            "enabled",
            "visible",
            "interactable",
            "editable",
            "is_password",
            "confidence",
            "matched_rule",
            "exclude_checked",
            "source",
            "bounding_box",
        }
        self.assertTrue(expected_keys.issubset(candidate.keys()))
        self.assertEqual(candidate["candidate_type"], "join_meeting")
        self.assertEqual(candidate["confidence"], "high")

    def test_verification_code_is_excluded_from_meeting_code_candidate(self) -> None:
        skill = TencentMeetingProbeSkill()
        desktop = {
            "controls": [
                {
                    "ref": "dref_004",
                    "snapshot_id": "dsnap-0001",
                    "name": "验证码 Meeting Code",
                    "control_type": "Edit",
                    "enabled": True,
                    "visible": True,
                    "interactable": True,
                    "editable": True,
                    "is_password": False,
                    "source": "uia",
                }
            ]
        }
        self.assertEqual(skill._meeting_candidates(desktop), [])

    def test_tencent_probe_uses_unified_window_polling(self) -> None:
        text = (AGENT_DIR / "skills" / "tencent_meeting_probe_skill.py").read_text(encoding="utf-8")
        self.assertNotIn("desktop_wait_for_window", text)
        self.assertIn("正在轮询窗口标题", text)
        self.assertIn("checked_keywords", text)

    def test_cef_like_surface_is_result_oriented(self) -> None:
        skill = TencentMeetingProbeSkill()
        self.assertTrue(
            skill._cef_like_surface(
                {
                    "controls": [
                        {"name": "最小化", "control_type": "Button", "interactable": True},
                        {"name": "最大化", "control_type": "Button", "interactable": True},
                        {"name": "关闭", "control_type": "Button", "interactable": True},
                        {"name": "BaseDialog", "control_type": "Pane", "class_name": "BaseDialog", "interactable": False},
                        {"name": "QFWidget", "control_type": "Pane", "class_name": "QFWidget", "interactable": False},
                        {"name": "NXViewRoot", "control_type": "Pane", "class_name": "NXViewRoot", "interactable": False},
                        {"name": "NXQtImage", "control_type": "Image", "class_name": "NXQtImage", "interactable": False},
                        {"name": "NXQtText", "control_type": "Text", "class_name": "NXQtText", "interactable": False},
                    ]
                }
            )
        )
        self.assertFalse(
            skill._cef_like_surface(
                {
                    "controls": [
                        {
                            "name": "普通按钮",
                            "control_type": "Button",
                            "class_name": "Qt680QWindowIcon",
                            "interactable": True,
                        },
                        {
                            "name": "普通输入框",
                            "control_type": "Edit",
                            "class_name": "Qt680QWindowIcon",
                            "interactable": True,
                        },
                        {
                            "name": "更多",
                            "control_type": "MenuItem",
                            "class_name": "Qt680QWindowIcon",
                            "interactable": True,
                        },
                        {
                            "name": "设置",
                            "control_type": "Button",
                            "class_name": "Qt680QWindowIcon",
                            "interactable": True,
                        },
                        {
                            "name": "帮助",
                            "control_type": "Button",
                            "class_name": "Qt680QWindowIcon",
                            "interactable": True,
                        },
                        {
                            "name": "状态",
                            "control_type": "Text",
                            "class_name": "Qt680QWindowIcon",
                            "interactable": False,
                        },
                    ]
                }
            )
        )

    def test_meeting_empty_candidate_summary_marks_business_controls_not_exposed(self) -> None:
        skill = TencentMeetingProbeSkill()
        desktop = {
            "backend": "uia",
            "snapshot_id": "dsnap-0001",
            "controls": [
                {"name": "最小化", "control_type": "Button", "interactable": True},
                {"name": "最大化", "control_type": "Button", "interactable": True},
                {"name": "关闭", "control_type": "Button", "interactable": True},
                {"name": "BaseDialog", "control_type": "Pane", "class_name": "BaseDialog", "interactable": False},
                {"name": "QFWidget", "control_type": "Pane", "class_name": "QFWidget", "interactable": False},
                {"name": "NXViewRoot", "control_type": "Pane", "class_name": "NXViewRoot", "interactable": False},
                {"name": "NXQtImage", "control_type": "Image", "class_name": "NXQtImage", "interactable": False},
                {"name": "NXQtText", "control_type": "Text", "class_name": "NXQtText", "interactable": False},
            ],
            "meeting_candidates": [],
        }

        summary = skill._summary(desktop)

        self.assertTrue(summary["business_controls_not_exposed"])
        self.assertTrue(summary["cef_like_surface_detected"])
        self.assertEqual(summary["candidate_count"], 0)
        self.assertEqual(summary["candidate_types"], [])
        self.assertIn("已识别腾讯会议窗口", summary["candidate_empty_reason"])


if __name__ == "__main__":
    unittest.main()
