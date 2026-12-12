# paseo-agent-kit

一套面向 **Paseo** 的**通用多 Agent 调度底座 + 可插拔领域扩展包**，兼顾日常软件工程、全栈/前端开发、脚本自动化、数据分析、运维排障、文档/PPT 与 AI 科研训练场景。

## 核心特点

- **编排核心（`--packs core`）**：按授权、写域和证据分配工作。小改动由同一作者持续迭代，正式交付冻结候选，由独立验收者核实结果。
- **17 个角色，按任务选择**：
  - 多人协作：`Paseo-Lead (Astra 6.3 / Neon / Carbon)` 三个并列主控，默认思考档分别为 `max / xhigh / high`。单会话闭环选 `Solo-AGY (Neon / Carbon / Argon)`，不同时运行两套控制面。
  - 后端与验收：Astra 6.3 主力开发（Developer，high）、只读挑刺（Planner-GPT）、独立验收（Validator）与疑难诊断（Specialist-Astra，后三者 xhigh）。Sol 6.1 保留轻快开发（Developer，high）与异构交叉验收（Validator，xhigh）。
  - 视觉与 PPT：Frontend-Carbon 定首轮母版，Frontend-Gemini 做常规实现和迭代。GPT 主控必须跨模型派单，不写视觉代码、不做审美裁决。
  - 通用实现和中文文档交 Neon-Worker，小改与试读交 Fast-Worker，来源核查交 Researcher-Grok。
- **可插拔领域扩展包**：
  - `research`（Pack A）：实验预注册、防“数字张冠李戴”持久化结果账本 `results.jsonl`、防数据泄漏校验、HPC Slurm Heartbeat + `sacct` 巡检、出版级科研绘图/写作 Skills；
  - `frontend`（Pack B）：前端审美分工 + `paseo.json` Service 反向代理 + 主控 `browser_*` 截屏验收；
  - `docs`（Pack C）：新鲜读者试读 + 保数字去 AI 腔 + Anthropic 官方可编辑 `pptx`。
- **安全可回滚、零密钥入库**：所有宿主密钥与 `env` 均留在目标机本地；安装器先写 `0600` 事务日志，失败仅回滚本次新增项，不覆盖宿主无关配置或既有实体 Skill 目录。

## 在新机器上一句话安装

对新机器上的任意 Agent 说：

> 克隆我的私有仓库 `git@github.com:ms903/paseo-agent-kit.git` 到本地目录（如 `~/paseo-agent-kit`），严格按里面的 `INSTALL_FOR_AGENT.md` 运行安装与自检脚本（不要擅自修改其他宿主配置），并把脱敏后的校验收据贴给我。

## 手动常用命令

三站启用 Astra 6.3 前，逐站执行 `codex --version`，确认 `codex-cli >= 0.177.1`，再核对宿主模型与思考档。未启用 Codex 的机器仍可使用其他可用 Provider。

在仓库根目录执行（纯 Python 标准库，无第三方 pip 依赖，需宿主已安装 Paseo CLI / `@getpaseo/client`）：

```bash
# 仅装通用核心（保留宿主已有旧 Profile 供灰度过渡）
python3 scripts/install.py --packs core --keep-existing-profiles

# 安装全套（通用核心 + 科研/前端/文档扩展包），同时关闭 PR 自动强删 worktree
python3 scripts/install.py \
  --packs core,research,frontend,docs \
  --keep-existing-profiles \
  --disable-auto-archive

# 只读自检
python3 scripts/verify_setup.py

# 按事务日志精准回滚某次安装
python3 scripts/rollback.py ~/.paseo/kit-receipts/<timestamp>.journal.json
```

## v2.1.0 升级与修复

从 v2.0.1 升级时保留 14 个稳定 ID，新增 `kit_orchestrator_astra`、`kit_developer_astra`、`kit_validator_astra`，共 17 个角色。Planner-GPT 和 Specialist-Astra 原地切到 Astra 6.3，Sol 6.1 的 Developer 和 Validator 只更新展示名。

6 个控制面角色与 Contract 都执行 `grill-me`：先自查代码、配置和日志，对真实歧义给出带推荐默认项的紧凑问题。已明确的要求直接推进，契约内常规动作不重复讨批。

