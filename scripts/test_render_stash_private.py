#!/usr/bin/env python3
"""render_stash_private.py 的离线测试，使用临时 mock rbw。"""
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

SCRIPTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPTS_DIR.parent
RENDER_SCRIPT = SCRIPTS_DIR / "render_stash_private.py"

FAKE_FLOWER_URL = "https://flower.invalid/sub?token=FAKE-FLOWER-TOKEN"
FAKE_BYG_URL = "https://byg.invalid/sub?token=FAKE-BYG-TOKEN"
FAKE_TAG_URL = "https://tag.invalid/sub?token=FAKE-TAG-TOKEN"
FAKE_007_URL = "https://vpn007.invalid/sub?token=FAKE-007-TOKEN"
FAKE_SERVER = "203.0.113.77"
FAKE_UUID = "11111111-2222-3333-4444-555555555555"
FAKE_PUBLIC_KEY = "FAKE-PUBLIC-KEY-abcdefghijklmnop"
FAKE_SHORT_ID = "deadbeef"
SECRETS = (
    FAKE_FLOWER_URL,
    FAKE_BYG_URL,
    FAKE_TAG_URL,
    FAKE_007_URL,
    FAKE_UUID,
    FAKE_PUBLIC_KEY,
    FAKE_SHORT_ID,
    "FAKE-FLOWER-TOKEN",
    "FAKE-BYG-TOKEN",
    "FAKE-TAG-TOKEN",
    "FAKE-007-TOKEN",
)

MOCK_RBW = """#!/usr/bin/env python3
import json
import os
import sys

with open(os.environ["MOCK_RBW_DATA"], encoding="utf-8") as fh:
    data = json.load(fh)
if len(sys.argv) < 3 or sys.argv[1] != "get":
    sys.exit(2)
key = sys.argv[2]
if key == os.environ.get("MOCK_RBW_ERROR_KEY"):
    sys.stderr.write(os.environ.get("MOCK_RBW_ERROR_MSG", "Error: failed\\n"))
    sys.exit(1)
if key not in data:
    sys.stderr.write("Error: no entry found\\n")
    sys.exit(1)
sys.stdout.write(data[key] + "\\n")
"""


class RenderStashPrivateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.tmp_path = Path(self.tmp.name)
        self.rbw = self.tmp_path / "mock-rbw"
        self.rbw.write_text(MOCK_RBW, encoding="utf-8")
        self.rbw.chmod(0o755)
        self.data_file = self.tmp_path / "rbw-data.json"
        self.output = self.tmp_path / "out" / "stash-private-nodes.stoverride"

    def write_data(self, data):
        self.data_file.write_text(
            json.dumps(data, ensure_ascii=False), encoding="utf-8"
        )

    def full_data(self):
        return {
            "flower-sub-url": FAKE_FLOWER_URL,
            "byg-sub-url": FAKE_BYG_URL,
            "tag-sub-url": FAKE_TAG_URL,
            "007vpn-sub-url": FAKE_007_URL,
            "mihomo-vless-server": FAKE_SERVER,
            "mihomo-vless-uuid": FAKE_UUID,
            "mihomo-vless-public-key": FAKE_PUBLIC_KEY,
            "mihomo-vless-short-id": FAKE_SHORT_ID,
        }

    def run_render(self, output=None, extra_args=None, use_env_rbw=False):
        args = [sys.executable, str(RENDER_SCRIPT)]
        if output is not None:
            args.extend(["-o", str(output)])
        if use_env_rbw:
            env = dict(os.environ)
            env["RBW_BIN"] = str(self.rbw)
        else:
            args.extend(["--rbw-bin", str(self.rbw)])
            env = dict(os.environ)
        env["MOCK_RBW_DATA"] = str(self.data_file)
        env.pop("MOCK_RBW_ERROR_KEY", None)
        env.pop("MOCK_RBW_ERROR_MSG", None)
        if extra_args:
            args.extend(extra_args)
        proc = subprocess.run(
            args,
            capture_output=True,
            text=True,
            env=env,
            cwd=str(REPO_ROOT),
            check=False,
        )
        return proc

    def assert_no_secrets(self, *texts):
        combined = "\n".join(texts)
        for secret in SECRETS:
            self.assertNotIn(secret, combined)

    def test_full_subscriptions_and_vless(self):
        self.write_data(self.full_data())
        proc = self.run_render(self.output)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(self.output.is_file())
        mode = stat.S_IMODE(self.output.stat().st_mode)
        self.assertEqual(mode, 0o600)

        raw = self.output.read_text(encoding="utf-8")
        self.assertIn("proxy-providers: #!replace", raw)
        parsed = yaml.safe_load(raw)
        self.assertEqual(parsed["name"], "private-nodes")
        self.assertEqual(parsed["category"], "节点订阅")
        providers = parsed["proxy-providers"]
        self.assertEqual(set(providers), {"Flower", "BYG", "TAG", "007VPN"})
        self.assertEqual(
            list(providers), ["Flower", "BYG", "TAG", "007VPN"]
        )
        self.assertLess(raw.index("Flower:"), raw.index("BYG:"))
        self.assertLess(raw.index("BYG:"), raw.index("TAG:"))
        self.assertLess(raw.index("TAG:"), raw.index("007VPN:"))
        expected_icons = {
            "Flower": "https://raw.githubusercontent.com/bbq191/my-rules/main/icons/Policy-Provider/Flowercloud.png",
            "BYG": "https://raw.githubusercontent.com/Vbaethon/HOMOMIX/main/Icon/Color/Cloud.png",
            "TAG": "https://raw.githubusercontent.com/Koolson/Qure/master/IconSet/Color/TAG.png",
            "007VPN": "https://raw.githubusercontent.com/Koolson/Qure/master/IconSet/Color/Rocket.png",
        }
        for name, url in (
            ("Flower", FAKE_FLOWER_URL),
            ("BYG", FAKE_BYG_URL),
            ("TAG", FAKE_TAG_URL),
            ("007VPN", FAKE_007_URL),
        ):
            provider = providers[name]
            self.assertEqual(provider["url"], url)
            self.assertEqual(provider["interval"], 2592000)
            self.assertEqual(provider["type"], "http")
            self.assertEqual(provider["icon"], expected_icons[name])
            self.assertEqual(provider["proxy"], "DIRECT")
        self.assertEqual(len(set(expected_icons.values())), 4)

        expected_health_checks = {
            "Flower": {
                "enable": True,
                "url": "https://www.gstatic.com/generate_204",
                "interval": 1800,
                "lazy": True,
            },
            "TAG": {
                "enable": False,
                "url": "https://www.gstatic.com/generate_204",
                "interval": 1800,
            },
            "BYG": {
                "enable": False,
                "url": "https://www.gstatic.com/generate_204",
                "interval": 1800,
            },
            "007VPN": {
                "enable": False,
                "url": "https://www.gstatic.com/generate_204",
                "interval": 1800,
            },
        }
        for name, expected in expected_health_checks.items():
            self.assertEqual(providers[name]["health-check"], expected)
        self.assertNotIn("lazy", providers["BYG"]["health-check"])
        self.assertNotIn("lazy", providers["TAG"]["health-check"])
        self.assertNotIn("lazy", providers["007VPN"]["health-check"])
        self.assertNotIn("interval: 120", raw)

        proxies = parsed["proxies"]
        self.assertEqual(len(proxies), 1)
        proxy = proxies[0]
        self.assertEqual(proxy["name"], "美国自用 专线 1")
        self.assertEqual(proxy["type"], "vless")
        self.assertEqual(proxy["server"], FAKE_SERVER)
        self.assertEqual(proxy["port"], 4433)
        self.assertEqual(proxy["uuid"], FAKE_UUID)
        self.assertEqual(proxy["reality-opts"]["public-key"], FAKE_PUBLIC_KEY)
        self.assertEqual(proxy["reality-opts"]["short-id"], FAKE_SHORT_ID)

        self.assertIn(str(self.output), proc.stdout)
        self.assertIn("Flower", proc.stdout)
        self.assertIn("BYG", proc.stdout)
        self.assertIn("TAG", proc.stdout)
        self.assertIn("007VPN", proc.stdout)
        self.assertIn("美国自用 专线 1", proc.stdout)
        self.assert_no_secrets(proc.stdout, proc.stderr)

    def test_only_primary_subscription_and_partial_vless(self):
        data = {
            "flower-sub-url": FAKE_FLOWER_URL,
            "mihomo-vless-server": FAKE_SERVER,
            "mihomo-vless-uuid": FAKE_UUID,
        }
        self.write_data(data)
        proc = self.run_render(self.output)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        raw = self.output.read_text(encoding="utf-8")
        parsed = yaml.safe_load(raw)
        self.assertEqual(set(parsed["proxy-providers"]), {"Flower"})
        self.assertNotIn("007VPN", raw)
        self.assertNotIn("proxies", parsed)
        self.assertIn("mihomo-vless-public-key", proc.stderr)
        self.assertIn("mihomo-vless-short-id", proc.stderr)
        self.assert_no_secrets(proc.stdout, proc.stderr)

    def test_missing_required_flower(self):
        data = {
            "007vpn-sub-url": FAKE_007_URL,
            "mihomo-vless-server": FAKE_SERVER,
            "mihomo-vless-uuid": FAKE_UUID,
            "mihomo-vless-public-key": FAKE_PUBLIC_KEY,
            "mihomo-vless-short-id": FAKE_SHORT_ID,
        }
        self.write_data(data)
        proc = self.run_render(self.output)
        self.assertNotEqual(proc.returncode, 0)
        self.assertFalse(self.output.exists())
        self.assertIn("flower-sub-url", proc.stderr)
        self.assert_no_secrets(proc.stdout, proc.stderr)

    def test_newline_in_value_rejected(self):
        data = self.full_data()
        data["flower-sub-url"] = FAKE_FLOWER_URL + "\nextra-line"
        self.write_data(data)
        proc = self.run_render(self.output)
        self.assertNotEqual(proc.returncode, 0)
        self.assertFalse(self.output.exists())
        self.assertIn("flower-sub-url", proc.stderr)
        self.assert_no_secrets(proc.stdout, proc.stderr)

    def test_special_characters_roundtrip(self):
        special_url = 'https://special.invalid/sub?a=1&b="quoted"#frag\\tail'
        data = self.full_data()
        data["flower-sub-url"] = special_url
        data["007vpn-sub-url"] = 'https://x.invalid/&y="z"\\#'
        self.write_data(data)
        proc = self.run_render(self.output)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        parsed = yaml.safe_load(self.output.read_text(encoding="utf-8"))
        self.assertEqual(
            parsed["proxy-providers"]["Flower"]["url"], special_url
        )
        self.assertEqual(
            parsed["proxy-providers"]["007VPN"]["url"],
            'https://x.invalid/&y="z"\\#',
        )
        self.assertNotIn(special_url, proc.stdout)
        self.assertNotIn(special_url, proc.stderr)

    def test_reject_output_inside_repository(self):
        self.write_data(self.full_data())
        inside = REPO_ROOT / "should-not-exist.stoverride"
        nested = REPO_ROOT / "stash" / "should-not-exist-dir" / "x.stoverride"
        try:
            for target in (inside, nested):
                proc = self.run_render(target)
                self.assertNotEqual(proc.returncode, 0)
                self.assertFalse(target.exists())
                self.assertIn("仓库目录", proc.stderr)
                self.assert_no_secrets(proc.stdout, proc.stderr)
            self.assertFalse(inside.exists())
            self.assertFalse(nested.parent.exists())
        finally:
            if inside.exists():
                inside.unlink()
            if nested.parent.exists():
                nested.parent.rmdir()

    def test_rbw_bin_from_environment(self):
        self.write_data(self.full_data())
        proc = self.run_render(self.output, use_env_rbw=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(self.output.is_file())
        self.assert_no_secrets(proc.stdout, proc.stderr)

    def test_whitespace_flower_rejected(self):
        data = self.full_data()
        data["flower-sub-url"] = "   "
        self.write_data(data)
        proc = self.run_render(self.output)
        self.assertNotEqual(proc.returncode, 0)
        self.assertFalse(self.output.exists())
        self.assertIn("flower-sub-url", proc.stderr)
        self.assert_no_secrets(proc.stdout, proc.stderr)

    def test_empty_007vpn_omitted(self):
        data = self.full_data()
        data["007vpn-sub-url"] = ""
        self.write_data(data)
        proc = self.run_render(self.output)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        raw = self.output.read_text(encoding="utf-8")
        parsed = yaml.safe_load(raw)
        self.assertEqual(set(parsed["proxy-providers"]), {"Flower", "BYG", "TAG"})
        self.assertNotIn("007VPN", raw)
        self.assert_no_secrets(proc.stdout, proc.stderr)

    def test_missing_tag_entry_omitted(self):
        data = self.full_data()
        del data["tag-sub-url"]
        self.write_data(data)
        proc = self.run_render(self.output)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        raw = self.output.read_text(encoding="utf-8")
        parsed = yaml.safe_load(raw)
        self.assertEqual(set(parsed["proxy-providers"]), {"Flower", "BYG", "007VPN"})
        self.assertNotIn("TAG", raw)
        self.assert_no_secrets(proc.stdout, proc.stderr)

    def test_empty_or_whitespace_tag_omitted(self):
        for value in ("", "   "):
            with self.subTest(value=value):
                data = self.full_data()
                data["tag-sub-url"] = value
                self.write_data(data)
                if self.output.exists():
                    self.output.unlink()
                proc = self.run_render(self.output)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                raw = self.output.read_text(encoding="utf-8")
                parsed = yaml.safe_load(raw)
                self.assertEqual(
                    set(parsed["proxy-providers"]), {"Flower", "BYG", "007VPN"}
                )
                self.assertNotIn("TAG", raw)
                self.assert_no_secrets(proc.stdout, proc.stderr)

    def test_newline_in_tag_rejected(self):
        data = self.full_data()
        data["tag-sub-url"] = FAKE_TAG_URL + "\nextra-line"
        self.write_data(data)
        proc = self.run_render(self.output)
        self.assertNotEqual(proc.returncode, 0)
        self.assertFalse(self.output.exists())
        self.assertIn("tag-sub-url", proc.stderr)
        self.assert_no_secrets(proc.stdout, proc.stderr)

    def test_rbw_global_error_on_tag_not_treated_as_missing(self):
        self.write_data(self.full_data())
        env = dict(os.environ)
        env["MOCK_RBW_DATA"] = str(self.data_file)
        env["MOCK_RBW_ERROR_KEY"] = "tag-sub-url"
        env["MOCK_RBW_ERROR_MSG"] = "Error: the client is locked\n"
        args = [
            sys.executable,
            str(RENDER_SCRIPT),
            "-o",
            str(self.output),
            "--rbw-bin",
            str(self.rbw),
        ]
        proc = subprocess.run(
            args,
            capture_output=True,
            text=True,
            env=env,
            cwd=str(REPO_ROOT),
            check=False,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertFalse(self.output.exists())
        self.assertIn("锁定", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assert_no_secrets(proc.stdout, proc.stderr)

    def test_missing_byg_entry_omitted(self):
        data = self.full_data()
        del data["byg-sub-url"]
        self.write_data(data)
        proc = self.run_render(self.output)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        raw = self.output.read_text(encoding="utf-8")
        parsed = yaml.safe_load(raw)
        self.assertEqual(
            set(parsed["proxy-providers"]), {"Flower", "TAG", "007VPN"}
        )
        self.assertNotIn("BYG", raw)
        self.assertLess(raw.index("Flower:"), raw.index("TAG:"))
        self.assertIn("Flower", proc.stdout)
        self.assertNotIn("BYG", proc.stdout)
        self.assert_no_secrets(proc.stdout, proc.stderr)

    def test_empty_or_whitespace_byg_omitted(self):
        for value in ("", "   ", "\t"):
            with self.subTest(value=value):
                data = self.full_data()
                data["byg-sub-url"] = value
                self.write_data(data)
                if self.output.exists():
                    self.output.unlink()
                proc = self.run_render(self.output)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                raw = self.output.read_text(encoding="utf-8")
                parsed = yaml.safe_load(raw)
                self.assertEqual(
                    set(parsed["proxy-providers"]), {"Flower", "TAG", "007VPN"}
                )
                self.assertNotIn("BYG", raw)
                self.assertNotIn("BYG", proc.stdout)
                self.assert_no_secrets(proc.stdout, proc.stderr)

    def test_newline_in_byg_rejected(self):
        data = self.full_data()
        data["byg-sub-url"] = FAKE_BYG_URL + "\nextra-line"
        self.write_data(data)
        proc = self.run_render(self.output)
        self.assertNotEqual(proc.returncode, 0)
        self.assertFalse(self.output.exists())
        self.assertIn("byg-sub-url", proc.stderr)
        self.assert_no_secrets(proc.stdout, proc.stderr)

    def test_rbw_global_error_on_byg_not_treated_as_missing(self):
        self.write_data(self.full_data())
        env = dict(os.environ)
        env["MOCK_RBW_DATA"] = str(self.data_file)
        env["MOCK_RBW_ERROR_KEY"] = "byg-sub-url"
        env["MOCK_RBW_ERROR_MSG"] = "Error: the client is locked\n"
        args = [
            sys.executable,
            str(RENDER_SCRIPT),
            "-o",
            str(self.output),
            "--rbw-bin",
            str(self.rbw),
        ]
        proc = subprocess.run(
            args,
            capture_output=True,
            text=True,
            env=env,
            cwd=str(REPO_ROOT),
            check=False,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertFalse(self.output.exists())
        self.assertIn("锁定", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assert_no_secrets(proc.stdout, proc.stderr)

    def test_missing_rbw_binary(self):
        self.write_data(self.full_data())
        missing_bin = self.tmp_path / "no-such-rbw"
        args = [
            sys.executable,
            str(RENDER_SCRIPT),
            "-o",
            str(self.output),
            "--rbw-bin",
            str(missing_bin),
        ]
        env = dict(os.environ)
        env["MOCK_RBW_DATA"] = str(self.data_file)
        proc = subprocess.run(
            args,
            capture_output=True,
            text=True,
            env=env,
            cwd=str(REPO_ROOT),
            check=False,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertFalse(self.output.exists())
        self.assertIn("rbw", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assert_no_secrets(proc.stdout, proc.stderr)

    def test_rbw_global_error_not_treated_as_missing(self):
        self.write_data(self.full_data())
        cases = (
            ("Error: the client is locked\n", "锁定"),
            ("Error: failed to connect to server\n", "失败"),
        )
        for message, expected in cases:
            with self.subTest(message=message):
                env = dict(os.environ)
                env["MOCK_RBW_DATA"] = str(self.data_file)
                env["MOCK_RBW_ERROR_KEY"] = "007vpn-sub-url"
                env["MOCK_RBW_ERROR_MSG"] = message
                args = [
                    sys.executable,
                    str(RENDER_SCRIPT),
                    "-o",
                    str(self.output),
                    "--rbw-bin",
                    str(self.rbw),
                ]
                proc = subprocess.run(
                    args,
                    capture_output=True,
                    text=True,
                    env=env,
                    cwd=str(REPO_ROOT),
                    check=False,
                )
                self.assertNotEqual(proc.returncode, 0)
                self.assertFalse(self.output.exists())
                self.assertIn(expected, proc.stderr)
                self.assertNotIn("Traceback", proc.stderr)
                self.assert_no_secrets(proc.stdout, proc.stderr)


if __name__ == "__main__":
    unittest.main()
