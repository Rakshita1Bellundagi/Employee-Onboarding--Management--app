# Copyright (c) 2026, Adithya and contributors
# For license information, please see license.txt

from __future__ import annotations

import hashlib
import json
from typing import Any, Callable

import frappe

KEY_PREFIX = "eo"
TTL_MASTERS = 300
TTL_DASHBOARD = 60
TTL_DRIVE_FOLDER = 3600
TTL_DRIVE_META = 180


def _scope_hash(val: Any) -> str:
	return hashlib.sha256(json.dumps(val, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:16]


def get_json(key: str) -> Any | None:
	try:
		raw = frappe.cache.get_value(key)
		if raw is None:
			return None
		return raw if isinstance(raw, (dict, list)) else json.loads(raw)
	except Exception:
		return None


def set_json(key: str, value: Any, ttl: int) -> None:
	try:
		frappe.cache.set_value(key, json.dumps(value, default=str), expires_in_sec=ttl)
	except Exception:
		pass


def delete_pattern(pattern: str) -> int:
	try:
		full_pattern = f"{KEY_PREFIX}:{pattern}"
		keys = frappe.cache.get_keys(full_pattern)
		if not keys:
			return 0
		frappe.cache.delete_keys(full_pattern)
		remaining = frappe.cache.get_keys(full_pattern)
		if remaining:
			frappe.cache.unlink(*remaining)
		return len(keys)
	except Exception:
		return 0


def get_or_set(key: str, ttl: int, loader: Callable[[], Any]) -> Any:
	cached = get_json(key)
	if cached is not None:
		return cached
	val = loader()
	set_json(key, val, ttl)
	return val


def masters_key(scope: dict) -> str:
	return f"{KEY_PREFIX}:masters:{_scope_hash(scope)}"


def dashboard_key(user: str) -> str:
	return f"{KEY_PREFIX}:dashboard:{_scope_hash(user)}"


def drive_folder_key(parent_id: str, name: str) -> str:
	return f"{KEY_PREFIX}:drive_folder:{_scope_hash(f'{parent_id}|{name.strip().lower()}')}"


def drive_meta_key(file_id: str) -> str:
	return f"{KEY_PREFIX}:drive_meta:{file_id}"


def invalidate_dashboards() -> None:
	delete_pattern("dashboard:*")


def invalidate_masters() -> None:
	delete_pattern("masters:*")


def invalidate_all() -> dict[str, int]:
	return {
		"masters": delete_pattern("masters:*"),
		"dashboard": delete_pattern("dashboard:*"),
		"drive_folder": delete_pattern("drive_folder:*"),
		"drive_meta": delete_pattern("drive_meta:*"),
	}


def on_request_change(doc=None, method=None) -> None:
	invalidate_dashboards()


def on_master_change(doc=None, method=None) -> None:
	invalidate_masters()
	invalidate_dashboards()


def on_settings_change(doc=None, method=None) -> None:
	invalidate_all()
