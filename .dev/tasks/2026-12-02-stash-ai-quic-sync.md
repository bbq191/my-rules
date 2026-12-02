# 同步 Stash：AI 域名 QUIC 覆盖目标并回退 TCP

- Task ID: 2026-12-02-stash-ai-quic-sync
- 负责 bot: my-rules
- 状态: verified
- 执行方: box-agent
- 分支: fix/stash-ai-quic-sync（从最新 origin/main 切出）
- 更新时间: 2026-12-02T16:22:50+08:00
- 引用: 无

## 需求原文
> 同意，写任务单。
>
> 讨论结论：dotfiles 的 mihomo 模板已合入「TLS/QUIC 嗅探开启 override-destination，并在 ai_domain 进 AI 组之前拒绝该规则集 UDP/443」。评估后约定：Quantumult X 不改（已有全局 `udp_drop_list = 443`，且无嗅探）。Stash 按等效方案同步，但不要机械照搬、也不要全局丢 UDP 443。先改 `scripts/check_sync.py` 白名单（YouTube / bilibili 的 UDP/443 仍为 Stash-only，ai_domain 这条改为两边共有）；再给 `stash/my.yml` 的 TLS / QUIC 加 `override-destination: true`；在 `DOMAIN-SUFFIX,deepseek.com,国内` 之后、`RULE-SET,ai_domain,AI` 之前加 `AND,((NETWORK,UDP),(DST-PORT,443),(RULE-SET,ai_domain)),REJECT`。用户确认本单之前不要实装。

## 输入
- 背景与硬约束见本仓库 `README.md`、`AGENTS.md`。dotfiles 对应改动已在其 `main`（记录提交 `44cef29`，功能与验收至 `9f900d7`），模板在 box 上的副本：`/home/box/repos/dotfiles/system/etc/mihomo/config.template.yaml`。
- 当前 `stash/my.yml` 的 `sniffer` 已开启，`sniff.HTTP` 有 `override-destination: true`，`sniff.TLS` 与 `sniff.QUIC`（端口 `[443, 8443]`）都没有。规则里已有 DeepSeek 抢先直连，随后是 `RULE-SET,ai_domain,AI`。Stash 已按域名丢弃 YouTube / bilibili 的 QUIC（为 MitM 去广告），有意不全局丢 UDP 443。
- `scripts/check_sync.py` 的 `STASH_ONLY_RULES` 目前用前缀 `AND,((NETWORK,UDP),(DST-PORT,443),` 把所有这类规则视为 Stash 专属。若不先改细白名单，把 ai_domain 这条加进 Stash 后，脚本会剔掉 Stash、留下 mihomo，误报差异。
- 只加「对 ai_domain 拒绝 UDP/443」是不够的：若不先让嗅探结果覆盖目标并按域名重匹配，这条 AND 规则同样可能命中不了。因此必须先（或同时）给 TLS/QUIC 加上 `override-destination: true`。
- 本单只改本仓库；不调用用户本机，不改 Quantumult X，不改 dotfiles。

## 涉及文件
- `.dev/tasks/2026-12-02-stash-ai-quic-sync.md`（本任务单；状态与结果由包装器回填）
- `scripts/check_sync.py`（修改：把 Stash 专属 UDP/443 白名单改细，并写明原因）
- `stash/my.yml`（修改：TLS/QUIC 增加 `override-destination: true`；在 DeepSeek 直连之后、ai_domain 进 AI 组之前插入对该规则集 UDP/443 的 REJECT）
- `README.md`（修改：同步「关键设计决策」里 Stash 丢弃 QUIC 的说明，并视需要补一句 TLS/QUIC 与 mihomo 对齐覆盖目标；不要另开长文）

## 约束
- 不做：
  - 不修改 `quantumultx/` 下任何文件（含 `qx.conf`），不改 QX 的 `udp_drop_list`
  - 不做全局「所有 UDP/443 一律拒绝」
  - 不把 DeepSeek 的抢先直连去掉或后移
  - 拒绝 QUIC 只用 `REJECT`，不要用 `REJECT-DROP`
  - 不改策略组、订阅占位符、广告/游戏等其他规则集，不改 YouTube / bilibili 那三条现有 AND 规则的内容与位置
  - 不调用用户本机，不合并，不 force-push，不改默认分支
  - 全仓新增内容、注释、文档、提交说明不得出现共同作者署名，不写代码助手或二审工具名；不提交二审回执文件
