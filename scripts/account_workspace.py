#!/usr/bin/env python3
"""管理用户可见的本地账号资料、笔记、实验和趋势证据。"""

from __future__ import annotations

import argparse
import json
import re
import uuid
import math
import os
import tempfile
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_WORKSPACE = ROOT / "outputs" / "workspace"
SCHEMA_VERSION = "2.1.0"
COLLECTIONS = ("notes", "experiments", "trends")
METRIC_KEYS = ("exposure", "views", "likes", "favorites", "comments", "shares", "follows", "conversions")
FORBIDDEN_KEYS = {
    "api_key",
    "apikey",
    "password",
    "passwd",
    "cookie",
    "cookies",
    "authorization",
    "access_token",
    "refresh_token",
    "private_messages",
    "orders",
}
PROFILE_FIELDS = {"account_name", "positioning", "target_audience", "tone", "taboos", "content_goals"}


class WorkspaceError(Exception):
    """工作区输入或状态错误。"""


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def emit(data: dict[str, Any], exit_code: int = 0) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))
    raise SystemExit(exit_code)


def paths_for(workspace: Path) -> dict[str, Path]:
    return {name: workspace / f"{name}.json" for name in ("profile", *COLLECTIONS)}


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)
    file = tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w", encoding="utf-8")
    temporary = Path(file.name)
    try:
        with file:
            file.write(payload + "\n")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


@contextmanager
def workspace_lock(workspace: Path):
    # 锁覆盖整个读、校验、写回过程，进程退出时操作系统释放锁。
    with (workspace / ".workspace.lock").open("a+b") as handle:
        if os.name == "nt":
            import msvcrt
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise WorkspaceError(f"文件不存在：{path}，请先运行 init") from exc
    except json.JSONDecodeError as exc:
        raise WorkspaceError(f"JSON 格式错误：{path}: {exc}") from exc


def load_collection(workspace: Path, name: str) -> list[dict[str, Any]]:
    data = read_json(paths_for(workspace)[name])
    if not isinstance(data, list) or any(not isinstance(item, dict) for item in data):
        raise WorkspaceError(f"{name}.json 必须是 object 数组")
    ids = [item.get("id") for item in data]
    if any(not isinstance(uid, str) or not uid for uid in ids) or len(set(ids)) != len(ids):
        raise WorkspaceError(f"{name}.json 包含无效或重复 ID，请先检查数据")
    return data


def init_workspace(workspace: Path) -> None:
    workspace.mkdir(parents=True, exist_ok=True)
    paths = paths_for(workspace)
    if not paths["profile"].exists():
        write_json(paths["profile"], {"schema_version": SCHEMA_VERSION, "created_at": now_iso()})
    for name in COLLECTIONS:
        if not paths[name].exists():
            write_json(paths[name], [])


def require_workspace(workspace: Path) -> None:
    if not workspace.is_dir() or any(not path.exists() for path in paths_for(workspace).values()):
        raise WorkspaceError(f"工作区尚未初始化：{workspace}，请先运行 init")


