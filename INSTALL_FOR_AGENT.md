# INSTALL_FOR_AGENT — 唯一确定性安装入口

你正在帮用户部署 `paseo-agent-kit`。**请严格遵守以下确定性步骤，禁止自由发挥或手改宿主 `~/.paseo/config.json` 的无关字段。**

## 硬性安全规则

1. **只执行本仓库提供的确定性脚本**（`scripts/install.py`、`scripts/verify_setup.py`、`scripts/rollback.py`、`scripts/upgrade.py`），不得绕过脚本直接覆盖 `~/.paseo/config.json` 或覆盖宿主已有的实体 Skill 目录。
2. **禁止泄露敏感信息**：绝不打印、回显或提交任何 API Key、Token、`env` 值、认证密码或 `~/.paseo/config.json` 原文。只向用户汇报 `verify_setup.py` 输出的脱敏校验收据。
3. **默认灰度保留旧 Profile**：除非用户明确要求替换旧 Profile，否则必须携带 `--keep-existing-profiles`。
4. **失败即回滚**：若 `install.py` 返回非 0 退出码，脚本会自动按事务日志触发精细回滚；若中断未自动回滚，请运行 `python3 scripts/rollback.py <journal_path>` 后如实汇报错误，不得留半截配置。

## 标准安装流程

### 第 1 步：确认参数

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
- 事务日志路径（用于日后按需精准回滚）

## 在已有机器上更新（Agent 确定性更新步骤）

1. 在已有克隆的仓库根目录执行标准更新（继承既有安装参数、测试目标版本、强制终验）：

   ```bash
   python3 scripts/upgrade.py --apply --fetch
   # 或指定版本
   python3 scripts/upgrade.py --apply --to v1.4.1
   ```

   默认 `--apply` 会尝试拉取 origin 并快进当前分支；默认拉取失败时可离线继续，`--fetch` 则要求拉取成功。`--to main` 也会先拉取并快进本地 main。`--no-fetch` 仅用于明确不联网的更新。预检或终验失败时恢复升级前分支指针及检出状态。
2. **沙箱提权硬规**：执行更新的 Agent 若处于目录写受限沙箱（如 Codex `workspace-write`），运行 `install.py` 或 `upgrade.py --apply` 必须申请提权，以写入宿主 `~/.paseo` 配置及 `~/.codex`、`~/.gemini`、`~/.grok` 技能软链。严禁只跑 `--plan` / `--dry-run` 就宣称更新成功。
3. **完成核对硬规**：确认更新收据 `ok == true`；再执行 `python3 scripts/verify_setup.py --json`，确认其 `ok == true` 且 `kitState.kitVersion` 与仓库 `kit.lock.json` 的 `kitVersion` 一致（当前为 `1.4.1`）。汇报脱敏结果与 `pendingProviders`。

宿主需有 `paseo + node` 及至少一个 Agent CLI（`agy` / `codex` / `grok`）。未安装 CLI 或未配置的可选 Provider 对应角色为 `pending_enable`，列入 `pendingProviders`，不导致整单回滚；零可用 Profile、三侧 Agent CLI 全缺，或已就绪 Provider 的模型/思考档/模式校验失败仍触发回滚。

## v1.4.1 升级与修复

适配 Paseo 0.19.1：公开 Client API 零写盘探测，隔离账号 HOME 自动回溯真实目录，按 daemon.tools / 旧 MCP 配置判断 agentToolsEnabled。Paseo-Lead 与外部 Worker 禁用内置子代理与非守护后台任务；可选 AGY-Orchestrator 保留内部 Planner + Hydrogen Executor 执行闭环；主控派单即收尾。v1.4.1 修复双向实时转向：codex 中途补约束显式用 steer，跑偏用 interrupt；antigravity / grok 即时纠偏必须显式传 `activeTurnBehavior: "interrupt"`，不能相信假阳性 Steering 提示，只有不急后续用 queue。Paseo-Lead 本地只读自查限 <5s 且必传 `WaitMsBeforeAsync: 10000`，意外非守护 task-* 须秒级收口或 `manage_task(Action: "kill")`，防止主会话挂起使用户消息排队。Paseo-Lead 派单收尾后可即时响应插话；AGY-Orchestrator 是单长会话闭环，频繁转向多路子 Agent 时优先选 Paseo-Lead，并确认客户端 Settings → Chat → Send behavior 为 Steer。预览直接打开 localhost 实际端口。详见 docs/DESIGN_v2.8.md。

