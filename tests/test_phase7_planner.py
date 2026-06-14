from __future__ import annotations

import pathlib
import sys
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT / "backend"
AGENT_DIR = ROOT / "agent"
for path in (BACKEND_DIR, AGENT_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from planner.action_validator import ActionValidator, validate_url, validate_url_scheme
from planner.actions import PlannerAction, PlannerActionType
from planner.error_code_aliases import ErrorEnvelope, normalize_error_code
from planner.exception_planner import ExceptionPlanner, ExceptionPlannerInput
from planner.planner import Phase7Planner
from session_manager import SessionManager
from task_event_store import ProtocolError, TaskEventStore
from task_state import InvalidTaskTransition, TaskState, assert_transition_allowed


class Phase7PlannerTests(unittest.TestCase):
    def test_task_state_machine_allows_superseded_during_recovery(self) -> None:
        assert_transition_allowed(TaskState.ERROR_RECEIVED, TaskState.SUPERSEDED)
        assert_transition_allowed(TaskState.RECOVERY_PLANNING, TaskState.SUPERSEDED)
        assert_transition_allowed(TaskState.RETRYING, TaskState.SUPERSEDED)
        with self.assertRaises(InvalidTaskTransition):
            assert_transition_allowed(TaskState.FAILED, TaskState.RUNNING)
        with self.assertRaises(InvalidTaskTransition):
            assert_transition_allowed(TaskState.WAITING_HUMAN_CONFIRMATION, TaskState.RUNNING)

    def test_error_alias_preserves_original_and_canonical(self) -> None:
        self.assertEqual(normalize_error_code("MAX_STEPS_EXCEEDED"), "CIRCUIT_BREAKER")
        self.assertEqual(normalize_error_code("URL_SCHEME_FAILED"), "URL_SCHEME_NOT_EFFECTIVE")
        envelope = ErrorEnvelope.from_error({"code": "MAX_STEPS_EXCEEDED", "detail": "too many steps"})
        self.assertEqual(envelope.original_error_code, "MAX_STEPS_EXCEEDED")
        self.assertEqual(envelope.canonical_error_code, "CIRCUIT_BREAKER")

    def test_meeting_error_canonical_codes_route_to_correct_actions(self) -> None:
        planner = ExceptionPlanner()
        task = {"task_id": "task-1"}
        expectations = {
            "MEETING_PASSWORD_REQUIRED": PlannerActionType.ASK_HUMAN_CONFIRMATION,
            "DISPLAY_NAME_INPUT_REQUIRED": PlannerActionType.ASK_USER_FOR_INPUT,
            "PRE_MEETING_SETTING_UNRESOLVED": PlannerActionType.ASK_HUMAN_CONFIRMATION,
            "MISSING_MEETING_CODE": PlannerActionType.ASK_USER_FOR_INPUT,
            "INVALID_MEETING_CODE": PlannerActionType.ASK_USER_FOR_INPUT,
            "CIRCUIT_BREAKER": PlannerActionType.ASK_HUMAN_CONFIRMATION,
        }
        for code, expected in expectations.items():
            action = planner.plan(ExceptionPlannerInput(task=task, error_code=code, observation=None, retry_count=0))
            self.assertEqual(action.action_type, expected)
        breaker = planner.plan(ExceptionPlannerInput(task=task, error_code="CIRCUIT_BREAKER", observation=None, retry_count=0))
        self.assertNotEqual(breaker.action_type, PlannerActionType.DISPATCH_TOOL)

    def test_action_validator_allowlists_and_forbidden_params(self) -> None:
        validator = ActionValidator()
        self.assertTrue(validate_url("https://www.bilibili.com/video/BV1"))
        self.assertFalse(validate_url("https://example.com"))
        self.assertTrue(validate_url_scheme("wemeetapp://page/meeting/join?meeting_code=123456&name=LEBO"))
        self.assertFalse(validate_url_scheme("wemeetapp://page/meeting/join?password=123456"))

        allowed = validator.validate(
            PlannerAction(
                PlannerActionType.DISPATCH_TOOL,
                reason="probe",
                task_id="task-1",
                tool_name="desktop_find_control",
                params={"name": "加入会议", "control_type": "Button"},
            )
        )
        self.assertTrue(allowed.allowed)

        for params in (
            {"x": 1, "y": 2},
            {"shell": "rm -rf /"},
            {"password": "secret"},
            {"url": "https://example.com"},
            {"url": "wemeetapp://page/meeting/join?token=secret"},
        ):
            with self.subTest(params=params):
                result = validator.validate(
                    PlannerAction(PlannerActionType.DISPATCH_TOOL, reason="bad", task_id="task-1", tool_name="desktop_snapshot", params=params)
                )
                self.assertFalse(result.allowed)

    def test_planner_human_response_action(self) -> None:
        planner = Phase7Planner()
        task = {"task_id": "task-1", "status": "WAITING_HUMAN_CONFIRMATION", "skill_name": "Meeting_Join_Skill"}
        action = planner.plan_user_message(task=task, user_text="我已经登录了，继续")
        self.assertIsNotNone(action)
        self.assertEqual(action.action_type, PlannerActionType.SEND_HUMAN_RESPONSE)
        self.assertEqual(action.params["selected_option"], "continue")
        done = planner.plan_user_message(task=task, user_text="我已手动完成")
        self.assertEqual(done.params["selected_option"], "manual_done")

    def test_superseded_during_recovery(self) -> None:
        planner = Phase7Planner()
        for status in ("ERROR_RECEIVED", "RECOVERY_PLANNING", "RETRYING"):
            task = {"task_id": "task-old", "status": status, "skill_name": "Meeting_Join_Skill"}
            action = planner.plan_user_message(task=task, user_text="算了，换成创建一个腾讯会议")
            self.assertEqual(action.action_type, PlannerActionType.MARK_SUPERSEDED)

    def test_event_envelope_task_id_rules(self) -> None:
        store = TaskEventStore(path=ROOT / "tmp-test-events.jsonl")
        store.validate_task_id_boundary("user_message", None, task_created=False)
        with self.assertRaises(ProtocolError):
            store.validate_task_id_boundary("tool_result", None, task_created=True)
        event = store.next_envelope("tool_call", task_id="task-1")
        self.assertEqual(event.task_id, "task-1")

    def test_session_manager_phase7_fields_and_masked_params(self) -> None:
        manager = SessionManager()
        task = manager.create_task("加入腾讯会议，会议码123456")
        updated = manager.update_task(task["task_id"], "INTENT_PARSING", params={"meeting_code": "123456"})
        self.assertEqual(updated["masked_params"]["meeting_code"], "<meeting_code:6 digits>")
        waiting = manager.update_task(task["task_id"], "WAITING_USER_INPUT", message="等待补充会议码")
        self.assertEqual(waiting["status"], "WAITING_USER_INPUT")
        self.assertEqual(manager.get_busy_task()["task_id"], task["task_id"])

    def test_static_phase7_boundaries(self) -> None:
        agent_skills = "\n".join(path.read_text(encoding="utf-8") for path in (AGENT_DIR / "skills").glob("*.py"))
        self.assertNotIn("desktop_find_control(", agent_skills)
        self.assertIn('"type": "human_confirmation_required"', (AGENT_DIR / "skills" / "meeting_common.py").read_text(encoding="utf-8"))
        self.assertIn('"mode": "manual_completion_required"', (AGENT_DIR / "skills" / "meeting_common.py").read_text(encoding="utf-8"))
        gateway_text = (BACKEND_DIR / "gateway.py").read_text(encoding="utf-8")
        self.assertIn('SEND_HUMAN_RESPONSE = "SEND_HUMAN_RESPONSE"', (BACKEND_DIR / "planner" / "actions.py").read_text(encoding="utf-8"))
        self.assertIn("CIRCUIT_BREAKER", gateway_text)
        self.assertIn("_broadcast_ask_user_for_input", gateway_text)


if __name__ == "__main__":
    unittest.main()
