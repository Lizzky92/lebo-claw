from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class BrowserRef:
    ref: str
    snapshot_id: str
    role: str | None
    name: str | None
    text: str | None
    selector: str | None
    source: str
    locator: Any
    visible: bool
    enabled: bool
    editable: bool
    element_type: str | None
    href: str | None
    bounding_box: dict[str, int] | None
    is_password: bool
    interactable: bool

    def preview(self) -> dict[str, Any]:
        return {
            "ref": self.ref,
            "snapshot_id": self.snapshot_id,
            "role": self.role,
            "name": self.name,
            "text": self.text,
            "source": self.source,
            "element_type": self.element_type,
            "visible": self.visible,
            "enabled": self.enabled,
            "editable": self.editable,
            "href": self.href,
            "bounding_box": self.bounding_box,
            "is_password": self.is_password,
            "interactable": self.interactable,
        }


class BrowserRefStore:
    def __init__(self) -> None:
        self.current_snapshot_id: str | None = None
        self.refs: dict[str, BrowserRef] = {}
        self.expired_refs: dict[str, BrowserRef] = {}
        self.snapshot_counter = 0

    def new_snapshot(self) -> str:
        self.snapshot_counter += 1
        self.current_snapshot_id = f"bsnap-{self.snapshot_counter:04d}"
        self.expired_refs.update(self.refs)
        self.refs = {}
        return self.current_snapshot_id

    def add_ref(self, browser_ref: BrowserRef) -> None:
        self.refs[browser_ref.ref] = browser_ref

    def get_ref(self, ref: str, snapshot_id: str) -> tuple[BrowserRef | None, dict[str, str] | None]:
        browser_ref = self.refs.get(ref)
        if browser_ref is None:
            expired_ref = self.expired_refs.get(ref)
            if expired_ref is not None:
                return None, {
                    "code": "REF_EXPIRED",
                    "detail": (
                        f"ref={ref} belongs to snapshot_id={expired_ref.snapshot_id}, "
                        f"requested_snapshot_id={snapshot_id}, current_snapshot_id={self.current_snapshot_id}"
                    ),
                    "suggestion": "请重新执行 browser_snapshot 后再操作新的 ref",
                }
            return None, {
                "code": "REF_NOT_FOUND",
                "detail": f"ref={ref} 不存在于当前 Browser ref_map",
                "suggestion": "请重新执行 browser_snapshot 后再使用新的 ref",
            }

        current_snapshot_id = self.current_snapshot_id
        if (
            not current_snapshot_id
            or snapshot_id != current_snapshot_id
            or browser_ref.snapshot_id != current_snapshot_id
            or browser_ref.snapshot_id != snapshot_id
        ):
            return None, {
                "code": "REF_EXPIRED",
                "detail": (
                    f"ref={ref} belongs to snapshot_id={browser_ref.snapshot_id}, "
                    f"requested_snapshot_id={snapshot_id}, current_snapshot_id={current_snapshot_id}"
                ),
                "suggestion": "请重新执行 browser_snapshot 后再操作新的 ref",
            }

        return browser_ref, None

    def clear(self) -> None:
        self.current_snapshot_id = None
        self.refs = {}
        self.expired_refs = {}


def detect_is_password(element_info: dict[str, Any]) -> bool:
    values = [
        element_info.get("type"),
        element_info.get("name_attr"),
        element_info.get("id"),
        element_info.get("aria_label"),
        element_info.get("placeholder"),
        element_info.get("autocomplete"),
    ]
    normalized = " ".join(str(value or "").lower() for value in values)
    return any(token in normalized for token in ("password", "passwd", "pwd", "密码"))


def build_browser_ref(
    *,
    ref: str,
    snapshot_id: str,
    role: str | None,
    name: str | None,
    text: str | None,
    selector: str | None,
    source: str,
    locator: Any,
    visible: bool,
    enabled: bool,
    editable: bool,
    element_type: str | None,
    is_password: bool,
    href: str | None = None,
    bounding_box: dict[str, int] | None = None,
) -> BrowserRef:
    interactable = bool(visible and enabled and locator is not None)
    return BrowserRef(
        ref=ref,
        snapshot_id=snapshot_id,
        role=role,
        name=name,
        text=text,
        selector=selector,
        source=source,
        locator=locator,
        visible=visible,
        enabled=enabled,
        editable=editable,
        element_type=element_type,
        href=href,
        bounding_box=bounding_box,
        is_password=is_password,
        interactable=interactable,
    )
