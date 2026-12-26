#!/usr/bin/env python3
"""从本机 rbw 读取私有订阅与自用节点参数，渲染 Stash 私有覆写文件。

用法：
    scripts/render_stash_private.py [-o 输出路径] [--rbw-bin rbw]

只依赖 Python 标准库。输出路径必须在当前仓库之外，文件权限固定为 0600。
stdout / stderr 不打印任何从 rbw 取出的机密值。
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

BYG_KEY = "byg-sub-url"
VPN07_KEY = "vpn07-sub-url"
# TAG / tag-sub-url 已随 dotfiles 模板停用，不再读取，避免把停用订阅渲染进私有覆写
SUBSCRIPTION_KEYS = (BYG_KEY, VPN07_KEY)
VLESS_KEYS = (
    "mihomo-vless-server",
    "mihomo-vless-uuid",
    "mihomo-vless-public-key",
    "mihomo-vless-short-id",
)
ALL_KEYS = SUBSCRIPTION_KEYS + VLESS_KEYS

PROVIDER_ICONS = {
    "BYG": "https://raw.githubusercontent.com/Vbaethon/HOMOMIX/main/Icon/Color/Cloud.png",
    "VPN07": "https://raw.githubusercontent.com/Koolson/Qure/master/IconSet/Color/Rocket.png",
}
HEALTH_CHECK_URL = "https://www.gstatic.com/generate_204"
# BYG 与 VPN07 均关闭后台检查，按需在客户端手动测速
HEALTH_CHECK = {
    "BYG": f"{{enable: false, url: {HEALTH_CHECK_URL}, interval: 1800}}",
    "VPN07": f"{{enable: false, url: {HEALTH_CHECK_URL}, interval: 1800}}",
}
VLESS_NAME = "美国自用 专线 1"
DEFAULT_STASH_CONFIG = REPO_ROOT / "stash" / "my.yml"

# rbw 明确表示条目不存在时的 stderr 片段（小写匹配）
MISSING_MARKERS = (
    "no entry found",
    "entry not found",
    "no matching entry",
    "no such entry",
    "no entry named",
    "could not find entry",
    "couldn't find entry",
    "could not find any entry",
)


class RenderError(Exception):
    """可展示给用户的错误；消息中只允许出现条目名或路径，不能含机密值。"""


def quote(value):
    """用 JSON 双引号标量生成安全的 YAML 字符串。"""
    return json.dumps(value, ensure_ascii=False)


def read_entry(rbw_bin, key):
    """读取单个 rbw 条目；仅在 rbw 明确提示条目缺失时返回 None。"""
    try:
        proc = subprocess.run(
            [rbw_bin, "get", key],
            capture_output=True,
            encoding="utf-8",
            errors="strict",
            check=False,
        )
    except FileNotFoundError:
        raise RenderError(f"找不到 rbw 可执行文件：{rbw_bin}")
    except UnicodeDecodeError:
        raise RenderError(f"rbw 返回的条目 {key} 不是有效的 UTF-8 文本")
    except OSError as exc:
        raise RenderError(f"无法执行 rbw：{exc.strerror or exc}")

    if proc.returncode != 0:
        err = proc.stderr.lower()
        if any(marker in err for marker in MISSING_MARKERS):
            return None
        if "locked" in err:
            raise RenderError("rbw 已锁定，请先解锁后再渲染")
        if (
            "not logged in" in err
            or "not login" in err
            or "login required" in err
        ):
            raise RenderError("rbw 未登录，请先登录后再渲染")
        raise RenderError(
            f"rbw 读取条目 {key} 失败（退出码 {proc.returncode}）"
        )

    value = proc.stdout
    # rbw get 正常会在末尾输出一个换行，只剥掉这一个，保留值内其它换行用于校验
    if value.endswith("\r\n"):
        value = value[:-2]
    elif value.endswith("\n") or value.endswith("\r"):
        value = value[:-1]
    return value


def collect_values(rbw_bin):
    values = {}
    for key in ALL_KEYS:
        value = read_entry(rbw_bin, key)
        if value is not None and value != "":
            if "\n" in value or "\r" in value:
                raise RenderError(f"条目 {key} 的值包含换行符，拒绝渲染")
        values[key] = value
    return values


def is_present(values, key):
    value = values.get(key)
    return value is not None and value.strip() != ""


def render_provider(name, url):
    lines = [
        f"  {name}:",
        f"    url: {quote(url)}",
        "    type: http",
        "    interval: 2592000",
        f"    icon: {quote(PROVIDER_ICONS[name])}",
        f"    health-check: {HEALTH_CHECK[name]}",
        "    proxy: DIRECT",
    ]
    return "\n".join(lines)



def split_flow_list(value):
    """拆分流式 YAML 列表，保留各项原文。"""
    items = []
    buf = []
    quote = None
    for ch in value:
        if quote:
            buf.append(ch)
            if ch == quote:
                quote = None
            continue
        if ch in ("'", '"'):
            quote = ch
            buf.append(ch)
            continue
        if ch == ",":
            item = "".join(buf).strip()
            if item:
                items.append(item)
            buf = []
            continue
        buf.append(ch)
    item = "".join(buf).strip()
    if item:
        items.append(item)
    return items


def extract_proxy_groups(path):
    """按原文截取 stash 配置的 proxy-groups 段，保留注释、缩进和单引号正则。"""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        raise RenderError(f"无法读取 Stash 配置：{path}") from exc
    lines = text.splitlines()
    start = None
    for i, line in enumerate(lines):
        if line.startswith("proxy-groups:"):
            start = i
            break
    if start is None:
        raise RenderError(f"Stash 配置缺少 proxy-groups：{path}")
    end = len(lines)
    for j in range(start + 1, len(lines)):
        line = lines[j]
        if not line.strip():
            continue
        if not line[0].isspace():
            end = j
            break
    block = lines[start:end]
    while block and not block[-1].strip():
        block.pop()
    if not block:
        raise RenderError(f"Stash 配置的 proxy-groups 为空：{path}")
    return block


def prepend_ai_proxy(block, proxy_name):
    """把自用节点放到 AI 组 proxies 首位；已存在则先去掉再放到首位。"""
    ai_at = None
    for i, line in enumerate(block):
        if line.strip() == "- name: AI":
            ai_at = i
            break
    if ai_at is None:
        raise RenderError("Stash 配置的 proxy-groups 中找不到 AI 策略组")
    proxies_at = None
    for j in range(ai_at + 1, len(block)):
        stripped = block[j].strip()
        if stripped.startswith("- name:"):
            break
        if stripped.startswith("proxies:"):
            proxies_at = j
            break
    if proxies_at is None:
        raise RenderError("AI 策略组缺少 proxies")
    line = block[proxies_at]
    indent = line[: len(line) - len(line.lstrip(" "))]
    stripped = line.strip()
    if not (stripped.startswith("proxies: [") and stripped.endswith("]")):
        raise RenderError("AI 策略组的 proxies 不是流式列表，拒绝改写")
    inner = stripped[len("proxies: [") : -1]
    items = split_flow_list(inner)
    items = [item for item in items if item != proxy_name]
    items.insert(0, proxy_name)
    block = list(block)
    block[proxies_at] = f"{indent}proxies: [{', '.join(items)}]"
    return block


def render_proxy_groups(stash_path):
    block = prepend_ai_proxy(extract_proxy_groups(stash_path), VLESS_NAME)
    block[0] = "proxy-groups: #!replace"
    return block


def render_override(values, stash_config=None):
    lines = [
        "#!name=私有节点与订阅",
        "#!desc=由本地 rbw 渲染生成，含私有订阅与可选自用节点，切勿提交到公开仓库",
        "name: private-nodes",
        "category: 节点订阅",
        "",
        "proxy-providers: #!replace",
    ]
    rendered = []
    for name, key in (
        ("BYG", BYG_KEY),
        ("VPN07", VPN07_KEY),
    ):
        if is_present(values, key):
            lines.append(render_provider(name, values[key]))
            rendered.append(name)

    missing_vless = [key for key in VLESS_KEYS if not is_present(values, key)]
    if not missing_vless:
        lines.extend(
            [
                "",
                "proxies:",
                f"  - name: {VLESS_NAME}",
                "    type: vless",
                f"    server: {quote(values['mihomo-vless-server'])}",
                "    port: 4433",
                f"    uuid: {quote(values['mihomo-vless-uuid'])}",
                "    network: tcp",
                "    udp: true",
                "    tls: true",
                "    flow: xtls-rprx-vision",
                "    servername: www.cloudflare.com",
                "    client-fingerprint: chrome",
                "    reality-opts:",
                f"      public-key: {quote(values['mihomo-vless-public-key'])}",
                f"      short-id: {quote(values['mihomo-vless-short-id'])}",
            ]
        )
        rendered.append(VLESS_NAME)
        groups = render_proxy_groups(stash_config or DEFAULT_STASH_CONFIG)
        lines.append("")
        lines.extend(groups)

    return "\n".join(lines) + "\n", rendered, missing_vless


def atomic_write(path, content):
    parent = path.parent
    parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=".stash-private-", suffix=".tmp", dir=str(parent)
    )
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            fd = -1
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
        tmp_name = None
    finally:
        if fd >= 0:
            os.close(fd)
        if tmp_name is not None:
            try:
                os.unlink(tmp_name)
            except FileNotFoundError:
                pass


def build_parser():
    parser = argparse.ArgumentParser(
        description="从本机 rbw 渲染 Stash 私有节点覆写（输出到仓库外）"
    )
    parser.add_argument(
        "-o",
        "--output",
        default="~/Downloads/stash-private-nodes.stoverride",
        help="输出路径（默认 ~/Downloads/stash-private-nodes.stoverride）",
    )
    parser.add_argument(
        "--stash-config",
        default=None,
        help="公开 Stash 配置路径（默认仓库内 stash/my.yml），仅在写入自用节点时读取 proxy-groups",
    )
    parser.add_argument(
        "--rbw-bin",
        default=None,
        help="rbw 可执行文件（默认取环境变量 RBW_BIN，否则 rbw）",
    )
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    output = Path(args.output).expanduser().resolve()
    try:
        output.relative_to(REPO_ROOT)
    except ValueError:
        pass
    else:
        print(f"错误：拒绝写入仓库目录内：{output}", file=sys.stderr)
        return 2

    rbw_bin = args.rbw_bin or os.environ.get("RBW_BIN") or "rbw"

    try:
        values = collect_values(rbw_bin)
        if not any(is_present(values, key) for key in SUBSCRIPTION_KEYS):
            raise RenderError(
                "缺少可用订阅条目，至少需要以下之一（不存在或为空）："
                + "、".join(SUBSCRIPTION_KEYS)
            )
        stash_config = Path(args.stash_config).expanduser() if args.stash_config else DEFAULT_STASH_CONFIG
        content, rendered, missing_vless = render_override(values, stash_config)
        atomic_write(output, content)
    except RenderError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"错误：写入失败：{exc.strerror or exc}", file=sys.stderr)
        return 1

    if missing_vless:
        print(
            "提示：缺少 VLESS 条目，已省略 proxies 段：" + "、".join(missing_vless),
            file=sys.stderr,
        )
    print(f"已写入：{output}")
    print("已渲染：" + "、".join(rendered))
    return 0


if __name__ == "__main__":
    sys.exit(main())
