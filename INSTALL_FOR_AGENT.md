# INSTALL_FOR_AGENT — 唯一确定性安装入口

你正在帮用户部署 `paseo-agent-kit`。**请严格遵守以下确定性步骤，禁止自由发挥或手改宿主 `~/.paseo/config.json` 的无关字段。**

## 硬性安全规则

1. **只执行本仓库提供的确定性脚本**（`scripts/install.py`、`scripts/verify_setup.py`、`scripts/rollback.py`、`scripts/upgrade.py`），不得绕过脚本直接覆盖 `~/.paseo/config.json` 或覆盖宿主已有的实体 Skill 目录。
2. **禁止泄露敏感信息**：绝不打印、回显或提交任何 API Key、Token、`env` 值、认证密码或 `~/.paseo/config.json` 原文。只向用户汇报 `verify_setup.py` 输出的脱敏校验收据。
3. **默认灰度保留旧 Profile**：除非用户明确要求替换旧 Profile，否则必须携带 `--keep-existing-profiles`。
4. **失败即回滚**：若 `install.py` 返回非 0 退出码，脚本会自动按事务日志触发精细回滚；若中断未自动回滚，请运行 `python3 scripts/rollback.py <journal_path>` 后如实汇报错误，不得留半截配置。

## 标准安装流程

### 第 1 步：确认参数

三站部署 Astra 6.3 时，逐站执行 `codex --version`，要求 `codex-cli >= 0.177.1`。确认目标站的 Codex 提供 `gpt-6.3-astra`、`auto-review`、`full-access` 及 `high / xhigh / max`。不满足时先报告缺口，不自行升级宿主。只启用其他 Provider 时无须安装 Codex。

根据用户要求确定安装的扩展包组合（`--packs`）：
- 默认轻量通用：`core`
- 全量（含科研、前端与文档/PPT）：`core,research,frontend,docs`

检查用户是否要求关闭 PR 自动归档（防止合并时误删被 `.gitignore` 忽略的产物）：若用户同意或要求，追加 `--disable-auto-archive`。

### 第 2 步：执行幂等安装

在仓库根目录执行：

```bash
python3 scripts/install.py \
  --packs <用户指定的 packs，默认 core> \
  --keep-existing-profiles \
  [--disable-auto-archive] \
  [--install-external-skills]
```

> 说明：脚本均采用 Python 标准库（无额外第三方 pip 依赖）+ 宿主已安装的 Paseo CLI / `@getpaseo/client`。不加 `--install-external-skills` 时只安装本地 Kit 配置与自建 Skills（阶段 1 默认）；加上 `--install-external-skills` 时会严格校验 `kit.lock.json` 中每项外部技能均已锁定精确 `pinnedCommit` 与 `skillSubdir`，未锁定则拒绝安装。

### 第 3 步：执行只读校验

```bash
python3 scripts/verify_setup.py
```

### 第 4 步：向用户汇报脱敏收据

用简明中文向用户汇报以下结果（严禁包含任何密钥/环境变量值）：
- 目标 `PASEO_HOME` 与 Paseo 版本
- 新增/更新的 Worker Providers 与 Profiles（及是否有标记为 `pending_enable` 或 `CORE_NOT_READY` 的项）
- `agentToolsEnabled`（综合 `daemon.tools` 与旧 MCP 开关）、兼容字段 `injectIntoAgents` 与 `daemon.autoArchiveAfterMerge` 当前状态
- 三侧 CLI（Antigravity / Codex / Grok）技能目录软链与发现状态，以及检测到的既有实体 Skill 目录
- AGY settings 目标状态（宿主及隔离账号）、0600 权限、规则完整性与 strict 冲突
- 事务日志路径（用于日后按需精准回滚）

## 在已有机器上更新（Agent 确定性更新步骤）

1. 在已有克隆的仓库根目录执行标准更新（继承既有安装参数、测试目标版本、强制终验）：

   ```bash
   python3 scripts/upgrade.py --apply --fetch
   # 或指定版本
   python3 scripts/upgrade.py --apply --to v2.1.0
   ```

   默认 `--apply` 会尝试拉取 origin 并快进当前分支；默认拉取失败时可离线继续，`--fetch` 则要求拉取成功。`--to main` 也会先拉取并快进本地 main。`--no-fetch` 仅用于明确不联网的更新。预检或终验失败时恢复升级前分支指针及检出状态。
2. **沙箱提权硬规**：执行更新的 Agent 若处于目录写受限沙箱（如 Codex `workspace-write`），运行 `install.py` 或 `upgrade.py --apply` 必须申请提权，以写入宿主 `~/.paseo` 配置及 `~/.codex`、`~/.gemini`、`~/.grok` 技能软链。严禁只跑 `--plan` / `--dry-run` 就宣称更新成功。
3. **完成核对硬规**：确认更新收据 `ok == true`；再执行 `python3 scripts/verify_setup.py --json`，确认其 `ok == true` 且 `kitState.kitVersion` 与仓库 `kit.lock.json` 的 `kitVersion` 一致（当前为 `2.1.0`）。汇报脱敏结果与 `pendingProviders`。

