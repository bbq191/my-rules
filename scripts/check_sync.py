#!/usr/bin/env python3
"""对比桌面端 mihomo 模板与 Stash 配置，报告策略组 / 规则顺序 / 规则集 URL 的差异；
另外对比 QX 与 Stash 的策略组名称、类型和候选列表（QX 规则来源不同，不比规则）。

用法：
    scripts/check_sync.py [mihomo模板路径]
    默认模板路径：~/Projects/dotfiles/system/etc/mihomo/config.template.yaml

只读、不改文件。退出码 0 表示无差异，1 表示有差异。
"""
import difflib
import os
import sys

try:
    import yaml
except ImportError:
    sys.exit("需要 PyYAML：pip install pyyaml")

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STASH = os.path.join(REPO, "stash", "my.yml")
QX = os.path.join(REPO, "quantumultx", "qx.conf")
DEFAULT_MIHOMO = os.path.expanduser("~/Projects/dotfiles/system/etc/mihomo/config.template.yaml")

# 桌面端专属、不期望同步到 Stash 的规则（前缀匹配）
MIHOMO_ONLY_RULES = (
    "RULE-SET,hotspot_direct",
    "PROCESS-NAME,",
    # 桌面模板里生效的 IP-CIDR 是桌面专属直连，地址不写进公开仓库，
    # 因此仍按 IP-CIDR 前缀跳过，避免把该地址抄进本脚本。
    "IP-CIDR,",
)
# Stash 专属（对齐 QX）：全局丢弃 UDP 443 让 QUIC 回落 TCP，便于 MitM 去广告重写生效；
# 桌面 mihomo 不做 MitM 不需要。
# 不要用 "AND,((NETWORK,UDP),(DST-PORT,443)," 这种过宽前缀：
# AND,((NETWORK,UDP),(DST-PORT,443),(RULE-SET,ai_domain)),REJECT 与 mihomo 共有，
# 列入这里会被误当作 Stash 专属而误报差异。
# 全局规则前缀以 ")" 结尾，ai_domain 规则此处是 ","，不会误剔共有规则。
STASH_ONLY_RULES = (
    "AND,((NETWORK,UDP),(DST-PORT,443))",
    "RULE-SET,blockhttpdns_classical",
)
# 仅 Stash 有的规则集：对齐 QX 屏蔽 HTTPDNS，桌面 mihomo 不同步。
STASH_ONLY_PROVIDERS = {"blockhttpdns_classical"}
# QX 没有的 Stash 策略组（QX 广告直接 reject，没有「其它地区」）
STASH_ONLY_GROUPS = {"其它地区", "Advertising"}
# 桌面 mihomo 的 AI 组首位是自用节点。该节点由 render_stash_private.py
# 写入私有覆写的 proxy-groups，不进公开 stash/my.yml，比较 AI.proxies 时忽略这一项。
MIHOMO_ONLY_AI_PROXY = "美国自用 专线 1"
QX_TYPES = {"static": "select", "url-latency-benchmark": "url-test"}


def load(path):
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def groups(cfg):
    return {g["name"]: g for g in cfg.get("proxy-groups", [])}


def qx_groups(path):
    """解析 QX [policy]，返回 {名称: {type, proxies, interval, tolerance}}。"""
    out, in_policy = {}, False
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line.startswith("["):
                in_policy = line == "[policy]"
                continue
            if not in_policy or not line or line.startswith((";", "#", "//")) or "=" not in line:
                continue
            kind, rest = (x.strip() for x in line.split("=", 1))
            name, *items = (x.strip() for x in rest.split(","))
            kv = dict(x.split("=", 1) for x in items if "=" in x)
            proxies = [x.upper() if x in ("direct", "reject") else x for x in items if "=" not in x]
            out[name] = {
                "type": QX_TYPES.get(kind, kind),
                "proxies": proxies or None,
                "interval": int(kv["check-interval"]) if "check-interval" in kv else None,
                "tolerance": int(kv["tolerance"]) if "tolerance" in kv else None,
            }
    return out