现在有 **13 个角色 Profile**：Paseo-Lead (Neon / Carbon)、可选 AGY-Orchestrator (Neon / Carbon / Argon)、Neon-Worker、Developer、Frontend-Gemini、Validator、Fast-Worker、Planner-GPT、Specialist-Astra、Researcher-Grok。零新增 Provider，全部使用原生 antigravity / codex / grok；升级自动清理 codex-worker / antigravity-worker / grok-worker，回滚完整恢复。Ultra 20x 下 Neon-Worker 承接长文综合与常规非审美实现，Hydrogen 负责高并发探路；GPT 聚焦硬契约和验收。Planner-Gemini 自动退役清理，回滚可恢复；宿主自定义 Profile 保留。L1 单轻量 Worker、主控直验；L2 按领域路由选 Neon-Worker、Frontend-Gemini 或 Developer，Planner-GPT 与 Validator 按需启用；L3 必须先取得用户明示同意，单 Planner-GPT 挑刺。所有思考档位不变，worktree 默认不开。

审美与前端严禁交给 GPT：凡涉及审美、UI/UX、前端页面/组件/样式/布局/动效、SVG/交互可视化、PPT 视觉版式，一律派 Gemini 侧；常规派 Frontend-Gemini（antigravity/gemini-4-neon，thinkingOptionId: xhigh），重要/核心/高视觉要求任务主控显式升 antigravity/gemini-4-carbon（thinkingOptionId: high），边界清晰的小样式快改可用 Fast-Worker（gemini-4-hydrogen）。常规非审美实现优先 Neon-Worker，后端 API/数据/算法硬契约与复杂修复交 Developer (GPT-6.1 Sol)；前端纯逻辑 TS 状态/单测/构建验证由主控按耦合度灵活决定，可交 Gemini 一气呵成，或按清晰接口拆给 GPT Developer/Validator 跑非视觉逻辑/测试，绝不让 GPT 写 UI 视觉代码或做审美评判。antigravity 当前及可切换账号撞配额时如实报 BLOCKED 交用户拍板，绝不偷偷降级回 GPT 写前端/审美。

Workspace 命名修复：Paseo 自动把截断的用户首句写入 title，因此不再仅等 title 为 null；首轮确立主题即主动改掉截断提示词或任务独占区旧占位名，新建专用区直接传 6–18 字 title。仅保留用户未要求改名的长期共享区人工简短常驻名。`rename_workspace({ title: "<6–18字清晰主题>" })` 省略 workspaceId 即改当前区；跨会话从 state.json 恢复 workspaceId。

```bash
# 看状态与升级差异：默认严格只读，不切换 checkout
python3 scripts/upgrade.py --check --json
python3 scripts/upgrade.py --plan --to v1.4.1 --json
# 执行：测试目标版本、继承既有安装参数、强制终验，失败自动回滚
python3 scripts/upgrade.py --apply --to v1.4.1
# 仓库搬迁后修复软链；已有缓存直接复用
python3 scripts/upgrade.py --repair
# 回退最近一次成功安装/升级
python3 scripts/upgrade.py --rollback
```

`--packs`、`--install-external-skills`、`--disable-auto-archive` 显式值优先于状态账本；对应 `--no-install-external-skills` / `--no-disable-auto-archive` 可关闭。`--skip-tests` 跳过升级前测试，终验仍强制执行。`--keep-history 5` 控制历史清理，保留日志引用的备份和缓存不会被删除。`--fetch` 是显式网络操作，会写 Git 元数据；不带它的 check/plan 严格零写盘。新安装可加 `install.py --verify` 在终验失败时自动回滚。

状态账本 `~/.paseo/kit-state.json` 和事务记录均为 0600；缓存位于 `~/.paseo/kit-cache/external/<repoHash16>-<commit12>/`。无账本的 v1.0.0 从最新成功收据或已有配置推断。真机执行前先审阅脱敏计划，不输出配置原文或环境变量。

本地实例探测认证依次选择目标地址密码、本地凭据、`PASEO_PASSWORD`。已有本地凭据时不会被无关的环境密码覆盖；只有目标地址无密码且本地凭据不存在时才使用环境密码。
