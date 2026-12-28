import base64
import io
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import importlib.util
import json
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def load_script(name):
    path = ROOT / "scripts" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class RiskCheckTest(unittest.TestCase):
    def setUp(self):
        self.module = load_script("check_risk")
        self.dictionary = self.module.load_dictionary(ROOT / "references" / "risk_terms.json")

    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, "scripts/check_risk.py", *args],
            cwd=ROOT,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )

    def test_scan_reports_rule_evidence_and_positions(self):
        text = "这款神器稳赚，100%有效，联系电话13800138000。"
        result = self.module.scan_text(text, self.dictionary)
        rule_ids = {item["rule_id"] for item in result["matches"]}
        self.assertIn("marketing-miracle", rule_ids)
        self.assertIn("finance-guarantee", rule_ids)
        self.assertIn("ad-absolute-percent", rule_ids)
        self.assertIn("privacy-mobile-cn", rule_ids)
        self.assertFalse(result["dictionary"]["official"])
        for item in result["matches"]:
            self.assertEqual(text[item["start"] : item["end"]], item["matched_text"])
            self.assertTrue(item["needs_context_review"])

    def test_scan_honors_context_allow_patterns(self):
        result = self.module.scan_text("第一时间说明：产品不保本，并非无风险。", self.dictionary)
        self.assertEqual(result["matches"], [])

    def test_advice_disclaimers_and_promises(self):
        cases = [
            ("主体最好一眼能识别，最好先确认尺寸。", []),
            ("全网最好用的产品", ["review"]),
            ("保证收益", ["high"]),
            ("不保证收益，但保证收益", ["review", "high"]),
            ("使用后立即见效", ["high"]),
            ("不要相信立即见效的宣传", ["review"]),
        ]
        for text, levels in cases:
            with self.subTest(text=text):
                hits = self.module.scan_text(text, self.dictionary)["matches"]
                self.assertEqual([hit["level"] for hit in hits], levels)

    def test_missing_dictionary_is_not_a_clean_scan(self):
        result = self.run_cli("--text", "普通文本", "--dictionary", "missing-file.json")
        self.assertEqual(result.returncode, 2)
        self.assertNotIn("summary", json.loads(result.stdout))

    def test_cli_reads_text_file(self):
        with tempfile.NamedTemporaryFile("w", suffix=".txt", encoding="utf-8", delete=False) as handle:
            handle.write("这是一条普通的使用记录。")
            path = Path(handle.name)
        self.addCleanup(lambda: path.unlink(missing_ok=True))
        result = self.run_cli("--input", str(path))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["summary"]["match_count"], 0)

    def test_cli_rejects_empty_text(self):
        result = self.run_cli("--text", "  ")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stdout)["status"], "error")

    def test_invalid_dictionary_is_reported(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", encoding="utf-8", delete=False) as handle:
            json.dump({"rules": [{"id": "bad"}]}, handle)
            path = Path(handle.name)
        self.addCleanup(lambda: path.unlink(missing_ok=True))
        with self.assertRaises(self.module.RiskCheckError):
            self.module.load_dictionary(path)


class MockImageProviderHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def do_GET(self):
        if self.path == "/cover.png":
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.end_headers()
            self.wfile.write(self.server.image_bytes)
        else:
            self.send_error(404)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        request = json.loads(self.rfile.read(length).decode("utf-8"))
        if "触发错误" in request["prompt"]:
            body = json.dumps({"error": "bad super-secret-key"}).encode("utf-8")
            self.send_response(400)
        else:
            if "URL响应" in request["prompt"]:
                item = {"url": self.server.base_url + "/cover.png"}
            else:
                item = {"b64_json": base64.b64encode(self.server.image_bytes).decode("ascii")}
            data = [item]
            if "混合" in request["prompt"]:
                data.append({"b64_json": base64.b64encode(self.server.bad_png).decode("ascii")})
            body = json.dumps({"data": data}).encode("utf-8")
            self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class ImageGenerationTest(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), MockImageProviderHandler)
        self.server.image_bytes = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAIAAAACCAIAAAD91JpzAAAAEElEQVR4nGP8zwACTGCSAQANHQEDgslx/wAAAABJRU5ErkJggg==")
        self.server.bad_png = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/p9sAAAAASUVORK5CYII="
        )
        self.server.base_url = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempdir.cleanup)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.thread.join, 2)
        self.addCleanup(self.server.shutdown)

    def write_json(self, name, payload):
        path = Path(self.tempdir.name) / name
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        return path

    def run_generation(self, prompts, api_key="super-secret-key"):
        config = self.write_json(
            "config.json",
            {
                "base_url": self.server.base_url + "/v1",
                "api_key": api_key,
                "model": "mock-image-model",
                "response_format": "b64_json",
            },
        )
        prompt_path = self.write_json("prompts.json", {"prompts": prompts})
        output_dir = Path(self.tempdir.name) / "images"
        result = subprocess.run(
            [
                sys.executable,
                "scripts/generate_images.py",
                "--prompts",
                str(prompt_path),
                "--config",
                str(config),
                "--output-dir",
                str(output_dir),
            ],
            cwd=ROOT,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        return result, output_dir

    def test_base64_and_url_responses_are_saved_as_images(self):
        result, output_dir = self.run_generation(["base64 响应", "URL响应"])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["count"], 2)
        saved_files = [Path(item["saved_files"][0]) for item in payload["results"]]
        for path in saved_files:
            self.assertTrue(path.is_file(), path)
            self.assertEqual(path.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(len(list(output_dir.glob("*.png"))), 2)

    def test_partial_batch_preserves_successes_and_reports_exact_failures(self):
        result, output = self.run_generation(["混合", "触发错误", "URL响应"])
        data = json.loads(result.stdout)
        self.assertEqual(data["status"], "partial")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(len(list(output.glob("*.png"))), 2)
        self.assertEqual([x["id"] for x in data["failures"]], ["image-01", "image-02"])
        self.assertEqual(data["failures"][0]["index"], 2)
        self.assertNotIn("super-secret-key", result.stdout)

    def test_image_formats_dimensions_and_truncation(self):
        from PIL import Image
        images = load_script("generate_images")
        for fmt, ext in (("PNG", ".png"), ("JPEG", ".jpg"), ("WEBP", ".webp"), ("GIF", ".gif")):
            buf = io.BytesIO()
            Image.new("RGB", (3, 2)).save(buf, format=fmt)
            self.assertEqual(images.image_extension(buf.getvalue()), ext)
        for bad in (self.server.bad_png, self.server.image_bytes[:8], self.server.image_bytes[:-1]):
            with self.assertRaises(images.ConfigError):
                images.image_extension(bad)
        for field, limit in (("MAX_SIDE", 1), ("MAX_PIXELS", 3)):
            with patch.object(images, field, limit), self.assertRaises(images.ConfigError):
                images.image_extension(self.server.image_bytes)

    def test_response_size_is_bounded_before_decoding(self):
        images = load_script("generate_images")
        with patch.object(images, "MAX_RESPONSE_BYTES", 12), self.assertRaises(images.ConfigError):
            images.post_json(self.server.base_url, "mock", {"prompt": "大图"}, 5)
        with patch.object(images, "MAX_IMAGE_BYTES", 4), self.assertRaises(images.ConfigError):
            images.save_image(ROOT, "test", 1, {"b64_json": "A" * 100}, 5, "")

    def test_provider_error_redacts_api_key(self):
        result, _output_dir = self.run_generation(["触发错误"])
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("super-secret-key", result.stdout + result.stderr)
        self.assertIn("[REDACTED]", result.stdout)


class AccountWorkspaceTest(unittest.TestCase):
    def setUp(self):
        self.module = load_script("account_workspace")
        self.tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempdir.cleanup)
        self.workspace = Path(self.tempdir.name) / "workspace"
        self.module.init_workspace(self.workspace)

    def write_json(self, name, payload):
        path = Path(self.tempdir.name) / name
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        return path

    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, "scripts/account_workspace.py", "--workspace", str(self.workspace), *args],
            cwd=ROOT,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )

    def test_profile_note_and_experiment_are_persistent(self):
        profile_path = self.write_json("profile.json", {"positioning": "AI 办公", "tone": "真实分享"})
        result = self.run_cli("profile-set", "--input", str(profile_path))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        note_path = self.write_json("note.json", {"id": "note-a", "title": "会议纪要", "content_type": "教程", "goal": "收藏"})
        result = self.run_cli("note-import", "--input", str(note_path))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        experiment_path = self.write_json(
            "experiment.json",
            {"id": "exp-a", "note_id": "note-a", "hypothesis": "清单封面提升收藏", "variable": "cover_text", "success_metric": "favorites_per_view"},
        )
        result = self.run_cli("experiment-add", "--input", str(experiment_path))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        notes = json.loads((self.workspace / "notes.json").read_text(encoding="utf-8"))
        experiments = json.loads((self.workspace / "experiments.json").read_text(encoding="utf-8"))
        self.assertEqual(notes[0]["id"], "note-a")
        self.assertEqual(experiments[0]["status"], "planned")
        self.assertEqual(experiments[0]["result"], None)

    def test_workspace_does_not_offer_historical_baseline(self):
        self.assertFalse(hasattr(self.module, "build_baseline"))
        result = self.run_cli("summary", "--note-id", "note-a")
        self.assertNotEqual(result.returncode, 0)

    def test_trend_cache_filters_expired_items_and_topics(self):
        current = self.module.normalize_trend(
            {
                "id": "current",
                "query": "AI 办公 热词",
                "source_title": "公开趋势资料",
                "url": "https://example.com/current",
                "fetched_at": "2026-12-01T00:00:00Z",
                "valid_until": "2027-01-01T00:00:00Z",
                "topics": ["AI"],
            }
        )
        expired = self.module.normalize_trend(
            {
                "id": "expired",
                "query": "旧热词",
                "source_title": "旧资料",
                "url": "https://example.com/old",
                "fetched_at": "2025-01-01T00:00:00Z",
                "valid_until": "2025-02-01T00:00:00Z",
                "topics": ["AI"],
            }
        )
        as_of = self.module.parse_datetime("2026-12-28T00:00:00Z", "as_of")
        items = [self.module.trend_with_expiry(item, as_of) for item in (current, expired)]
        active = [item for item in items if not item["expired"]]
        self.assertEqual([item["id"] for item in active], ["current"])
        self.assertTrue(items[1]["expired"])

    def test_delete_requires_confirmation(self):
        path = self.write_json("note.json", {"id": "note-a", "title": "标题", "content_type": "教程", "goal": "收藏"})
        self.assertEqual(self.run_cli("note-import", "--input", str(path)).returncode, 0)
        rejected = self.run_cli("delete", "--kind", "notes", "--id", "note-a")
        self.assertEqual(rejected.returncode, 2)
        deleted = self.run_cli("delete", "--kind", "notes", "--id", "note-a", "--yes")
        self.assertEqual(deleted.returncode, 0, deleted.stdout + deleted.stderr)
        self.assertEqual(json.loads((self.workspace / "notes.json").read_text(encoding="utf-8")), [])

    def test_concurrent_creates_and_explicit_updates(self):
        ids = ["笔记-01", "草稿-01", "笔记", "记录四", "记录五", "记录六"]
        paths = [self.write_json(str(i), dict(id=uid, title=uid, content_type="教程", goal="收藏"))
                 for i, uid in enumerate(ids)]
        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(lambda p: self.run_cli("note-import", "--input", str(p)), paths))
        self.assertTrue(all(r.returncode == 0 for r in results))
        self.assertEqual(self.run_cli("note-import", "--input", str(paths[0])).returncode, 2)
        update = self.write_json("change", dict(id=ids[0], title="新标题", content_type="教程", goal="收藏"))
        self.assertEqual(self.run_cli("note-import", "--input", str(update), "--update").returncode, 0)
        rows = json.loads(self.run_cli("show", "--kind", "notes").stdout)["data"]
        self.assertEqual(sorted(x["id"] for x in rows), sorted(ids))
        self.assertEqual(next(x["title"] for x in rows if x["id"] == ids[0]), "新标题")

    def test_invalid_note_fields_and_references(self):
        base = dict(title="标题", content_type="教程", goal="收藏")
        for bad in [dict(id=""), dict(id=None), dict(id="a b"), dict(tags="标签"), dict(tags=[1]),
                    dict(published_at="昨天"), dict(metrics={"likes": float("nan")}), dict(title={})]:
            with self.subTest(bad=bad), self.assertRaises(self.module.WorkspaceError):
                self.module.normalize_note({**base, **bad})
        note = self.write_json("n", dict(base, id="笔记"))
        exp = self.write_json("e", dict(note_id="笔记", hypothesis="假设", variable="封面", success_metric="收藏"))
        self.assertEqual(self.run_cli("experiment-add", "--input", str(exp)).returncode, 2)
        self.assertEqual(self.run_cli("note-import", "--input", str(note), "--update").returncode, 2)
        self.assertEqual(self.run_cli("note-import", "--input", str(note)).returncode, 0)
        self.assertEqual(self.run_cli("experiment-add", "--input", str(exp)).returncode, 0)
        self.assertEqual(self.run_cli("delete", "--kind", "notes", "--id", "笔记", "--yes").returncode, 2)

    def test_expiration_for_legacy_records_and_timezone_order(self):
        w = self.module
        base = dict(query="关键词", source_title="标题", url="https://example.org", fetched_at="2026-01-01T00:00:00Z")
        for kind, days in (("realtime", 1), ("meme", 7), ("industry", 30)):
            item = w.normalize_trend(dict(base, trend_type=kind))
            self.assertEqual(w.expiry(item) - w.parse_datetime(base["fetched_at"], "t"), w.timedelta(days=days))
        with self.assertRaises(w.WorkspaceError):
            w.normalize_trend(dict(base, trend_type="event"))
        legacy = [dict(base, id="旧", valid_until="", fetched_at="2026-01-01T07:00:00+08:00"), dict(base, id="新")]
        w.write_json(self.workspace / "trends.json", legacy)
        active = self.run_cli("trend-list", "--as-of", "2026-01-02")
        self.assertEqual([x["id"] for x in json.loads(active.stdout)["items"]], ["新", "旧"])
        self.assertEqual(json.loads(self.run_cli("trend-list", "--as-of", "2026-01-08").stdout)["count"], 0)

    def test_sensitive_fields_are_rejected(self):
        path = self.write_json(
            "secret.json",
            {"id": "note-a", "title": "标题", "content_type": "教程", "goal": "收藏", "api_key": "do-not-store"},
        )
        result = self.run_cli("note-import", "--input", str(path))
        self.assertEqual(result.returncode, 2)
        self.assertIn("禁止", result.stdout)
        self.assertEqual(json.loads((self.workspace / "notes.json").read_text(encoding="utf-8")), [])