- 只在上面的分支工作；不合并；不改「涉及文件」以外的文件，确需改时写进「结果 → 偏离」
- 提交信息用中文，`feat:` / `fix:` / `docs:` / `chore(scope):` 前缀 + 正文，不加共同作者署名；接单、任务单结果、审查结论提交带 `[skip-notify]`
- 不读密钥、`.env`、`auth*`、订阅真实地址
- 风险点：`sniffer` 块及 `override-destination` 在官方 Stash 文档中没有记载，加上后客户端可能忽略未知键；即便如此也应与 mihomo 对齐。真机是否不再按 IP 误匹配，由用户最终验收，本单只做配置与同步检查。

## 分步任务

1. [ ] 改 `scripts/check_sync.py` 的 `STASH_ONLY_RULES`
   - 去掉过宽的前缀 `AND,((NETWORK,UDP),(DST-PORT,443),`。
   - 改为只匹配现有三条 MitM 去广告规则（可用完整规则字符串或足够精确、不会误伤 ai_domain 那条的前缀），即：
     - `AND,((NETWORK,UDP),(DST-PORT,443),(DOMAIN-SUFFIX,googlevideo.com))`
     - `AND,((NETWORK,UDP),(DST-PORT,443),(DOMAIN,youtubei.googleapis.com))`
     - `AND,((NETWORK,UDP),(DST-PORT,443),(DOMAIN-SUFFIX,bilibili.com))`
   - 注释写明：这三条仍为 Stash 专属（桌面 mihomo 不做 MitM，不需要）；`AND,((NETWORK,UDP),(DST-PORT,443),(RULE-SET,ai_domain)),REJECT` 与 mihomo 共有，不得列入 Stash-only。
   - 比较逻辑（`startswith` 等）保持现有风格即可，不要重写整个脚本。

2. [ ] 改 `stash/my.yml` 的 `sniffer`
   - 仅在 `sniff.TLS` 与 `sniff.QUIC` 上增加 `override-destination: true`。
   - 端口列表保持 `[443, 8443]`。不要改 `HTTP` 或其他 sniffer 项，不要新增 `parse-pure-ip` 等未约定字段。

3. [ ] 改 `stash/my.yml` 的 `rules`
   - 在 `DOMAIN-SUFFIX,deepseek.com,国内` 之后、`RULE-SET,ai_domain,AI` 之前插入恰好一行：
     `- AND,((NETWORK,UDP),(DST-PORT,443),(RULE-SET,ai_domain)),REJECT`
   - 保留其上方 DeepSeek 相关注释；为本行补一句简短注释：AI 域名走 QUIC 时，若不覆盖目标会按 IP 误匹配；拒绝其 UDP/443，让客户端回退 TCP。不要用全局丢弃的表述。
   - 若含正则必须用单引号；本行无正则。用带 PyYAML 的解释器做 `yaml.safe_load`，须成功。

4. [ ] 更新 `README.md`
   - 「关键设计决策」表中「Stash 按域名丢弃 QUIC」一行：保留「只对需要 MitM 的 googlevideo.com / youtubei.googleapis.com / bilibili.com 丢 UDP 443、避免全局丢弃误伤国内 HTTP/3 与游戏」；补上「另对 `ai_domain` 的 UDP 443 使用 `REJECT`（与 mihomo 相同），促使回退 TCP，且 TLS/QUIC 嗅探开启 `override-destination`，以免嗅探到域名后仍按 IP 匹配」。不要另开长文，不要改 QX 相关行的既有结论。

5. [ ] 自检
   - 用带 PyYAML 的解释器跑同步检查，必须指向 box 上已含 mihomo 对应改动的模板（不要用默认的 `~/Projects/dotfiles/...`，box 上应使用 `/home/box/repos/dotfiles/system/etc/mihomo/config.template.yaml`）。例如：
     `/home/box/venv-yaml/bin/python scripts/check_sync.py /home/box/repos/dotfiles/system/etc/mihomo/config.template.yaml`
     若该解释器不存在，改用已安装 PyYAML 的解释器，命令写入「结果」。退出码必须为 0。
   - `yaml.safe_load` 校验 `stash/my.yml` 通过。
   - 确认未改 `quantumultx/`，未全局拒绝 UDP/443，DeepSeek 规则仍在 ai_domain 的 REJECT 与 AI 组之前。

