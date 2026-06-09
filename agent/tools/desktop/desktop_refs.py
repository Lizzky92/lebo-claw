from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class DesktopRef:
    ref: str
    snapshot_id: str
    name: str | None
    control_type: str | None
    auto_id: str | None
    runtime_id: str | None
    class_name: str | None
    tree_path: list[int]
    bounding_box: dict[str, int]
    window_title: str
    window_handle: int
    enabled: bool
    visible: bool
    editable: bool
    is_password: bool
    interactable: bool
    value: str | None
    source: str
    raw: Any

    def to_public_dict(self) -> dict[str, Any]:
        return {
            "ref": self.ref,
            "snapshot_id": self.snapshot_id,
            "name": self.name,
            "control_type": self.control_type,
            "auto_id": self.auto_id,
            "class_name": self.class_name,
            "runtime_id": self.runtime_id,
            "tree_path": self.tree_path,
            "bounding_box": self.bounding_box,
            "window_title": self.window_title,
            "window_handle": self.window_handle,
            "enabled": self.enabled,
            "visible": self.visible,
            "editable": self.editable,
            "is_password": self.is_password,
            "interactable": self.interactable,
            "value": self.value,
            "source": self.source,
        }


class DesktopRefStore:
    def __init__(self) -> None:
        self.current_snapshot_id: str | None = None
        self.refs: dict[str, DesktopRef] = {}
        self.snapshot_counter = 0
        self.ref_counter = 0
        self.window_handle: int | None = None
        self.window_title: str | None = None

    def new_snapshot(self, window_title: str, window_handle: int) -> str:
        self.snapshot_counter += 1
        self.ref_counter = 0
        self.refs = {}
        self.window_title = window_title
        self.window_handle = window_handle
        self.current_snapshot_id = f"dsnap-{self.snapshot_counter:04d}"
        return self.current_snapshot_id

    def next_ref_id(self) -> str:
        self.ref_counter += 1
        return f"dref_{self.ref_counter:03d}"

    def add_ref(self, desktop_ref: DesktopRef) -> None:
        self.refs[desktop_ref.ref] = desktop_ref

    def get_ref(self, ref: str, snapshot_id: str) -> tuple[DesktopRef | None, dict[str, str] | None]:
        if ref not in self.refs:
            return None, {
                "code": "ELEMENT_NOT_FOUND",
                "internal_code": "REF_NOT_FOUND",
                "detail": f"ref={ref} 不存在于当前 desktop ref_map",
                "suggestion": "请重新 desktop_snapshot 后再试",
            }
        item = self.refs[ref]
        if (
            snapshot_id != self.current_snapshot_id
            or item.snapshot_id != self.current_snapshot_id
            or item.snapshot_id != snapshot_id
        ):
            return None, {
                "code": "ELEMENT_NOT_FOUND",
                "internal_code": "REF_EXPIRED",
                "detail": f"ref={ref} 的 snapshot_id 已过期",
                "suggestion": "请重新 desktop_snapshot 并使用新的 ref",
            }
        return item, None

    def clear(self) -> None:
        self.current_snapshot_id = None
        self.refs = {}
        self.ref_counter = 0
        self.window_handle = None
        self.window_title = None


desktop_ref_store = DesktopRefStore()