class ReviewBaselineTest(unittest.TestCase):
    def setUp(self):
        self.module = load_script("generate_review_report")

    def test_report_renders_baseline_and_experiment_feedback(self):
        html = self.module.render_html(
            {
                "note": {"title": "测试笔记", "content_type": "教程", "goal": "收藏"},
                "metrics": {"exposure": 1000, "views": 200, "likes": 20, "favorites": 40},
                "baseline": {
                    "filters": {"content_type": "教程", "goal": "收藏", "traffic_source": "推荐流"},
                    "sample_count": 3,
                    "status": "available",
                    "rate_medians": {"views_per_exposure": 0.1, "favorites_per_view": 0.15},
                    "rate_sample_counts": {"views_per_exposure": 3, "favorites_per_view": 3},
                    "warnings": [],
                },
                "experiment_results": [
                    {"title": "封面文案实验", "status": "completed", "result": "收藏率由 15% 变为 20%"}
                ],
            },
            ROOT,
        )
        self.assertIn("账号可比基线", html)
        self.assertIn("10.0%", html)
        self.assertIn("15.0%", html)
        self.assertIn("实验结果反馈", html)
        self.assertIn("收藏率由 15% 变为 20%", html)

    def test_current_comparisons_to_cli_and_html(self):
        filters = dict(account_id="账号", content_type="教程", goal="收藏", traffic_source="推荐流")
        rows = [dict(filters, id=str(i), metrics=dict(views=v, favorites=f))
                for i, (v, f) in enumerate([(10, 1), (20, 6), (0, 0)])]
        rows += [rows[0], dict(rows[0], id="当前"), dict(rows[0], id="其他", account_id="另一个"),
                 dict(rows[0], id="无效", metrics={"views": -1})]
        data = dict(note=dict(filters, id="当前"), comparisons=rows, baseline={"sample_count": 999})
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "input.json"
            src.write_text(json.dumps(data), encoding="utf-8")
            result = subprocess.check_output([sys.executable, "scripts/calculate_baseline.py", "--input", str(src)], cwd=ROOT)
            baseline = json.loads(result)["baseline"]
            self.assertEqual(baseline["sample_count"], 3)
            self.assertAlmostEqual(baseline["rate_medians"]["favorites_per_view"], 0.2)
            self.assertEqual(baseline["rate_sample_counts"]["favorites_per_view"], 2)
            self.assertEqual(baseline["metric_medians"]["views"], 10)
            output = Path(tmp) / "report.html"
            subprocess.check_output([sys.executable, "scripts/generate_review_report.py", "--input", str(src),
                                     "--output", str(output)], cwd=ROOT)
            html = output.read_text(encoding="utf-8")
            for text in ("可比笔记：3 篇", "20.0%", "仅作弱参考"):
                self.assertIn(text, html)

    def test_weak_missing_and_unknown_comparisons(self):
        calc = load_script("calculate_baseline").calculate_baseline
        note = dict(id="当前", account_id="A", content_type="教程", goal="收藏", traffic_source="推荐流")
        rows = [dict(note, id=str(i), metrics={"views": 10}) for i in range(2)]
        self.assertEqual(calc({"note": note}), {})
        self.assertEqual(calc(dict(note=note, comparisons=rows))["status"], "weak")
        note["traffic_source"] = "unknown"
        self.assertEqual(calc(dict(note=note, comparisons=rows))["sample_count"], 0)

    def test_report_marks_missing_baseline(self):
        html = self.module.render_html({"note": {"title": "测试"}, "metrics": {}}, ROOT)
        self.assertIn("未提供当次历史对比数据", html)


if __name__ == "__main__":
    unittest.main()
