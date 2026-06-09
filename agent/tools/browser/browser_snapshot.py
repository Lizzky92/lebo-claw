from __future__ import annotations

import json
from typing import Any

from tools.browser.browser_refs import build_browser_ref, detect_is_password
from tools.browser.browser_security import current_url_error
from tools.browser.browser_session import BrowserSession
from tools.tool_result import ToolResult


INTERACTIVE_SELECTORS = [
    "input",
    "textarea",
    "button",
    "a[href]",
    "[role='button']",
    "[role='searchbox']",
    "[role='textbox']",
    "[contenteditable='true']",
]

SEMANTIC_ROLES = {"searchbox", "textbox", "button", "link", "combobox", "menuitem"}
MAX_REFS_PREVIEW = 80


async def take_browser_snapshot(session: BrowserSession) -> ToolResult:
    try:
        await session.ensure_started()
        page = session.page
        if page is None or page.is_closed():
            return ToolResult(
                status="failed",
                message="浏览器页面已关闭",
                error={
                    "code": "BROWSER_PAGE_CLOSED",
                    "detail": "page is closed",
                    "suggestion": "请重新执行 browser_open 启动受控浏览器页面",
                },
            )

        url_error = current_url_error(page.url)
        if url_error:
            print(f"[browser] DOMAIN_NOT_ALLOWED {url_error['detail']}")
            return ToolResult(
                status="failed",
                message="当前页面不在浏览器白名单内",
                error=url_error,
                data={"url": page.url, "title": await _safe_title(page)},
            )

        snapshot_id = session.ref_store.new_snapshot()
        acc_nodes = await _collect_accessibility_nodes(page)
        dom_candidates = await _collect_dom_candidates(page)
        refs_preview = _build_refs(session, snapshot_id, acc_nodes, dom_candidates)
        title = await _safe_title(page)
        data = {
            "url": page.url,
            "title": title,
            "snapshot_id": snapshot_id,
            "ref_count": len(session.ref_store.refs),
            "refs_preview": refs_preview[:MAX_REFS_PREVIEW],
        }
        print(
            f"[browser] browser_snapshot snapshot_id={snapshot_id} "
            f"ref_count={len(session.ref_store.refs)}"
        )
        return ToolResult(status="success", message="页面快照已获取", data=data)
    except Exception as exc:
        return ToolResult(
            status="error",
            message="浏览器页面快照失败",
            error={
                "code": "BROWSER_SNAPSHOT_FAILED",
                "detail": repr(exc),
                "suggestion": "请检查 Playwright Chromium 是否已安装并重新执行 browser_open",
            },
        )


async def _safe_title(page: Any) -> str:
    try:
        return await page.title()
    except Exception:
        return ""


async def _collect_accessibility_nodes(page: Any) -> list[dict[str, Any]]:
    try:
        acc_tree = await page.accessibility.snapshot()
    except Exception as exc:
        print(f"[browser] accessibility_snapshot_failed: {exc}")
        return []

    nodes: list[dict[str, Any]] = []

    def walk(node: dict[str, Any] | None) -> None:
        if not node:
            return
        role = node.get("role")
        name = node.get("name")
        value = node.get("value")
        if role in SEMANTIC_ROLES or name or value:
            nodes.append(
                {
                    "role": role,
                    "name": str(name or "")[:120],
                    "text": str(value or "")[:120],
                }
            )
        for child in node.get("children") or []:
            walk(child)

    walk(acc_tree)
    return nodes


