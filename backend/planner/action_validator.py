from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qsl, urlparse

from .actions import PlannerAction, PlannerActionType
from .allowlists import (
    ALLOWED_DOMAINS,
    ALLOWED_SKILLS,
    ALLOWED_TOOLS,
    ALLOWED_URL_SCHEME_PARAMS,
    ALLOWED_URL_SCHEMES,
    CONDITIONALLY_ALLOWED_TOOLS,
    FORBIDDEN_PARAM_NAMES,
    SENSITIVE_PARAM_NAMES,
)


@dataclass
class ValidationResult:
    allowed: bool
    reason: str = "allowed"
    violation_code: str | None = None


def validate_url(url: str) -> bool:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        return False
    hostname = (parsed.hostname or "").lower()
    return hostname in ALLOWED_DOMAINS


def validate_url_scheme(url: str) -> bool:
    if not any(url.startswith(scheme) for scheme in ALLOWED_URL_SCHEMES):
        return False
    parsed = urlparse(url)
    for key, _value in parse_qsl(parsed.query, keep_blank_values=True):
        lowered = key.lower()
        if lowered not in ALLOWED_URL_SCHEME_PARAMS:
            return False
        if lowered in SENSITIVE_PARAM_NAMES:
            return False
    return True


class ActionValidator:
    def validate(self, action: PlannerAction, *, from_cloud_planner: bool = True) -> ValidationResult:
        if action.action_type == PlannerActionType.DISPATCH_SKILL:
            if action.skill_name not in ALLOWED_SKILLS:
                return ValidationResult(False, f"skill not allowed: {action.skill_name}", "SKILL_NOT_ALLOWED")
        if action.action_type == PlannerActionType.DISPATCH_TOOL:
            if action.tool_name in CONDITIONALLY_ALLOWED_TOOLS:
                if not from_cloud_planner or action.tool_name != "desktop_find_control":
                    return ValidationResult(False, f"conditional tool not allowed: {action.tool_name}", "TOOL_NOT_ALLOWED")
            elif action.tool_name not in ALLOWED_TOOLS:
                return ValidationResult(False, f"tool not allowed: {action.tool_name}", "TOOL_NOT_ALLOWED")
        if action.action_type in {PlannerActionType.SEND_HUMAN_RESPONSE, PlannerActionType.RESUME_TASK}:
            selected = action.params.get("selected_option")
            if selected and selected not in {"continue", "cancel", "manual_done"}:
                return ValidationResult(False, f"human response option not allowed: {selected}", "HUMAN_RESPONSE_NOT_ALLOWED")
        return self.validate_params(action.params)

    def validate_params(self, params: dict[str, Any]) -> ValidationResult:
        violation = _find_forbidden_param(params)
        if violation:
            return ValidationResult(False, f"forbidden param: {violation}", "FORBIDDEN_PARAM")

        for value in _iter_values(params):
            if isinstance(value, str):
                lowered = value.strip().lower()
                if lowered.startswith(("http://", "https://")) and not validate_url(value):
                    return ValidationResult(False, f"url not allowed: {value}", "DOMAIN_NOT_ALLOWED")
                if lowered.startswith(("wemeet://", "wemeetapp://")) and not validate_url_scheme(value):
                    return ValidationResult(False, f"url scheme not allowed: {value}", "URL_SCHEME_NOT_ALLOWED")
                if lowered.startswith(("cmd ", "powershell", "pwsh ", "sh ", "bash ")):
                    return ValidationResult(False, "shell-like command is forbidden", "SHELL_FORBIDDEN")
        return ValidationResult(True)


def _find_forbidden_param(value: Any, path: str = "") -> str | None:
    if isinstance(value, dict):
        for key, nested in value.items():
            key_text = str(key).lower()
            current_path = f"{path}.{key}" if path else str(key)
            if key_text in FORBIDDEN_PARAM_NAMES or key_text in SENSITIVE_PARAM_NAMES:
                return current_path
            found = _find_forbidden_param(nested, current_path)
            if found:
                return found
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            found = _find_forbidden_param(nested, f"{path}[{index}]")
            if found:
                return found
    return None


def _iter_values(value: Any):
    if isinstance(value, dict):
        for nested in value.values():
            yield from _iter_values(nested)
    elif isinstance(value, list):
        for nested in value:
            yield from _iter_values(nested)
    else:
        yield value
