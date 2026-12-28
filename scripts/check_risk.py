#!/usr/bin/env python3
"""使用本地词典对文案做可复现的风险初筛。"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DICTIONARY = ROOT / "references" / "risk_terms.json"


class RiskCheckError(Exception):
    """风险初筛输入或配置错误。"""


def load_dictionary(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise RiskCheckError(f"词典文件不存在：{path}") from exc
    except json.JSONDecodeError as exc:
        raise RiskCheckError(f"词典 JSON 格式错误：{path}: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("rules"), list):
        raise RiskCheckError("词典顶层必须包含 rules 数组")

    rule_ids = set()
    for index, rule in enumerate(data["rules"], start=1):
        if not isinstance(rule, dict):
            raise RiskCheckError(f"第 {index} 条规则必须是 object")
        missing = [key for key in ("id", "category", "level", "pattern", "suggestion", "source", "reviewed_at") if not rule.get(key)]
        if missing:
            raise RiskCheckError(f"第 {index} 条规则缺少字段：{', '.join(missing)}")
        if rule["level"] not in {"high", "review"}:
            raise RiskCheckError(f"规则 {rule['id']} 的 level 必须是 high 或 review")
        if rule["id"] in rule_ids:
            raise RiskCheckError(f"规则 ID 重复：{rule['id']}")
        rule_ids.add(rule["id"])
        try:
            re.compile(str(rule["pattern"]))
            for field in ("allow_patterns", "review_patterns"):
                patterns = rule.get(field, [])
                if not isinstance(patterns, list) or any(not isinstance(p, str) for p in patterns):
                    raise RiskCheckError(f"{field} 必须是字符串数组")
                for pattern in patterns:
                    re.compile(pattern)
        except re.error as exc:
            raise RiskCheckError(f"规则 {rule['id']} 的正则表达式无效：{exc}") from exc
    return data


def in_context(text, patterns, start, end):
    for pattern in patterns:
        for allowed in re.finditer(str(pattern), text):
            if allowed.start() <= start and end <= allowed.end():
                return True
    return False


def scan_text(text: str, dictionary: dict[str, Any]) -> dict[str, Any]:
    matches = []
    for rule in dictionary["rules"]:
        for match in re.finditer(str(rule["pattern"]), text):
            if in_context(text, rule.get("allow_patterns", []), *match.span()):
                continue
            review = in_context(text, rule.get("review_patterns", []), *match.span())
            matches.append(
                {
                    "rule_id": rule["id"],
                    "category": rule["category"],
                    "level": "review" if review else rule["level"],
                    "matched_text": match.group(0),
                    "start": match.start(),
                    "end": match.end(),
                    "context": text[max(0, match.start() - 16) : min(len(text), match.end() + 16)],
                    "suggestion": "复核否定或警示语境，确认未作正面承诺。" if review else rule["suggestion"],
                    "source": rule["source"],
                    "reviewed_at": rule["reviewed_at"],
                    "needs_context_review": bool(rule.get("needs_context_review", True)),
                }
            )
    matches.sort(key=lambda item: (item["start"], item["end"], item["rule_id"]))
    level_counts = Counter(item["level"] for item in matches)
    return {
        "status": "ok",
        "dictionary": {
            "name": dictionary.get("name"),
            "version": dictionary.get("version"),
            "official": bool(dictionary.get("official", False)),
            "reviewed_at": dictionary.get("reviewed_at"),
        },
        "summary": {
            "match_count": len(matches),
            "high": level_counts.get("high", 0),
            "review": level_counts.get("review", 0),
            "needs_context_review": sum(item["needs_context_review"] for item in matches),
        },
        "matches": matches,
        "notice": "本地词典仅用于风险初筛，不是小红书官方违禁词库；仍需结合语境、事实依据和最新平台规则人工复核，不能保证过审。",
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="使用本地词典进行小红书文案风险初筛")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--text", help="待检查文本")
    source.add_argument("--input", help="待检查 UTF-8 文本文件")
    parser.add_argument("--dictionary", default=str(DEFAULT_DICTIONARY), help="风险词典 JSON 路径")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        dictionary = load_dictionary(Path(args.dictionary).expanduser().resolve())
        if args.input:
            try:
                text = Path(args.input).expanduser().read_text(encoding="utf-8")
            except FileNotFoundError as exc:
                raise RiskCheckError(f"输入文件不存在：{args.input}") from exc
            except UnicodeDecodeError as exc:
                raise RiskCheckError("输入文件必须使用 UTF-8 编码") from exc
        else:
            text = args.text
        if not text.strip():
            raise RiskCheckError("待检查文本不能为空")
        print(json.dumps(scan_text(text, dictionary), ensure_ascii=False, indent=2))
        return 0
    except RiskCheckError as exc:
        print(json.dumps({"status": "error", "message": str(exc)}, ensure_ascii=False, indent=2))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