def norm_url(u):
    return (u or "").replace("/refs/heads/", "/")


def main():
    mihomo_path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_MIHOMO
    if not os.path.exists(mihomo_path):
        sys.exit(f"找不到 mihomo 模板：{mihomo_path}")
    m, s = load(mihomo_path), load(STASH)
    diffs = []

    # 1. 策略组
    mg, sg = groups(m), groups(s)
    for name in sorted(set(mg) | set(sg)):
        if name not in mg:
            diffs.append(f"[策略组] 仅 Stash 有：{name}")
            continue
        if name not in sg:
            diffs.append(f"[策略组] 仅 mihomo 有：{name}")
            continue
        a, b = mg[name], sg[name]
        for key in ("type", "proxies", "filter", "include-all", "include-all-providers", "include-all-proxies", "exclude-type", "interval", "tolerance", "lazy", "icon"):
            av, bv = a.get(key), b.get(key)
            if key == "proxies" and name == "AI":
                if isinstance(bv, list) and MIHOMO_ONLY_AI_PROXY in bv:
                    diffs.append("[策略组] 公开 Stash 的 AI.proxies 含自用节点，不应写入 stash/my.yml")
                    continue
                if isinstance(av, list) and av[:1] == [MIHOMO_ONLY_AI_PROXY]:
                    av = av[1:]
            if av != bv:
                diffs.append(f"[策略组] {name}.{key} 不一致\n    mihomo: {a.get(key)}\n    stash : {b.get(key)}")

    # 2. 规则顺序（剔除各自专属规则后逐条比较）
    mr = [r for r in m.get("rules", []) if not r.startswith(MIHOMO_ONLY_RULES)]
    sr = [r for r in s.get("rules", []) if not r.startswith(STASH_ONLY_RULES)]
    if mr != sr:
        body = "\n".join("    " + line for line in
                         difflib.unified_diff(mr, sr, "mihomo", "stash", lineterm="", n=1))
        diffs.append("[规则] 顺序或内容不一致：\n" + body)

    # 3. 规则集 URL
    mp, sp = m.get("rule-providers", {}), s.get("rule-providers", {})
    for name in sorted(set(mp) | set(sp)):
        if name == "hotspot_direct":
            continue
        if name in STASH_ONLY_PROVIDERS and name not in mp:
            # 仅 Stash 有：合规，跳过。若误入 mihomo 则继续往下比对并报错。
            continue
        if name not in mp:
            diffs.append(f"[规则集] 仅 Stash 有：{name}")
        elif name not in sp:
            diffs.append(f"[规则集] 仅 mihomo 有：{name}")
        elif norm_url(mp[name].get("url")) != norm_url(sp[name].get("url")):
            diffs.append(f"[规则集] {name} URL 不一致\n    mihomo: {mp[name].get('url')}\n    stash : {sp[name].get('url')}")

    # 4. QX 策略组（图标、正则写法两边不同，不比）
    if os.path.exists(QX):
        qg = qx_groups(QX)
        for name in sorted(set(qg) | set(sg) - STASH_ONLY_GROUPS):
            if name not in qg:
                diffs.append(f"[QX] 仅 Stash 有策略组：{name}")
                continue
            if name not in sg:
                diffs.append(f"[QX] 仅 QX 有策略组：{name}")
                continue
            a, b = qg[name], sg[name]
            b_proxies = [x for x in b.get("proxies") or [] if x not in STASH_ONLY_GROUPS] or None
            for key, bv in (("type", b.get("type")), ("proxies", b_proxies),
                            ("interval", b.get("interval")), ("tolerance", b.get("tolerance"))):
                if a[key] != bv:
                    diffs.append(f"[QX] {name}.{key} 不一致\n    qx   : {a[key]}\n    stash: {bv}")

    if not diffs:
        print("mihomo 模板、QX 与 Stash 配置一致。")
        return 0
    print("\n".join(diffs))
    print(f"\n共 {len(diffs)} 处差异。")
    return 1


if __name__ == "__main__":
    sys.exit(main())
