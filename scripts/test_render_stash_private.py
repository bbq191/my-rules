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

FAKE_BYG_URL = "https://byg.invalid/sub?token=FAKE-BYG-TOKEN"
FAKE_TAG_URL = "https://tag.invalid/sub?token=FAKE-TAG-TOKEN"
FAKE_007_URL = "https://vpn007.invalid/sub?token=FAKE-007-TOKEN"
FAKE_SERVER = "203.0.113.77"
FAKE_UUID = "11111111-2222-3333-4444-555555555555"
FAKE_PUBLIC_KEY = "FAKE-PUBLIC-KEY-abcdefghijklmnop"
FAKE_SHORT_ID = "deadbeef"
SECRETS = (
    FAKE_BYG_URL,
    FAKE_TAG_URL,
    FAKE_007_URL,
    FAKE_UUID,
    FAKE_PUBLIC_KEY,
    FAKE_SHORT_ID,
    "FAKE-BYG-TOKEN",
    "FAKE-TAG-TOKEN",
    "FAKE-007-TOKEN",
)
EXPECTED_ICONS = {
    "BYG": "https://raw.githubusercontent.com/Vbaethon/HOMOMIX/main/Icon/Color/Cloud.png",
    "TAG": "https://raw.githubusercontent.com/Koolson/Qure/master/IconSet/Color/TAG.png",
    "007VPN": "https://raw.githubusercontent.com/Koolson/Qure/master/IconSet/Color/Rocket.png",
}
SUB_KEYS = {
    "BYG": "byg-sub-url",
    "TAG": "tag-sub-url",
    "007VPN": "007vpn-sub-url",
}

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

    def assert_health_disabled(self, provider):
        self.assertEqual(
            provider["health-check"],
            {
                "enable": False,
                "url": "https://www.gstatic.com/generate_204",
                "interval": 1800,
            },
        )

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
        self.assertEqual(set(providers), {"BYG", "TAG", "007VPN"})
        self.assertEqual(list(providers), ["BYG", "TAG", "007VPN"])
        self.assertLess(raw.index("BYG:"), raw.index("TAG:"))
        self.assertLess(raw.index("TAG:"), raw.index("007VPN:"))

        for name, url in (
            ("BYG", FAKE_BYG_URL),
            ("TAG", FAKE_TAG_URL),
            ("007VPN", FAKE_007_URL),
        ):
            provider = providers[name]
            self.assertEqual(provider["url"], url)
            self.assertEqual(provider["interval"], 2592000)
            self.assertEqual(provider["type"], "http")
            self.assertEqual(provider["icon"], EXPECTED_ICONS[name])
            self.assertEqual(provider["proxy"], "DIRECT")
            self.assert_health_disabled(provider)
            self.assertNotIn("lazy", provider["health-check"])
        self.assertEqual(len(set(EXPECTED_ICONS.values())), 3)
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
        for name in ("BYG", "TAG", "007VPN", "美国自用 专线 1"):
            self.assertIn(name, proc.stdout)
        self.assert_no_secrets(proc.stdout, proc.stderr)

    def test_only_byg_subscription(self):
        self.write_data({"byg-sub-url": FAKE_BYG_URL})
        proc = self.run_render(self.output)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        parsed = yaml.safe_load(self.output.read_text(encoding="utf-8"))
        self.assertEqual(parsed["category"], "节点订阅")
        self.assertEqual(list(parsed["proxy-providers"]), ["BYG"])
        self.assertEqual(parsed["proxy-providers"]["BYG"]["url"], FAKE_BYG_URL)
        self.assert_health_disabled(parsed["proxy-providers"]["BYG"])
        self.assertNotIn("proxies", parsed)
        self.assert_no_secrets(proc.stdout, proc.stderr)

    def test_only_tag_subscription(self):
        self.write_data({"tag-sub-url": FAKE_TAG_URL})
        proc = self.run_render(self.output)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        parsed = yaml.safe_load(self.output.read_text(encoding="utf-8"))
        self.assertEqual(parsed["category"], "节点订阅")
        self.assertEqual(list(parsed["proxy-providers"]), ["TAG"])
        self.assertEqual(parsed["proxy-providers"]["TAG"]["url"], FAKE_TAG_URL)
        self.assert_health_disabled(parsed["proxy-providers"]["TAG"])
        self.assert_no_secrets(proc.stdout, proc.stderr)

    def test_only_007vpn_subscription(self):
        self.write_data({"007vpn-sub-url": FAKE_007_URL})
        proc = self.run_render(self.output)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        parsed = yaml.safe_load(self.output.read_text(encoding="utf-8"))
        self.assertEqual(parsed["category"], "节点订阅")
        self.assertEqual(list(parsed["proxy-providers"]), ["007VPN"])
        self.assertEqual(parsed["proxy-providers"]["007VPN"]["url"], FAKE_007_URL)
        self.assert_health_disabled(parsed["proxy-providers"]["007VPN"])
        self.assert_no_secrets(proc.stdout, proc.stderr)

    def test_multiple_subscription_combinations_keep_order(self):
        cases = (
            (("byg-sub-url", FAKE_BYG_URL), ("007vpn-sub-url", FAKE_007_URL)),
            (("tag-sub-url", FAKE_TAG_URL), ("007vpn-sub-url", FAKE_007_URL)),
            (("byg-sub-url", FAKE_BYG_URL), ("tag-sub-url", FAKE_TAG_URL)),
        )
        expected = (
            ["BYG", "007VPN"],
            ["TAG", "007VPN"],
            ["BYG", "TAG"],
        )
        for pair, names in zip(cases, expected):
            with self.subTest(names=names):
                if self.output.exists():
                    self.output.unlink()
                self.write_data(dict(pair))
                proc = self.run_render(self.output)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                parsed = yaml.safe_load(self.output.read_text(encoding="utf-8"))
                self.assertEqual(list(parsed["proxy-providers"]), names)
                for name in names:
                    self.assert_health_disabled(parsed["proxy-providers"][name])
                self.assert_no_secrets(proc.stdout, proc.stderr)

    def test_all_subscriptions_missing(self):
        self.write_data(
            {
                "mihomo-vless-server": FAKE_SERVER,
                "mihomo-vless-uuid": FAKE_UUID,
            }
        )
        proc = self.run_render(self.output)
        self.assertNotEqual(proc.returncode, 0)
        self.assertFalse(self.output.exists())
        for key in SUB_KEYS.values():
            self.assertIn(key, proc.stderr)
        self.assertIn("至少", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assert_no_secrets(proc.stdout, proc.stderr)

    def test_all_subscriptions_blank(self):
        for blank in ("", "   ", "\t"):
            with self.subTest(blank=repr(blank)):
                if self.output.exists():
                    self.output.unlink()
                self.write_data(
                    {key: blank for key in SUB_KEYS.values()}
                )
                proc = self.run_render(self.output)
                self.assertNotEqual(proc.returncode, 0)
                self.assertFalse(self.output.exists())
                for key in SUB_KEYS.values():
                    self.assertIn(key, proc.stderr)
                self.assertIn("至少", proc.stderr)
                self.assert_no_secrets(proc.stdout, proc.stderr)

    def test_newline_in_value_rejected(self):
        for key in SUB_KEYS.values():
            with self.subTest(key=key):
                if self.output.exists():
                    self.output.unlink()
                data = self.full_data()
                data[key] = data[key] + "\nextra-line"
                self.write_data(data)
                proc = self.run_render(self.output)
                self.assertNotEqual(proc.returncode, 0)
                self.assertFalse(self.output.exists())
                self.assertIn(key, proc.stderr)
                self.assert_no_secrets(proc.stdout, proc.stderr)

    def test_special_characters_roundtrip(self):
        special_url = 'https://special.invalid/sub?a=1&b="quoted"#frag\\tail'
        data = self.full_data()
        data["byg-sub-url"] = special_url
        data["007vpn-sub-url"] = 'https://x.invalid/&y="z"\\#'
        self.write_data(data)
        proc = self.run_render(self.output)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        parsed = yaml.safe_load(self.output.read_text(encoding="utf-8"))
        self.assertEqual(
            parsed["proxy-providers"]["BYG"]["url"], special_url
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

    def test_missing_subscription_entry_omitted(self):
        for missing_key in SUB_KEYS.values():
            with self.subTest(missing_key=missing_key):
                if self.output.exists():
                    self.output.unlink()
                data = self.full_data()
                del data[missing_key]
                self.write_data(data)
                proc = self.run_render(self.output)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                parsed = yaml.safe_load(self.output.read_text(encoding="utf-8"))
                self.assertEqual(
                    set(parsed["proxy-providers"]),
                    {"BYG", "TAG", "007VPN"}
                    - {name for name, key in SUB_KEYS.items() if key == missing_key},
                )
                self.assert_no_secrets(proc.stdout, proc.stderr)

    def test_empty_or_whitespace_subscription_omitted(self):
        for missing_key in SUB_KEYS.values():
            for value in ("", "   ", "\t"):
                with self.subTest(missing_key=missing_key, value=value):
                    if self.output.exists():
                        self.output.unlink()
                    data = self.full_data()
                    data[missing_key] = value
                    self.write_data(data)
                    proc = self.run_render(self.output)
                    self.assertEqual(proc.returncode, 0, proc.stderr)
                    parsed = yaml.safe_load(
                        self.output.read_text(encoding="utf-8")
                    )
                    self.assertEqual(
                        set(parsed["proxy-providers"]),
                        {"BYG", "TAG", "007VPN"}
                        - {
                            name
                            for name, key in SUB_KEYS.items()
                            if key == missing_key
                        },
                    )
                    self.assert_no_secrets(proc.stdout, proc.stderr)

    def test_partial_vless_omitted_with_warning(self):
        self.write_data(
            {
                "byg-sub-url": FAKE_BYG_URL,
                "mihomo-vless-server": FAKE_SERVER,
                "mihomo-vless-uuid": FAKE_UUID,
            }
        )
        proc = self.run_render(self.output)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        raw = self.output.read_text(encoding="utf-8")
        parsed = yaml.safe_load(raw)
        self.assertNotIn("proxies", parsed)
        self.assertNotIn("007VPN", raw)
        self.assertIn("mihomo-vless-public-key", proc.stderr)
        self.assertIn("mihomo-vless-short-id", proc.stderr)
        self.assert_no_secrets(proc.stdout, proc.stderr)

    def test_rbw_global_error_not_treated_as_missing(self):
        cases = (
            ("Error: the client is locked\n", "锁定"),
            ("Error: failed to connect to server\n", "失败"),
        )
        for message, expected in cases:
            with self.subTest(message=message):
                if self.output.exists():
                    self.output.unlink()
                self.write_data(self.full_data())
                env = dict(os.environ)
                env["MOCK_RBW_DATA"] = str(self.data_file)
                env["MOCK_RBW_ERROR_KEY"] = "tag-sub-url"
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


if __name__ == "__main__":
    unittest.main()