宿主需有 `paseo + node` 及至少一个 Agent CLI（`agy` / `codex` / `grok`）。未安装 CLI 或未配置的可选 Provider 对应角色为 `pending_enable`，列入 `pendingProviders`，不导致整单回滚；零可用 Profile、三侧 Agent CLI 全缺，或已就绪 Provider 的模型/思考档/模式校验失败仍触发回滚。

## v2.1.0 升级与修复

从 v2.0.1 升级时保留 14 个稳定 ID，新增 `kit_orchestrator_astra`、`kit_developer_astra`、`kit_validator_astra`，共 17 个角色。Planner-GPT 和 Specialist-Astra 原地切到 Astra 6.3，Sol 6.1 的 Developer 和 Validator 只更新展示名。

6 个控制面角色与 Contract 都执行 `grill-me`：先自查代码、配置和日志，对真实歧义给出带推荐默认项的紧凑问题。已明确的要求直接推进，契约内常规动作不重复讨批。

安装器自动合并宿主及全部合法隔离 kit-home 的 AGY settings.json，保留用户其他字段和自定义规则。模板管理 `toolPermission: "always-proceed"` + `allowNonWorkspaceAccess: true`，Worker 使用 accept-edits；日常命令/测试 allow，推送/删除/联网安装 ask，危险命令与明确凭据路径 deny。文件规则不等于 shell 沙箱，用户既有更严格规则继续有效。全目标预检拒绝 symlink 和坏 JSON，目标以 0600 原子写入；原文件备份为私密 `.agy-*.bak`。未被外部修改时回滚逐字节还原原权限；有正常后续编辑时仅撤销本次拥有项。`--repair` 自动补齐新账号，`verify_setup.py` 拦截权限/规则漂移与 strict 冲突。

详见 [当前设计](docs/DESIGN_v3.0.md)。真机更新前先看脱敏计划；不要输出配置原文、Token 或环境变量。

```bash
# 看状态与升级差异：默认严格只读，不切换 checkout
python3 scripts/upgrade.py --check --json
python3 scripts/upgrade.py --plan --to v2.1.0 --json
# 执行：测试目标版本、继承既有安装参数、强制终验，失败自动回滚
python3 scripts/upgrade.py --apply --to v2.1.0
# 仓库搬迁后修复软链；已有缓存直接复用
python3 scripts/upgrade.py --repair
# 回退最近一次成功安装/升级
python3 scripts/upgrade.py --rollback
```

`--packs`、`--install-external-skills`、`--disable-auto-archive` 显式值优先于状态账本；对应 `--no-install-external-skills` / `--no-disable-auto-archive` 可关闭。`--skip-tests` 跳过升级前测试，终验仍强制执行。`--keep-history 5` 控制历史清理，保留日志引用的备份和缓存不会被删除。`--fetch` 仅用于执行升级，写 Git 元数据；check/plan/dry-run 严格零写盘，与 `--fetch` 同用会拒绝。新安装可加 `install.py --verify` 在终验失败时自动回滚。

状态账本 `~/.paseo/kit-state.json` 和事务记录均为 0600；缓存位于 `~/.paseo/kit-cache/external/<repoHash16>-<commit12>/`。无账本的 v1.0.0 从最新成功收据或已有配置推断。真机执行前先审阅脱敏计划，不输出配置原文或环境变量。

本地实例探测认证依次选择目标地址密码、本地凭据、`PASEO_PASSWORD`。已有本地凭据时不会被无关的环境密码覆盖；只有目标地址无密码且本地凭据不存在时才使用环境密码。

## v2.1.0 安装后核对

在 `verify_setup.py --json` 的 `kitProfiles` 中核对 17 个角色：

- 6 个控制面：`Paseo-Lead (Astra 6.3 / Neon / Carbon)` 并列主控，另有三个 Solo-AGY 单会话角色。
- 6 个 Codex 叶子：Astra 6.3 主力开发、只读挑刺、独立验收与诊断；Sol 6.1 轻快开发与异构交叉验收。全部 7 个 Codex 角色都必须关闭 `multi_agent_v2`，只有 Astra 主控可用 `full-access`。
- 其余 5 个叶子：Neon-Worker、Fast-Worker、Frontend-Carbon、Frontend-Gemini、Researcher-Grok。

运行时用 `scripts/orch_ctl.py materialize`。Astra 主控默认 `max`，切换模型或显式指定 `max/ultra/persistent` 需用户授权并传 `--user-override`，仍受 `--capabilities` 宿主快照限制。不要把临时升档写回安装配置。

升级前保留原仓库目录，确保回滚恢复的旧技能软链仍可读。验收与交接参考位于已安装的 `paseo-orchestrate/references/`。
