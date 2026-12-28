#!/usr/bin/env python3
"""只计算当前输入中的历史对比数据。"""

from __future__ import annotations

import argparse
import json
import math
from collections import Counter
from pathlib import Path
from statistics import median

FILTERS = ("account_id", "content_type", "goal", "traffic_source")
METRICS = ("exposure", "views", "likes", "favorites", "comments", "shares", "follows", "conversions")
RATES = {"views_per_exposure": ("views", "exposure")}
RATES.update({f"{key}_per_view": (key, "views") for key in METRICS[2:]})


def label(value):
    return value.strip() if isinstance(value, str) else ""


def valid_number(value):
    return type(value) in (int, float) and 0 <= value <= 2**53 - 1 and math.isfinite(value)


def calculate_baseline(data):
    if not isinstance(data, dict):
        raise ValueError("输入必须是 JSON 对象")
    samples = data.get("comparisons", [])
    if not isinstance(samples, list):
        raise ValueError("comparisons 必须是数组")
    if not samples:
        return {}
    note = data.get("note")
    if not isinstance(note, dict) or not label(note.get("id")):
        raise ValueError("请提供当前 note.id，以便排除当前笔记")
    filters = {key: label(note.get(key)) for key in FILTERS}
    unknown = {"", "unknown", "未知", "未提供", "不详"}
    missing = [key for key, value in filters.items() if value.lower() in unknown]
    excluded = Counter()
    seen = {label(note.get("id"))}
    metrics = {key: [] for key in METRICS}
    rates = {key: [] for key in RATES}
    count = 0
    for row in samples:
        if not isinstance(row, dict) or not label(row.get("id")):
            excluded["缺少笔记 ID"] += 1
            continue
        uid = label(row["id"])
        if missing or any(label(row.get(k)) != v for k, v in filters.items()):
            excluded["对比条件缺失或不一致"] += 1
            continue
        if uid in seen:
            excluded["当前或重复笔记"] += 1
            continue
        raw = row.get("metrics")
        values = {k: raw[k] for k in METRICS if valid_number(raw.get(k))} if isinstance(raw, dict) else {}
        if not values:
            excluded["无有效指标"] += 1
            continue
        seen.add(uid)
        count += 1
        for key, value in values.items():
            metrics[key].append(value)
        for key, (num, den) in RATES.items():
            if num in values and values.get(den, 0) > 0:
                rates[key].append(values[num] / values[den])

    warnings = [f"{reason}，排除 {n} 篇" for reason, n in excluded.items()]
    if missing:
        warnings.append("当前笔记缺少可比条件 " + "、".join(missing))
    if count < 3:
        warnings.append("有效样本少于 3 篇，仅作弱参考" if count else "没有可比样本")
    if any(0 < len(items) < 3 for items in rates.values()):
        warnings.append("单项比率有效样本不足 3 篇时仅作弱参考")
    result = {
        "filters": filters, "sample_count": count, "warnings": warnings,
        "status": "available" if count >= 3 else "weak" if count else "insufficient",
    }
    for prefix, groups in (("metric", metrics), ("rate", rates)):
        result[f"{prefix}_medians"] = {k: median(v) if v else None for k, v in groups.items()}
        result[f"{prefix}_sample_counts"] = {k: len(v) for k, v in groups.items()}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True)
    args = parser.parse_args()
    try:
        data = json.loads(Path(args.input).read_text(encoding="utf-8"))
        result = {"status": "ok", "baseline": calculate_baseline(data)}
    except (OSError, ValueError) as exc:
        print(json.dumps({"status": "error", "message": str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
