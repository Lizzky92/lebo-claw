from __future__ import annotations

import pathlib
import sys
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[1]
AGENT_DIR = ROOT / "agent"
BACKEND_DIR = ROOT / "backend"
for path in (AGENT_DIR, BACKEND_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from intent_parser import extract_meeting_code as backend_extract_code
from intent_parser import mask_meeting_code as backend_mask_code
from intent_parser import validate_meeting_code as backend_validate_code
from logger_utils import SensitiveDataFilter
from skill_dispatcher import build_skill_call
from skills.meeting_common import (
    CREATE_ENTRY_KEYWORDS,
    DISPLAY_NAME_INPUT_KEYWORDS,
    FINAL_JOIN_KEYWORDS,
    JOIN_ENTRY_KEYWORDS,
    MEETING_CODE_INPUT_KEYWORDS,
    PRE_MEETING_SETTING_KEYWORDS,
    build_meeting_candidates,
    build_summary,
    detect_current_meeting_page,
    detect_pre_meeting_settings,
    mask_meeting_code,
    sanitize_display_name,
    select_display_name_input_ref,
    select_edit_ref_by_keywords,
    select_interactable_ref_by_keywords,
    validate_meeting_code,
)
from tools.desktop.desktop_url_scheme import build_safe_meeting_url, infer_meeting_url_action, is_safe_meeting_url, mask_meeting_url, sanitize_display_name as sanitize_url_name
from tools.desktop.desktop_verify import _classify_meeting_state, _meeting_state_result
from tools.tool_result import ToolResult


class Phase6StaticTests(unittest.TestCase):
    def test_extract_meeting_code_formats(self) -> None:
        cases = {
            "加入腾讯会议，会议码1234": "1234",
            "加入会议 1234": "1234",
            "会议号：123-456-789": "123456789",
            "腾讯会议号是 123 456 789": "123456789",
            "进入腾讯会议 123456789": "123456789",
            "meeting id 123456789": "123456789",
            "meeting code 123456789": "123456789",
        }
        for text, expected in cases.items():
            self.assertEqual(backend_extract_code(text), expected)

    def test_validate_meeting_code_demo_width(self) -> None:
        self.assertEqual(backend_validate_code("123")[0], False)
        self.assertEqual(backend_validate_code("1234"), (True, "MEETING_CODE_TOO_SHORT"))
        self.assertEqual(backend_validate_code("123456"), (True, None))
        self.assertEqual(backend_validate_code("1234567890123"), (True, "MEETING_CODE_TOO_LONG"))
        self.assertEqual(backend_validate_code("1234567890123456")[0], False)
        self.assertEqual(validate_meeting_code("1234"), (True, "MEETING_CODE_TOO_SHORT"))

    def test_meeting_code_masking(self) -> None:
        self.assertEqual(mask_meeting_code("1234"), "<meeting_code:4 digits>")
        self.assertEqual(backend_mask_code("123-456-789"), "<meeting_code:9 digits>")
        safe = SensitiveDataFilter.sanitize({"raw_user_text": "加入会议 1234", "meeting_code": "1234"})
        self.assertEqual(safe["raw_user_text"], "加入会议 <meeting_code:4 digits>")
        self.assertEqual(safe["meeting_code"], "<meeting_code:4 digits>")

    def test_skill_dispatcher_phase6(self) -> None:
        expectations = {
            "加入腾讯会议，会议码1234": "Meeting_Join_Skill",
            "加入会议 1234": "Meeting_Join_Skill",
            "会议码1234": "Meeting_Join_Skill",
            "创建一个腾讯会议": "Meeting_Create_Quick_Skill",
            "快速会议": "Meeting_Create_Quick_Skill",
            "查找腾讯会议": "TencentMeetingProbeSkill",
            "预约一个主题为项目评审的腾讯会议": "UnsupportedTargetSkill",
            "搜索一部热门电影并播放相关视频": "Movie_Play_Skill",
        }
        for text, expected in expectations.items():
            payload = build_skill_call("task-test", text)
            self.assertEqual(payload["skill_name"], expected)
        join_payload = build_skill_call("task-test", "加入腾讯会议，会议码1234")
        self.assertEqual(join_payload["params"]["meeting_code"], "1234")
        self.assertEqual(join_payload["params"]["warning"], "MEETING_CODE_TOO_SHORT")

    def test_ref_selectors(self) -> None:
        desktop = {
            "desktop": {
                "controls": [
                    _control("d1", "预约会议", "Button"),
                    _control("d2", "加入会议", "Button"),
                    _control("d3", "会议号", "Edit", editable=True, interactable=True),
                    _control("d4", "快速会议", "Button"),
                ]
            }
        }
        self.assertEqual(select_interactable_ref_by_keywords(desktop, JOIN_ENTRY_KEYWORDS)["ref"], "d2")
        self.assertEqual(select_interactable_ref_by_keywords(desktop, CREATE_ENTRY_KEYWORDS)["ref"], "d4")
        self.assertEqual(select_edit_ref_by_keywords(desktop, MEETING_CODE_INPUT_KEYWORDS)["ref"], "d3")
        candidates = build_meeting_candidates(desktop["desktop"])
        self.assertEqual({item["candidate_type"] for item in candidates}, {"join_meeting", "quick_meeting", "meeting_code_input"})

    def test_display_name_input_detection(self) -> None:
        desktop = {"desktop": {"controls": [_control("d5", DISPLAY_NAME_INPUT_KEYWORDS[1], "Edit", editable=True, interactable=True)]}}
        self.assertEqual(select_display_name_input_ref(desktop)["ref"], "d5")
        self.assertEqual(sanitize_display_name("LEBO Test-01"), "LEBO Test-01")
        self.assertIsNone(sanitize_display_name("token=secret"))

    def test_pre_meeting_setting_detection(self) -> None:
        desktop = {"desktop": {"controls": [_control("d6", PRE_MEETING_SETTING_KEYWORDS[2], "Text"), _control("d7", FINAL_JOIN_KEYWORDS[1], "Button")]}}
        self.assertTrue(detect_pre_meeting_settings(desktop))

    def test_verify_meeting_entered_classifier(self) -> None:
        self.assertEqual(_classify_meeting_state({"desktop": {"controls": [_control("d8", "离开会议", "Button")]}}), "JOINED")
        self.assertEqual(_classify_meeting_state({"desktop": {"controls": [_control("d9", "等待主持人", "Text")]}}), "WAITING_ROOM")
        self.assertEqual(_classify_meeting_state({"desktop": {"controls": [_control("d10", "会议号不存在", "Text")]}}), "INVALID_MEETING_CODE")
        self.assertEqual(_classify_meeting_state({"desktop": {"controls": [_control("d11", "会议密码", "Edit", editable=True)]}}), "MEETING_PASSWORD_REQUIRED")
        unknown = _meeting_state_result("UNKNOWN", ToolResult("success", "snapshot", data={"desktop": {"controls": []}}), 1)
        self.assertEqual(unknown.status, "failed")
        self.assertEqual(unknown.error["code"], "UNKNOWN_MEETING_STATE")

    def test_url_scheme_safety(self) -> None:
        url = build_safe_meeting_url("join", meeting_code="1234", display_name="LEBO Test")
        self.assertTrue(url.startswith("wemeetapp://"))
        self.assertIn("meeting_code=1234", url)
        self.assertTrue(is_safe_meeting_url(url))
        self.assertEqual(infer_meeting_url_action(url), "join")
        self.assertIn("meeting_code=<masked>", mask_meeting_url(url))
        quick_url = build_safe_meeting_url("quick")
        self.assertEqual(infer_meeting_url_action(quick_url), "quick")
        self.assertFalse(is_safe_meeting_url("https://example.com/?meeting_code=1234"))
        self.assertFalse(is_safe_meeting_url("wemeetapp://page/meeting/join?password=1234"))
        self.assertEqual(sanitize_url_name("张三 Test-1"), "张三 Test-1")
        with self.assertRaises(ValueError):
            build_safe_meeting_url("join", meeting_code="123")

    def test_human_confirmation_resume_points_are_present(self) -> None:
        join_text = (AGENT_DIR / "skills" / "meeting_join_skill.py").read_text(encoding="utf-8")
        create_text = (AGENT_DIR / "skills" / "meeting_create_quick_skill.py").read_text(encoding="utf-8")
        for token in ("AFTER_LOGIN_CHECK", "AFTER_CLICK_JOIN_MEETING", "AFTER_TYPE_MEETING_CODE", "AFTER_DISPLAY_NAME_INPUT", "AFTER_PRE_MEETING_SETTING", "AFTER_PERMISSION_CONFIRM"):
            self.assertIn(token, join_text)
        for token in ("AFTER_LOGIN_CHECK", "AFTER_CLICK_CREATE_MEETING", "AFTER_PRE_MEETING_SETTING", "AFTER_PERMISSION_CONFIRM", "SNAPSHOT_MAIN_WINDOW"):
            self.assertIn(token, create_text)
        self.assertIn("_resume_after_human", join_text)
        self.assertNotIn("用户已接管处理，腾讯会议加入流程暂停在人工确认后", join_text)
        self.assertNotIn('state_name in {"JOINED", "WAITING_ROOM", "PRE_MEETING_SETTING", "UNKNOWN"}', join_text)
        self.assertIn("CREATE_NOT_VERIFIED", create_text)
        self.assertNotIn('state_name in {"JOINED", "PRE_MEETING_SETTING", "UNKNOWN"}', create_text)

    def test_meeting_snapshot_page_and_inferred_candidates(self) -> None:
        desktop = {
            "backend": "uia",
            "snapshot_id": "dsnap-home",
            "controls": [
                _control("d1", "", "Pane", interactable=False, class_name="NXQtDraggableArea", tree_path=[0, 1], bounding_box={"x": 100, "y": 100, "w": 180, "h": 80}),
                _control("d2", "加入会议", "Text", interactable=False, class_name="NXQtText", tree_path=[0, 1, 0], bounding_box={"x": 120, "y": 120, "w": 80, "h": 24}),
                _control("d3", "", "Pane", interactable=False, class_name="NXQtDraggableArea", tree_path=[0, 2], bounding_box={"x": 300, "y": 100, "w": 180, "h": 80}),
                _control("d4", "快速会议", "Text", interactable=False, class_name="NXQtText", tree_path=[0, 2, 0], bounding_box={"x": 320, "y": 120, "w": 80, "h": 24}),
                _control("d5", "", "Pane", auto_id="QApplication.wemeet://page/home", interactable=False, class_name="NXQtWindow", tree_path=[0], bounding_box={"x": 0, "y": 0, "w": 800, "h": 600}),
            ],
        }
        self.assertEqual(detect_current_meeting_page(desktop), "home")
        candidates = build_meeting_candidates(desktop)
        self.assertEqual({item["candidate_type"] for item in candidates}, {"join_meeting", "quick_meeting"})
        self.assertTrue(all(item["candidate_source"] == "control_tree_inferred" for item in candidates))
        summary = build_summary({**desktop, "meeting_candidates": candidates, "current_page": "home"})
        self.assertEqual(summary["current_page"], "home")
        self.assertEqual(summary["candidate_count"], 2)

    def test_no_forbidden_phase6_automation(self) -> None:
        forbidden = ("desktop_find_control(", "shell=True", "pytesseract", "easyocr", "cv2.matchTemplate", "pyautogui.click")
        offenders: list[str] = []
        for path in (AGENT_DIR / "skills").glob("*.py"):
            text = _strip_comments(path.read_text(encoding="utf-8"))
            for token in forbidden:
                if token in text:
                    offenders.append(f"{path.name}:{token}")
        self.assertEqual(offenders, [])


def _control(
    ref: str,
    name: str,
    control_type: str,
    editable: bool = False,
    interactable: bool = True,
    *,
    auto_id: str = "",
    class_name: str | None = None,
    tree_path: list[int] | None = None,
    bounding_box: dict | None = None,
) -> dict:
    return {
        "ref": ref,
        "snapshot_id": "dsnap-0001",
        "name": name,
        "control_type": control_type,
        "auto_id": auto_id,
        "class_name": class_name or control_type,
        "enabled": True,
        "visible": True,
        "editable": editable,
        "interactable": interactable,
        "is_password": False,
        "source": "uia",
        "tree_path": tree_path or [],
        "bounding_box": bounding_box or {"x": 0, "y": 0, "w": 0, "h": 0},
    }


def _strip_comments(text: str) -> str:
    lines = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            continue
        lines.append(line)
    return "\n".join(lines)
