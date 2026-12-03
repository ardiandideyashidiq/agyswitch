import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock, patch

from click.testing import CliRunner

from agyswitch.auth import build_auth_url, extract_email_from_token, find_free_port
from agyswitch.quota import fetch_profile_quota, format_duration
from agyswitch.vault import Profile, delete_profile, list_profiles, load_profile, save_profile


class TestVault(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.patcher = patch("agyswitch.vault.PROFILES_DIR", Path(self.temp_dir.name))
        self.patcher.start()

    def tearDown(self):
        self.patcher.stop()
        self.temp_dir.cleanup()

    def test_profile_crud(self):
        p = Profile(
            name="test_account",
            email="test@gmail.com",
            access_token="acc_123",
            refresh_token="ref_123",
        )
        save_profile(p)
        loaded = load_profile("test_account")
        self.assertIsNotNone(loaded)
        self.assertEqual(loaded.email, "test@gmail.com")
        self.assertEqual(loaded.access_token, "acc_123")
        self.assertEqual(loaded.refresh_token, "ref_123")

        all_profiles = list_profiles()
        self.assertEqual(len(all_profiles), 1)
        self.assertEqual(all_profiles[0].name, "test_account")

        deleted = delete_profile("test_account")
        self.assertTrue(deleted)
        self.assertIsNone(load_profile("test_account"))


class TestAuth(unittest.TestCase):
    def test_find_free_port(self):
        port = find_free_port()
        self.assertIsInstance(port, int)
        self.assertGreater(port, 1024)

    def test_build_auth_url(self):
        url, redirect_uri = build_auth_url(51123, "test_state")
        self.assertIn("http://127.0.0.1:51123", redirect_uri)
        self.assertIn("accounts.google.com", url)
        self.assertIn("prompt=select_account", url)
        self.assertIn("state=test_state", url)

    def test_extract_email_from_token(self):
        # Base64url encoded payload: {"email": "hello@example.com"}
        # {"email": "hello@example.com"} in base64 is eyJlbWFpbCI6ICJoZWxsb0BleGFtcGxlLmNvbSJ9
        dummy_id_token = "header.eyJlbWFpbCI6ICJoZWxsb0BleGFtcGxlLmNvbSJ9.sig"
        email = extract_email_from_token({"id_token": dummy_id_token})
        self.assertEqual(email, "hello@example.com")


class TestQuota(unittest.TestCase):
    def test_format_duration(self):
        self.assertEqual(format_duration(0), "Now")
        self.assertEqual(format_duration(120), "2m")
        self.assertEqual(format_duration(7200), "2h 0m")
        self.assertEqual(format_duration(7325), "2h 2m")
        self.assertEqual(format_duration(86400), "1d 0h")
        self.assertEqual(format_duration(580000), "6d 17h")

    def test_fetch_profile_quota_5h_and_weekly(self):
        now = datetime.now(UTC)
        future_5h = (now + timedelta(hours=4, minutes=59)).isoformat().replace("+00:00", "Z")
        future_gemini_weekly = (now + timedelta(days=6, hours=9)).isoformat().replace("+00:00", "Z")
        future_weekly = (now + timedelta(days=4, hours=13)).isoformat().replace("+00:00", "Z")
        captured_headers = []

        def fake_post_json(url, payload, headers, timeout=10):
            captured_headers.append(headers)
            if "loadCodeAssist" in url:
                return {
                    "paidTier": {"id": "PRO"},
                    "cloudaicompanionProject": "aicode-consumers",
                }
            if "fetchAvailableModels" in url:
                return {
                    "models": {
                        "claude-sonnet-5-5-high": {
                            "displayName": "Claude Sonnet 5.5 (High)",
                            "quotaInfo": {"remainingFraction": 1, "resetTime": future_5h},
                        },
                        "gemini-3-flash": {
                            "displayName": "Gemini 3 Flash",
                            "quotaInfo": {"remainingFraction": 0.026, "resetTime": future_5h},
                        },
                    }
                }
            if "retrieveUserQuotaSummary" in url:
                return {
                    "groups": [
                        {
                            "displayName": "Gemini Models",
                            "buckets": [
                                {
                                    "bucketId": "gemini-weekly",
                                    "window": "weekly",
                                    "resetTime": future_gemini_weekly,
                                    "remainingFraction": 0.62,
                                },
                                {
                                    "bucketId": "gemini-5h",
                                    "window": "5h",
                                    "resetTime": future_5h,
                                    "remainingFraction": 0.95,
                                },
                            ],
                        },
                        {
                            "displayName": "Claude and GPT models",
                            "buckets": [
                                {
                                    "bucketId": "3p-weekly",
                                    "window": "weekly",
                                    "resetTime": future_weekly,
                                    "remainingFraction": 0.5,
                                },
                                {
                                    "bucketId": "3p-5h",
                                    "window": "5h",
                                    "remainingFraction": 1,
                                },
                            ],
                        },
                    ]
                }
            return None

        profile = Profile(name="nobuff", email="nobuff@example.com", access_token="tok", refresh_token="ref")
        with tempfile.TemporaryDirectory() as tmpdir:
            with (
                patch("agyswitch.quota.ensure_directories"),
                patch("agyswitch.quota.CACHE_DIR", Path(tmpdir)),
                patch("agyswitch.quota.refresh_profile_token", return_value="tok"),
                patch("agyswitch.quota.post_json", side_effect=fake_post_json),
            ):
                res = fetch_profile_quota(profile)

        self.assertTrue(captured_headers)
        for hdrs in captured_headers:
            self.assertEqual(hdrs.get("X-Client-Name"), "antigravity")
            self.assertIn("X-Client-Version", hdrs)

        by_id = {m["id"]: m for m in res["models"]}
        claude = by_id["claude-sonnet-5-5-high"]
        gemini = by_id["gemini-3-flash"]

        self.assertEqual(claude["five_hour_percentage"], 100.0)
        self.assertEqual(claude["weekly_percentage"], 50.0)
        self.assertNotEqual(claude["weekly_reset_str"], "-")
        self.assertEqual(claude["percentage"], 50.0)

        self.assertEqual(gemini["five_hour_percentage"], 95.0)
        self.assertEqual(gemini["weekly_percentage"], 62.0)
        self.assertNotEqual(gemini["weekly_reset_str"], "-")
        self.assertNotEqual(gemini["weekly_reset_str"], claude["weekly_reset_str"])
        self.assertEqual(gemini["percentage"], 62.0)


class TestCli(unittest.TestCase):
    def test_b_alias_for_best(self):
        from agyswitch.cli import cli

        self.assertIn("best", cli.commands)
        self.assertIn("b", cli.commands)

    def test_quotas_displays_5h_and_weekly_columns(self):
        from agyswitch.cli import cli

        mock_profile = Profile(name="nobuff", email="nobuff@example.com", access_token="tok", refresh_token="ref")
        mock_quota = [
            {
                "profile": "nobuff",
                "email": "nobuff@example.com",
                "tier": "PRO",
                "error": None,
                "models": [
                    {
                        "id": "gemini-3-flash",
                        "name": "Gemini 3 Flash",
                        "percentage": 2.6,
                        "reset_str": "4h 59m",
                        "five_hour_percentage": 2.6,
                        "five_hour_reset_str": "4h 59m",
                        "weekly_percentage": None,
                        "weekly_reset_str": "-",
                        "is_gemini": True,
                    },
                    {
                        "id": "claude-sonnet-5-5-high",
                        "name": "Claude Sonnet 5.5 (High)",
                        "percentage": 50.0,
                        "reset_str": "4h 59m",
                        "five_hour_percentage": 100.0,
                        "five_hour_reset_str": "4h 59m",
                        "weekly_percentage": 50.0,
                        "weekly_reset_str": "4d 13h",
                        "is_gemini": False,
                    },
                ],
            }
        ]

        from rich.console import Console

        runner = CliRunner()
        with (
            patch("agyswitch.cli.console", Console(width=120)),
            patch("agyswitch.cli.list_profiles", return_value=[mock_profile]),
            patch("agyswitch.cli.fetch_all_quotas", return_value=mock_quota),
            patch("agyswitch.cli.get_active_profile", return_value="nobuff"),
        ):
            result = runner.invoke(cli, ["quotas"])

        self.assertEqual(result.exit_code, 0)
        self.assertIn("5h Limit", result.output)
        self.assertIn("5h Reset", result.output)
        self.assertIn("Weekly Limit", result.output)
        self.assertIn("Weekly Reset", result.output)
        self.assertIn("100.0%", result.output)
        self.assertIn("50.0%", result.output)
        self.assertIn("4d 13h", result.output)

    def test_quotas_sorts_best_profile_at_bottom(self):
        from rich.console import Console

        from agyswitch.cli import cli

        p_best = Profile(name="ml", email="ml@example.com", access_token="tok", refresh_token="ref")
        p_low = Profile(name="chi", email="chi@example.com", access_token="tok", refresh_token="ref")
        mock_quotas = [
            {
                "profile": "ml",
                "email": "ml@example.com",
                "tier": "PRO",
                "min_gemini_quota": 60.5,
                "avg_gemini_quota": 60.5,
                "error": None,
                "models": [
                    {
                        "id": "gemini-3-flash",
                        "name": "Gemini 3 Flash",
                        "percentage": 60.5,
                        "reset_str": "4h 32m",
                        "five_hour_percentage": 88.2,
                        "five_hour_reset_str": "4h 32m",
                        "weekly_percentage": 60.5,
                        "weekly_reset_str": "6d 8h",
                        "is_gemini": True,
                    }
                ],
            },
            {
                "profile": "chi",
                "email": "chi@example.com",
                "tier": "PRO",
                "min_gemini_quota": 0.9,
                "avg_gemini_quota": 0.9,
                "error": None,
                "models": [
                    {
                        "id": "gemini-3-flash",
                        "name": "Gemini 3 Flash",
                        "percentage": 0.9,
                        "reset_str": "4h 59m",
                        "five_hour_percentage": 100.0,
                        "five_hour_reset_str": "4h 59m",
                        "weekly_percentage": 0.9,
                        "weekly_reset_str": "2d 1h",
                        "is_gemini": True,
                    }
                ],
            },
        ]

        runner = CliRunner()
        with (
            patch("agyswitch.cli.console", Console(width=120)),
            patch("agyswitch.cli.list_profiles", return_value=[p_best, p_low]),
            patch("agyswitch.cli.fetch_all_quotas", return_value=mock_quotas),
            patch("agyswitch.cli.get_active_profile", return_value="ml"),
        ):
            result = runner.invoke(cli, ["quotas"])

        self.assertEqual(result.exit_code, 0)
        self.assertLess(result.output.index("Profile: chi"), result.output.index("Profile: ml"))
        self.assertLess(result.output.index("#2"), result.output.index("#1"))

    def test_fetch_profile_quota_force_refresh_tier(self):
        import json
        import time

        def fake_post_json(url, payload, headers, timeout=10):
            if "loadCodeAssist" in url:
                return {
                    "paidTier": {"id": "free-tier", "name": "Antigravity Starter Quota"},
                    "cloudaicompanionProject": "aicode-consumers",
                }
            if "fetchAvailableModels" in url:
                return {"models": {}}
            if "retrieveUserQuotaSummary" in url:
                return {"groups": []}
            return None

        profile = Profile(name="ml", email="ml@example.com", access_token="tok", refresh_token="ref")
        with tempfile.TemporaryDirectory() as tmpdir:
            cache_file = Path(tmpdir) / "tier_ml.json"
            cache_file.write_text(json.dumps({"tier": "PRO", "proj_id": "aicode-consumers", "time": time.time()}))
            with (
                patch("agyswitch.quota.ensure_directories"),
                patch("agyswitch.quota.CACHE_DIR", Path(tmpdir)),
                patch("agyswitch.quota.refresh_profile_token", return_value="tok"),
                patch("agyswitch.quota.post_json", side_effect=fake_post_json),
            ):
                res = fetch_profile_quota(profile, force_refresh_tier=True)

            self.assertEqual(res["tier"], "STARTER")
            updated = json.loads(cache_file.read_text())
            self.assertEqual(updated["tier"], "STARTER")

    def test_cli_refresh_all_and_single(self):
        from rich.console import Console
        from agyswitch.cli import cli

        p1 = Profile(name="ikan", email="ikan@example.com", access_token="t1", refresh_token="r1")
        p2 = Profile(name="ml", email="ml@example.com", access_token="t2", refresh_token="r2")

        runner = CliRunner()
        with (
            patch("agyswitch.cli.console", Console(width=120)),
            patch("agyswitch.cli.list_profiles", return_value=[p1, p2]),
            patch(
                "agyswitch.cli.fetch_all_quotas",
                return_value=[
                    {"profile": "ikan", "email": "ikan@example.com", "tier": "PRO", "error": None},
                    {"profile": "ml", "email": "ml@example.com", "tier": "STARTER", "error": None},
                ],
            ) as mock_fetch,
        ):
            result = runner.invoke(cli, ["refresh"])

        self.assertEqual(result.exit_code, 0)
        mock_fetch.assert_called_once_with([p1, p2], force_refresh_token=True, force_refresh_tier=True)
        self.assertIn("ikan", result.output)
        self.assertIn("PRO", result.output)
        self.assertIn("STARTER", result.output)

        with (
            patch("agyswitch.cli.console", Console(width=120)),
            patch("agyswitch.cli.load_profile", return_value=p1),
            patch(
                "agyswitch.cli.fetch_all_quotas",
                return_value=[{"profile": "ikan", "email": "ikan@example.com", "tier": "PRO", "error": None}],
            ) as mock_fetch_single,
        ):
            result_single = runner.invoke(cli, ["refresh", "ikan"])

        self.assertEqual(result_single.exit_code, 0)
        mock_fetch_single.assert_called_once_with([p1], force_refresh_token=True, force_refresh_tier=True)


if __name__ == "__main__":
    unittest.main()
