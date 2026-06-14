from __future__ import annotations

from enum import Enum


class TaskState(str, Enum):
    TASK_CREATED = "TASK_CREATED"
    INTENT_PARSING = "INTENT_PARSING"
    INTENT_PARSED = "INTENT_PARSED"
    SKILL_SELECTED = "SKILL_SELECTED"
    TOOL_PLAN_SELECTED = "TOOL_PLAN_SELECTED"
    DISPATCHING_TO_AGENT = "DISPATCHING_TO_AGENT"
    RUNNING = "RUNNING"
    WAITING_AGENT_RESULT = "WAITING_AGENT_RESULT"
    ERROR_RECEIVED = "ERROR_RECEIVED"
    RECOVERY_PLANNING = "RECOVERY_PLANNING"
    RETRYING = "RETRYING"
    WAITING_HUMAN_CONFIRMATION = "WAITING_HUMAN_CONFIRMATION"
    WAITING_USER_INPUT = "WAITING_USER_INPUT"
    HUMAN_CONFIRMED = "HUMAN_CONFIRMED"
    HUMAN_CANCELLED = "HUMAN_CANCELLED"
    HUMAN_TIMEOUT = "HUMAN_TIMEOUT"
    RESUMING = "RESUMING"
    CANCELLING = "CANCELLING"
    PARTIAL_SUCCESS = "PARTIAL_SUCCESS"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    SUPERSEDED = "SUPERSEDED"


TERMINAL_STATES = {
    TaskState.PARTIAL_SUCCESS,
    TaskState.COMPLETED,
    TaskState.FAILED,
    TaskState.CANCELLED,
    TaskState.SUPERSEDED,
}


ALLOWED_TRANSITIONS: dict[TaskState, set[TaskState]] = {
    TaskState.TASK_CREATED: {TaskState.INTENT_PARSING, TaskState.CANCELLED},
    TaskState.INTENT_PARSING: {
        TaskState.INTENT_PARSED,
        TaskState.WAITING_USER_INPUT,
        TaskState.FAILED,
        TaskState.CANCELLED,
    },
    TaskState.INTENT_PARSED: {
        TaskState.SKILL_SELECTED,
        TaskState.TOOL_PLAN_SELECTED,
        TaskState.WAITING_USER_INPUT,
        TaskState.FAILED,
        TaskState.CANCELLED,
    },
    TaskState.SKILL_SELECTED: {
        TaskState.DISPATCHING_TO_AGENT,
        TaskState.CANCELLED,
        TaskState.SUPERSEDED,
    },
    TaskState.TOOL_PLAN_SELECTED: {
        TaskState.DISPATCHING_TO_AGENT,
        TaskState.CANCELLED,
        TaskState.SUPERSEDED,
    },
    TaskState.DISPATCHING_TO_AGENT: {
        TaskState.RUNNING,
        TaskState.WAITING_AGENT_RESULT,
        TaskState.FAILED,
        TaskState.CANCELLED,
        TaskState.SUPERSEDED,
    },
    TaskState.RUNNING: {
        TaskState.WAITING_AGENT_RESULT,
        TaskState.WAITING_HUMAN_CONFIRMATION,
        TaskState.ERROR_RECEIVED,
        TaskState.COMPLETED,
        TaskState.PARTIAL_SUCCESS,
        TaskState.FAILED,
        TaskState.CANCELLED,
        TaskState.SUPERSEDED,
    },
    TaskState.WAITING_AGENT_RESULT: {
        TaskState.ERROR_RECEIVED,
        TaskState.WAITING_HUMAN_CONFIRMATION,
        TaskState.COMPLETED,
        TaskState.PARTIAL_SUCCESS,
        TaskState.FAILED,
        TaskState.CANCELLED,
        TaskState.SUPERSEDED,
    },
    TaskState.ERROR_RECEIVED: {
        TaskState.RECOVERY_PLANNING,
        TaskState.WAITING_HUMAN_CONFIRMATION,
        TaskState.FAILED,
        TaskState.CANCELLED,
        TaskState.SUPERSEDED,
    },
    TaskState.RECOVERY_PLANNING: {
        TaskState.DISPATCHING_TO_AGENT,
        TaskState.RETRYING,
        TaskState.WAITING_HUMAN_CONFIRMATION,
        TaskState.WAITING_USER_INPUT,
        TaskState.FAILED,
        TaskState.CANCELLED,
        TaskState.SUPERSEDED,
    },
    TaskState.RETRYING: {
        TaskState.DISPATCHING_TO_AGENT,
        TaskState.RUNNING,
        TaskState.WAITING_AGENT_RESULT,
        TaskState.WAITING_HUMAN_CONFIRMATION,
        TaskState.ERROR_RECEIVED,
        TaskState.FAILED,
        TaskState.CANCELLED,
        TaskState.SUPERSEDED,
    },
    TaskState.WAITING_HUMAN_CONFIRMATION: {
        TaskState.HUMAN_CONFIRMED,
        TaskState.HUMAN_CANCELLED,
        TaskState.HUMAN_TIMEOUT,
        TaskState.CANCELLED,
        TaskState.SUPERSEDED,
    },
    TaskState.HUMAN_CONFIRMED: {
        TaskState.RESUMING,
        TaskState.PARTIAL_SUCCESS,
        TaskState.FAILED,
    },
    TaskState.HUMAN_CANCELLED: {TaskState.CANCELLING, TaskState.CANCELLED},
    TaskState.HUMAN_TIMEOUT: {TaskState.FAILED},
    TaskState.RESUMING: {
        TaskState.RUNNING,
        TaskState.WAITING_AGENT_RESULT,
        TaskState.WAITING_HUMAN_CONFIRMATION,
        TaskState.PARTIAL_SUCCESS,
        TaskState.FAILED,
        TaskState.CANCELLED,
    },
    TaskState.CANCELLING: {
        TaskState.CANCELLED,
        TaskState.FAILED,
    },
    TaskState.WAITING_USER_INPUT: {
        TaskState.INTENT_PARSED,
        TaskState.SKILL_SELECTED,
        TaskState.CANCELLED,
        TaskState.SUPERSEDED,
        TaskState.FAILED,
    },
}


class InvalidTaskTransition(ValueError):
    pass


def parse_task_state(value: TaskState | str) -> TaskState:
    if isinstance(value, TaskState):
        return value
    return TaskState(str(value))


def is_terminal_state(value: TaskState | str) -> bool:
    return parse_task_state(value) in TERMINAL_STATES


def assert_transition_allowed(from_state: TaskState | str, to_state: TaskState | str) -> None:
    source = parse_task_state(from_state)
    target = parse_task_state(to_state)
    if source == target:
        return
    if source in TERMINAL_STATES:
        raise InvalidTaskTransition(f"terminal task state {source.value} cannot transition to {target.value}")
    allowed = ALLOWED_TRANSITIONS.get(source, set())
    if target not in allowed:
        raise InvalidTaskTransition(f"illegal task state transition: {source.value} -> {target.value}")