6. [ ] 填「结果」，状态改为 done，推送分支（`[skip-notify]`）

## 验收标准
- [ ] `sniff.TLS`、`sniff.QUIC` 均有 `override-destination: true`，端口仍为 `[443, 8443]`
- [ ] `ai_domain` 的 UDP/443 在进入 AI 组之前被 `REJECT`（不是 `REJECT-DROP`）；`deepseek.com` 仍在该条之前走「国内」
- [ ] `STASH_ONLY_RULES` 只覆盖 YouTube / bilibili 三条，不再用会误伤 ai_domain 的过宽前缀
- [ ] 对上述 mihomo 模板路径跑 `scripts/check_sync.py`，退出码为 0
- [ ] `README.md` 与配置说法一致
- [ ] 未改 Quantumult X，未全局拒绝 UDP/443，未改策略组或订阅占位符
- [ ] 「不做」的事确实没做

## 交付物
代码提交到上面的分支并推送；「结果」填好；状态改为 done 或 blocked。不合并。真机是否不再按 IP 误匹配，由用户最终验收。

## 给执行方的指令
box（`box-agent`）用 `oc-exec /home/box/repos/my-rules .dev/tasks/2026-12-02-stash-ai-quic-sync.md --push`：状态、结果和推送由包装器处理，执行器只按「分步任务」改代码并跑验收命令。`--push` 时提交信息带 `[skip-notify]`，只发唤醒 B（不发唤醒 A）。不要标 verified，不要合并。从最新 `origin/main` 切出 `fix/stash-ai-quic-sync`，不要信可能过期的本地 main。

## 结果
- 执行方 / 开始–结束时间：box-agent（oc-exec） / 2026-12-02T16:15:34+08:00–2026-12-02T16:16:08+08:00
- base..head：`c92981b06684aea56fda7965de7d843a0abffa0c..8e8244265f50ddfebb451b41a7c6230b0d7948ac`
- 提交：
  | 提交号 | 说明 |
  |---|---|
  | f77648a | chore: 开始执行任务单 2026-12-02-stash-ai-quic-sync [skip-notify] |
  | 8e82442 | fix(stash): AI 域名 QUIC 覆盖目标并回退 TCP [skip-notify] |
- 改动文件：`.dev/tasks/2026-12-02-stash-ai-quic-sync.md`,`README.md` `scripts/check_sync.py`,`stash/my.yml`
- 测试：包装器未代跑验收命令，由负责 bot 按任务单核对
- 遇到的问题：无
- 偏离：无
- 新建文件（线索）：无
- 未完成：无
- 运行记录：`/home/box/oc-runs/2026-12-02-stash-ai-quic-sync-20261202-161534.json`
- 日志：`/home/box/oc-runs/2026-12-02-stash-ai-quic-sync-20261202-161534.log`
- 用时：实际运行 0.6 分钟（墙钟 34s / 实际运行 34s；超时按实际运行计）

## 审查
- 验收：通过（2026-12-02）。`stash/my.yml` 中 `sniff.TLS`、`sniff.QUIC`（约 14–19 行）已加 `override-destination: true`，端口仍为 `[443, 8443]`，未改 HTTP 或其他 sniffer 项。`DOMAIN-SUFFIX,deepseek.com,国内` 之后、`RULE-SET,ai_domain,AI` 之前（约 342–345 行）插入对该规则集 UDP/443 的 `REJECT`（不是 `REJECT-DROP`，也不是全局拒绝）。`scripts/check_sync.py` 的 `STASH_ONLY_RULES` 已改为只覆盖 googlevideo.com / youtubei.googleapis.com / bilibili.com 三条，注释写明 ai_domain 那条与 mihomo 共有。`README.md` 设计决策表已同步。核对：`/home/box/venv-yaml/bin/python scripts/check_sync.py /home/box/repos/dotfiles/system/etc/mihomo/config.template.yaml` 退出码 0；`yaml.safe_load` 校验 `stash/my.yml` 通过；未改 `quantumultx/`。已去掉结果栏中不应入库的执行说明字段。执行时 `--push` 因 Git 凭据未注入失败，由负责 bot 首次推送到远端分支，不是再次改写代码。
- 二审：待独立复核。
- 合并：已合并 `ab859c9132030a7efadc691a7996f4b9ceee2427`。用户于 2026-12-02 确认 iOS 上更新 Stash 后 AI 域名不再按 IP 误匹配，标为 verified。