安装器自动合并宿主及全部合法隔离 kit-home 的 AGY settings.json，保留用户其他字段和自定义规则。模板同时管理 `toolPermission: "always-proceed"`、`allowNonWorkspaceAccess: true` 与 `permissions.allow/ask/deny`，保留用户显式 `strict` 并在自检拦截。Worker 使用 `accept-edits`，任务契约限定操作范围；细粒度权限启用时，日常命令/测试 allow，推送/删除/联网安装 ask，危险命令与明确凭据路径 deny，用户既有更严格规则继续有效。文件规则不等于 shell 沙箱。全目标预检拒绝 symlink 和坏 JSON，目标以 0600 原子写入；原文件备份为私密 `.agy-*.bak`。未被外部修改时回滚逐字节还原原权限；有正常后续编辑时仅撤销本次拥有项。`--repair` 自动补齐新账号，`verify_setup.py` 拦截权限/规则漂移与 strict 冲突。

详见 [当前设计](docs/DESIGN_v3.0.md)。真机更新前先看脱敏计划；不要输出配置原文、Token 或环境变量。

```bash
# 看状态与升级差异：默认严格只读，不切换 checkout
python3 scripts/upgrade.py --check --json
python3 scripts/upgrade.py --plan --to v2.1.0 --json
# 执行：测试目标版本、继承既有安装参数、强制终验，失败自动回滚
python3 scripts/upgrade.py --apply --fetch
# 指定版本
python3 scripts/upgrade.py --apply --to v2.1.0
# 仓库搬迁后修复软链；已有缓存直接复用
python3 scripts/upgrade.py --repair
# 回退最近一次成功安装/升级
python3 scripts/upgrade.py --rollback
```

已有机器更新详见 [Agent 确定性更新步骤](INSTALL_FOR_AGENT.md#在已有机器上更新agent-确定性更新步骤)。目录写受限沙箱执行安装或 `--apply` 必须申请提权写入宿主配置与技能软链；预览不算更新完成。完成后核对收据 `ok == true`、`verify_setup.py` 的 `kitState.kitVersion` 与 `kit.lock.json` 一致，并汇报 `pendingProviders`。

仅需 `paseo + node` 与至少一个 `agy` / `codex` / `grok`。缺失或未配置的可选 Provider 优雅降级，不触发回滚；已就绪 Provider 的角色校验失败仍拒绝。`--apply` 默认尝试拉取并快进当前分支，`--fetch` 要求拉取成功，`--to main` 会对齐远端；预检或终验失败会精确恢复原分支指针和检出状态。

`--packs`、`--install-external-skills`、`--disable-auto-archive` 显式值优先于状态账本；对应 `--no-install-external-skills` / `--no-disable-auto-archive` 可关闭。`--skip-tests` 跳过升级前测试，终验仍强制执行。`--keep-history 5` 控制历史清理，保留日志引用的备份和缓存不会被删除。`--fetch` 仅用于执行升级，写 Git 元数据；check/plan/dry-run 严格零写盘，与 `--fetch` 同用会拒绝。新安装可加 `install.py --verify` 在终验失败时自动回滚。

状态账本 `~/.paseo/kit-state.json` 和事务记录均为 0600；缓存位于 `~/.paseo/kit-cache/external/<repoHash16>-<commit12>/`。无账本的 v1.0.0 从最新成功收据或已有配置推断。真机执行前先审阅脱敏计划，不输出配置原文或环境变量。

本地实例探测认证依次选择目标地址密码、本地凭据、`PASEO_PASSWORD`。已有本地凭据时不会被无关的环境密码覆盖；只有目标地址无密码且本地凭据不存在时才使用环境密码。

## v2.1.0 的确定性协作门禁

需要派工参数时先物化模板，避免手拼 options 层级：

```bash
python3 scripts/orch_ctl.py materialize --profile kit_developer_astra --json
python3 scripts/orch_ctl.py freeze --ledger /tmp/task-ledger --plan-rev r1 --checkout /path/to/clean-checkout --json
python3 scripts/orch_ctl.py status --ledger /tmp/task-ledger --plan-rev r1 --checkout /path/to/clean-checkout --json
```

Astra 主控的模板默认 `max` 可直接物化。切换模型或通过 `--override-thinking` 指定 `max/ultra/persistent`，须先获用户授权并传 `--user-override`。用 `--capabilities` 提供宿主快照，授权不能绕过宿主能力限制。叶子切换到 Astra 或 Neon 仍使用叶子权限，不继承主控的 `full-access`。

`record-verdict` 绑定冻结候选与唯一 receipt-id；只有 validator/ci 可签 PASS。
`monitor-check` 只在异常、终态或新里程碑返回 shouldWakeLead，普通 running 采样仅写日志。
完整命令参数见各子命令 `--help`。三层证据为 preview_ok、provisional_metrics_ok 与 release_ok；作者提交不等于独立放行。