def reject_forbidden_keys(value: Any, path: str = "input") -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            normalized = str(key).strip().lower()
            if normalized in FORBIDDEN_KEYS:
                raise WorkspaceError(f"禁止在工作区保存敏感字段：{path}.{key}")
            reject_forbidden_keys(item, f"{path}.{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            reject_forbidden_keys(item, f"{path}[{index}]")


def read_input(path_value: str) -> dict[str, Any]:
    path = Path(path_value).expanduser().resolve()
    data = read_json(path)
    if not isinstance(data, dict):
        raise WorkspaceError("输入 JSON 顶层必须是 object")
    reject_forbidden_keys(data)
    return data


def record_id(data: dict[str, Any], prefix: str) -> str:
    if "id" not in data:
        return f"{prefix}-{uuid.uuid4().hex}"
    value = data["id"]
    if not isinstance(value, str) or not re.fullmatch(r"[\w.-]+", value) or not value.strip("-._"):
        raise WorkspaceError("ID 只允许文字、数字、点、短横线和下划线，且须含文字或数字")
    return value


def validate_fields(data, required=(), optional=(), arrays=()):
    for field in (*required, *optional):
        value = data.get(field, "")
        if not isinstance(value, str) or (field in required and not value.strip()):
            raise WorkspaceError(f"{field} 必须是字符串，必填字段不能为空")
    for field in arrays:
        value = data.get(field, [])
        if not isinstance(value, list) or any(not isinstance(x, str) or not x.strip() for x in value):
            raise WorkspaceError(f"{field} 必须为非空字符串组成的数组")


def store_item(collection, item, update):
    for index, current in enumerate(collection):
        if current.get("id") == item["id"]:
            if not update:
                raise WorkspaceError("ID 已存在，确认替换整条记录时请加 --update")
            collection[index] = item
            return "updated"
    if update:
        raise WorkspaceError("更新的 ID 不存在")
    collection.append(item)
    return "created"


def normalize_profile(data: dict[str, Any], workspace: Path) -> dict[str, Any]:
    unknown = sorted(set(data) - PROFILE_FIELDS)
    if unknown:
        raise WorkspaceError(f"账号资料包含不支持的字段：{', '.join(unknown)}")
    current = read_json(paths_for(workspace)["profile"])
    if not isinstance(current, dict):
        raise WorkspaceError("profile.json 必须是 object")
    for key, value in data.items():
        if key in ("taboos", "content_goals", "target_audience") and isinstance(value, list):
            validate_fields(data, arrays=[key])
        else:
            validate_fields(data, optional=[key])
    current.update(data)
    current["schema_version"] = SCHEMA_VERSION
    current["updated_at"] = now_iso()
    return current


def normalize_metrics(value: Any) -> dict[str, float | int | None]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise WorkspaceError("metrics 必须是 object")
    unknown = set(value) - set(METRIC_KEYS)
    if unknown:
        raise WorkspaceError("不支持的指标：" + ", ".join(sorted(unknown)))
    metrics: dict[str, float | int | None] = {}
    for key in METRIC_KEYS:
        raw = value.get(key)
        if raw is None or raw == "":
            continue
        if isinstance(raw, bool) or not isinstance(raw, (int, float)) or raw < 0 or not math.isfinite(raw):
            raise WorkspaceError(f"metrics.{key} 必须是非负数字或空值")
        metrics[key] = raw
    return metrics


def normalize_note(data: dict[str, Any]) -> dict[str, Any]:
    validate_fields(data, ("title", "content_type", "goal"), ("body", "link", "published_at", "traffic_source"), ("tags",))
    if data.get("published_at"):
        parse_datetime(data["published_at"], "published_at")
    source = data.get("source", {"type": "paste"})
    if isinstance(source, str):
        source = {"type": source}
    if not isinstance(source, dict) or source.get("type") not in ("screenshot", "paste", "link", "authorized_api"):
        raise WorkspaceError("source.type 必须是 screenshot、paste、link 或 authorized_api")
    return {
        "id": record_id(data, "note"),
        "title": str(data["title"]).strip(),
        "body": str(data.get("body") or ""),
        "link": str(data.get("link") or ""),
        "tags": [str(item) for item in data.get("tags", [])],
        "content_type": str(data["content_type"]).strip(),
        "goal": str(data["goal"]).strip(),
        "published_at": str(data.get("published_at") or ""),
        "traffic_source": str(data.get("traffic_source") or "unknown"),
        "metrics": normalize_metrics(data.get("metrics")),
        "source": source,
        "updated_at": now_iso(),
    }


def normalize_experiment(data: dict[str, Any]) -> dict[str, Any]:
    validate_fields(data, ("hypothesis", "variable", "success_metric"), ("note_id", "baseline_note_id", "status"))
    status = str(data.get("status") or "planned")
    if status not in {"planned", "running", "completed"}:
        raise WorkspaceError("实验 status 必须是 planned、running 或 completed")
    return {
        "id": record_id(data, "experiment"),
        "note_id": str(data.get("note_id") or ""),
        "baseline_note_id": str(data.get("baseline_note_id") or ""),
        "hypothesis": str(data["hypothesis"]).strip(),
        "variable": str(data["variable"]).strip(),
        "success_metric": str(data["success_metric"]).strip(),
        "status": status,
        "result": data.get("result"),
        "updated_at": now_iso(),
    }


def parse_datetime(value: Any, field: str) -> datetime:
    if not isinstance(value, str):
        raise WorkspaceError(f"{field} 必须是 ISO 8601 字符串")
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError as exc:
        raise WorkspaceError(f"{field} 必须是 ISO 8601 日期时间") from exc
    return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed


TREND_DAYS = {"realtime": 1, "meme": 7, "industry": 30}


def expiry(data):
    fetched = parse_datetime(data["fetched_at"], "fetched_at")
    kind = data.get("trend_type", "meme")
    if kind not in (*TREND_DAYS, "event"):
        raise WorkspaceError("trend_type 必须是 realtime、meme、industry 或 event")
    if data.get("valid_until"):
        end = parse_datetime(data["valid_until"], "valid_until")
        if end <= fetched:
            raise WorkspaceError("valid_until 必须晚于 fetched_at")
        return end
    if kind == "event":
        raise WorkspaceError("活动须提供 valid_until 结束时间")
    return fetched + timedelta(days=TREND_DAYS[kind])


def normalize_trend(data: dict[str, Any]) -> dict[str, Any]:
    validate_fields(data, ("query", "source_title", "url", "fetched_at"),
                    ("source_published_at", "valid_until", "trend_type", "summary", "adoption_note"),
                    ("topics", "terms"))
    parsed_url = urlparse(str(data["url"]))
    if parsed_url.scheme not in {"http", "https"} or not parsed_url.netloc:
        raise WorkspaceError("趋势来源 url 必须是完整的 http 或 https URL")
    parse_datetime(data["fetched_at"], "fetched_at")
    if data.get("source_published_at"):
        parse_datetime(data["source_published_at"], "source_published_at")

    return {
        "id": record_id(data, "trend"),
        "query": str(data["query"]).strip(),
        "source_title": str(data["source_title"]).strip(),
        "url": str(data["url"]),
        "fetched_at": str(data["fetched_at"]),
        "source_published_at": str(data.get("source_published_at") or ""),
        "topics": [str(item) for item in data.get("topics", [])],
        "terms": [str(item) for item in data.get("terms", [])],
        "valid_until": expiry(data).isoformat(),
        "trend_type": data.get("trend_type", "meme"),
        "summary": str(data.get("summary") or ""),
        "adoption_note": str(data.get("adoption_note") or ""),
    }


def trend_with_expiry(item: dict[str, Any], as_of: datetime) -> dict[str, Any]:
    result = dict(item)
    end = expiry(item)
    result["valid_until"] = end.isoformat()
    result["expired"] = end <= as_of
    return result


def resolve_workspace(value: str) -> Path:
    return Path(value).expanduser().resolve()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="管理本地小红书创作工作区")
    parser.add_argument("--workspace", default=str(DEFAULT_WORKSPACE), help="工作区目录，默认 outputs/workspace")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("init", help="初始化工作区")
    for name in ("profile-set", "note-import", "experiment-add", "trend-add"):
        subparser = subparsers.add_parser(name)
        if name != "profile-set":
            subparser.add_argument("--update", action="store_true", help="按已有 ID 替换整条记录")
        subparser.add_argument("--input", required=True, help="输入 JSON 文件")
    show = subparsers.add_parser("show", help="查看本地数据")
    show.add_argument("--kind", choices=("profile", *COLLECTIONS), required=True)
    trends = subparsers.add_parser("trend-list", help="查询趋势证据")
    trends.add_argument("--topic")
    trends.add_argument("--include-expired", action="store_true")
    trends.add_argument("--as-of", help="用于判断过期时间的 ISO 8601 日期时间")
    delete = subparsers.add_parser("delete", help="显式删除一条本地记录")
    delete.add_argument("--kind", choices=("profile", *COLLECTIONS), required=True)
    delete.add_argument("--id", help="记录 ID；删除 profile 时无需提供")
    delete.add_argument("--yes", action="store_true", help="确认删除")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    workspace = resolve_workspace(args.workspace)
    try:
        if args.command == "init":
            workspace.mkdir(parents=True, exist_ok=True)
        else:
            require_workspace(workspace)
        with workspace_lock(workspace):
            execute(args, workspace)
    except (WorkspaceError, OSError, ValueError, OverflowError, KeyError, TypeError) as exc:
        emit({"status": "error", "message": str(exc)}, exit_code=2)