async def _collect_dom_candidates(page: Any) -> list[dict[str, Any]]:
    by_fingerprint: dict[str, dict[str, Any]] = {}
    duplicate_count = 0

    for selector in INTERACTIVE_SELECTORS:
        try:
            count = await page.locator(selector).count()
        except Exception as exc:
            print(f"[browser] dom_query_failed selector={selector}: {exc}")
            continue

        for index in range(min(count, 120)):
            locator = page.locator(selector).nth(index)
            try:
                info = await locator.evaluate(
                    """el => {
                        const rect = el.getBoundingClientRect();
                        const style = window.getComputedStyle(el);
                        const tag = (el.tagName || "").toLowerCase();
                        const type = el.getAttribute("type") || "";
                        const text = (el.innerText || el.value || "").slice(0, 120);
                        const visible = !!(rect.width && rect.height) &&
                            style.visibility !== "hidden" &&
                            style.display !== "none";
                        const disabled = !!el.disabled || el.getAttribute("aria-disabled") === "true";
                        const editable = tag === "textarea" ||
                            el.isContentEditable ||
                            (tag === "input" && !["button", "checkbox", "radio", "submit", "reset", "hidden"].includes(type));
                        const role = el.getAttribute("role") ||
                            (tag === "input" && type === "search" ? "searchbox" : "") ||
                            (tag === "input" || tag === "textarea" ? "textbox" : "") ||
                            (tag === "button" ? "button" : "") ||
                            (tag === "a" ? "link" : "");
                        const name = el.getAttribute("aria-label") ||
                            el.getAttribute("placeholder") ||
                            el.getAttribute("title") ||
                            text ||
                            el.getAttribute("name") ||
                            "";
                        const fingerprint = JSON.stringify({
                            tag: el.tagName || "",
                            type,
                            id: el.id || "",
                            name: el.getAttribute("name") || "",
                            placeholder: el.getAttribute("placeholder") || "",
                            ariaLabel: el.getAttribute("aria-label") || "",
                            role: el.getAttribute("role") || "",
                            href: el.getAttribute("href") || "",
                            text: (el.innerText || el.value || "").slice(0, 80),
                            rect: {
                                x: Math.round(rect.x),
                                y: Math.round(rect.y),
                                width: Math.round(rect.width),
                                height: Math.round(rect.height)
                            }
                        });
                        return {
                            tag,
                            type,
                            id: el.id || "",
                            name_attr: el.getAttribute("name") || "",
                            placeholder: el.getAttribute("placeholder") || "",
                            aria_label: el.getAttribute("aria-label") || "",
                            autocomplete: el.getAttribute("autocomplete") || "",
                            role,
                            name,
                            text,
                            visible,
                            enabled: !disabled,
                            editable,
                            href: el.getAttribute("href") || "",
                            bounding_box: {
                                x: Math.round(rect.x),
                                y: Math.round(rect.y),
                                w: Math.round(rect.width),
                                h: Math.round(rect.height)
                            },
                            fingerprint
                        };
                    }"""
                )
            except Exception as exc:
                print(f"[browser] dom_candidate_eval_failed selector={selector} index={index}: {exc}")
                continue

            fingerprint = info.get("fingerprint")
            if not fingerprint:
                try:
                    fingerprint = json.dumps(info, ensure_ascii=False, sort_keys=True)
                except Exception:
                    fingerprint = f"{selector}:{index}"

            if fingerprint in by_fingerprint:
                duplicate_count += 1
                continue

            by_fingerprint[fingerprint] = {
                **info,
                "selector": selector,
                "locator": locator,
                "fingerprint": fingerprint,
            }

    print(f"[browser] browser_ref_dedup merged_count={duplicate_count}")
    return list(by_fingerprint.values())


def _build_refs(
    session: BrowserSession,
    snapshot_id: str,
    acc_nodes: list[dict[str, Any]],
    dom_candidates: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    refs_preview: list[dict[str, Any]] = []
    used_acc_indexes: set[int] = set()

    def next_ref() -> str:
        return f"bref_{len(session.ref_store.refs) + 1:03d}"

    for candidate in dom_candidates:
        acc_index = _find_accessibility_match(candidate, acc_nodes, used_acc_indexes)
        source = "dom"
        role = candidate.get("role") or None
        name = candidate.get("name") or None
        text = candidate.get("text") or None
        if acc_index is not None:
            source = "merged"
            used_acc_indexes.add(acc_index)
            acc_node = acc_nodes[acc_index]
            role = acc_node.get("role") or role
            name = acc_node.get("name") or name
            text = acc_node.get("text") or text

        browser_ref = build_browser_ref(
            ref=next_ref(),
            snapshot_id=snapshot_id,
            role=role,
            name=name,
            text=text,
            selector=candidate.get("selector"),
            source=source,
            locator=candidate.get("locator"),
            visible=bool(candidate.get("visible")),
            enabled=bool(candidate.get("enabled")),
            editable=bool(candidate.get("editable")),
            element_type=candidate.get("tag"),
            is_password=detect_is_password(candidate),
            href=candidate.get("href"),
            bounding_box=candidate.get("bounding_box"),
        )
        session.ref_store.add_ref(browser_ref)
        refs_preview.append(browser_ref.preview())
        print(
            f"[browser] browser_ref_created ref={browser_ref.ref} "
            f"role={browser_ref.role} name={browser_ref.name} source={browser_ref.source}"
        )

    for index, acc_node in enumerate(acc_nodes):
        if index in used_acc_indexes or acc_node.get("role") not in SEMANTIC_ROLES:
            continue
        browser_ref = build_browser_ref(
            ref=next_ref(),
            snapshot_id=snapshot_id,
            role=acc_node.get("role"),
            name=acc_node.get("name"),
            text=acc_node.get("text"),
            selector=None,
            source="accessibility",
            locator=None,
            visible=True,
            enabled=True,
            editable=acc_node.get("role") in {"searchbox", "textbox"},
            element_type=None,
            is_password=False,
            href=None,
            bounding_box=None,
        )
        session.ref_store.add_ref(browser_ref)
        refs_preview.append(browser_ref.preview())

    return refs_preview


def _find_accessibility_match(
    candidate: dict[str, Any],
    acc_nodes: list[dict[str, Any]],
    used_acc_indexes: set[int],
) -> int | None:
    candidate_role = _normalize(candidate.get("role"))
    candidate_name = _normalize(candidate.get("name"))
    candidate_text = _normalize(candidate.get("text"))

    for index, node in enumerate(acc_nodes):
        if index in used_acc_indexes:
            continue
        node_role = _normalize(node.get("role"))
        node_name = _normalize(node.get("name"))
        node_text = _normalize(node.get("text"))

        role_matches = candidate_role and node_role and candidate_role == node_role
        name_matches = (
            candidate_name
            and node_name
            and (candidate_name == node_name or candidate_name in node_name or node_name in candidate_name)
        )
        text_matches = candidate_text and node_text and candidate_text == node_text
        if role_matches and (name_matches or text_matches):
            return index

    return None


def _normalize(value: Any) -> str:
    return str(value or "").strip().lower()