def execute(args, workspace):
    if args.command == "init":
        init_workspace(workspace)
        emit({"status": "ok", "command": "init", "workspace": str(workspace), "files": {key: str(value) for key, value in paths_for(workspace).items()}})
    require_workspace(workspace)
    paths = paths_for(workspace)

    if args.command == "profile-set":
        profile = normalize_profile(read_input(args.input), workspace)
        write_json(paths["profile"], profile)
        emit({"status": "ok", "command": args.command, "path": str(paths["profile"]), "profile": profile})

    if args.command in {"note-import", "experiment-add", "trend-add"}:
        collection_name = {"note-import": "notes", "experiment-add": "experiments", "trend-add": "trends"}[args.command]
        normalizer = {"note-import": normalize_note, "experiment-add": normalize_experiment, "trend-add": normalize_trend}[args.command]
        collection = load_collection(workspace, collection_name)
        item = normalizer(read_input(args.input))
        if collection_name == "experiments":
            ids = {note["id"] for note in load_collection(workspace, "notes")}
            for key in ("note_id", "baseline_note_id"):
                if item[key] and item[key] not in ids:
                    raise WorkspaceError(f"{key} 引用的笔记不存在")
        action = store_item(collection, item, args.update)
        write_json(paths[collection_name], collection)
        emit({"status": "ok", "command": args.command, "action": action, "path": str(paths[collection_name]), "item": item})

    if args.command == "show":
        data = read_json(paths[args.kind])
        emit({"status": "ok", "command": "show", "kind": args.kind, "path": str(paths[args.kind]), "data": data})

    if args.command == "trend-list":
        as_of = parse_datetime(args.as_of, "as_of") if args.as_of else datetime.now(timezone.utc)
        items = [trend_with_expiry(item, as_of) for item in load_collection(workspace, "trends")]
        if args.topic:
            items = [item for item in items if args.topic in item.get("topics", [])]
        if not args.include_expired:
            items = [item for item in items if not item["expired"]]
        items.sort(key=lambda item: parse_datetime(item["fetched_at"], "fetched_at"), reverse=True)
        emit({"status": "ok", "command": "trend-list", "count": len(items), "items": items})

    if args.command == "delete":
        if not args.yes:
            raise WorkspaceError("删除需要显式添加 --yes")
        if args.kind == "profile":
            write_json(paths["profile"], {"schema_version": SCHEMA_VERSION, "deleted_at": now_iso()})
            emit({"status": "ok", "command": "delete", "kind": "profile", "path": str(paths["profile"])})
        if not args.id:
            raise WorkspaceError("删除记录需要 --id")
        collection = load_collection(workspace, args.kind)
        if args.kind == "notes":
            for experiment in load_collection(workspace, "experiments"):
                if args.id in (experiment.get("note_id"), experiment.get("baseline_note_id")):
                    raise WorkspaceError("笔记仍被实验引用，请先解除关联")
        remaining = [item for item in collection if item.get("id") != args.id]
        if len(remaining) == len(collection):
            raise WorkspaceError(f"记录不存在：{args.id}")
        write_json(paths[args.kind], remaining)
        emit({"status": "ok", "command": "delete", "kind": args.kind, "id": args.id, "path": str(paths[args.kind])})

    raise WorkspaceError(f"未知命令：{args.command}")


if __name__ == "__main__":
    main()
