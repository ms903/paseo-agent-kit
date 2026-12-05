# paseo-agent-kit

一套面向 **Paseo** 的**通用多 Agent 调度底座 + 可插拔领域扩展包**，兼顾日常软件工程、全栈/前端开发、脚本自动化、数据分析、运维排障、文档/PPT 与 AI 科研训练场景。

## 核心特点

- **纯通用编排核心（`--packs core`）**：不绑定 Git 仓库、不绑定科研或浏览器，内置三档任务分级（`L1 Fast / L2 Lite / L3 Heavy`）、L3 用户强同意门禁与四类停机红线、候选冻结对象独立验收、2 轮返工熔断、Subagent 归档与 Worktree 5 步安全收尾，以及**自主重命名 Session 与 Paseo Workspace**。
- **异构互补与成本倾斜**：
  - 主控：`Gemini 4 Neon (xhigh)`（备 `Carbon high`）—— 负责自然沟通、意图理解、方案仲裁、降噪翻译与收尾统筹；
  - 后端硬契约与独立验收主力：`GPT-6.1 Sol`（编码 `high`，规划与验收 `xhigh`，难活可拉 `max`）；
  - 前端与审美：`Frontend-Gemini`，常规 Neon xhigh，重要视觉 Carbon high；禁止派 GPT 写视觉代码或做审美评判；
  - 极速轻量与试读：`Gemini 4 Hydrogen (high)`；
  - 高杠杆攻坚兜底：`GPT-6.2 Astra (xhigh)`（严格控量）；
  - 实时文献/网络/API 查证：`Grok 4.7 (high)`。
- **可插拔领域扩展包**：
  - `research`（Pack A）：实验预注册、防“数字张冠李戴”持久化结果账本 `results.jsonl`、防数据泄漏校验、HPC Slurm Heartbeat + `sacct` 巡检、出版级科研绘图/写作 Skills；
  - `frontend`（Pack B）：前端审美分工 + `paseo.json` Service 反向代理 + 主控 `browser_*` 截屏验收；
  - `docs`（Pack C）：新鲜读者试读 + 保数字去 AI 腔 + Anthropic 官方可编辑 `pptx`。
- **安全可回滚、零密钥入库**：所有宿主密钥与 `env` 均留在目标机本地；安装器先写 `0600` 事务日志，失败仅回滚本次新增项，不覆盖宿主无关配置或既有实体 Skill 目录。

## 在新机器上一句话安装

对新机器上的任意 Agent 说：

> 克隆我的私有仓库 `git@github.com:ms903/paseo-agent-kit.git` 到本地目录（如 `~/paseo-agent-kit`），严格按里面的 `INSTALL_FOR_AGENT.md` 运行安装与自检脚本（不要擅自修改其他宿主配置），并把脱敏后的校验收据贴给我。

## 手动常用命令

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
python3 scripts/upgrade.py --apply --fetch
# 指定版本
python3 scripts/upgrade.py --apply --to v1.4.1
# 仓库搬迁后修复软链；已有缓存直接复用
python3 scripts/upgrade.py --repair
# 回退最近一次成功安装/升级
python3 scripts/upgrade.py --rollback
```

已有机器更新详见 [Agent 确定性更新步骤](INSTALL_FOR_AGENT.md#在已有机器上更新agent-确定性更新步骤)。目录写受限沙箱执行安装或 `--apply` 必须申请提权写入宿主配置与技能软链；预览不算更新完成。完成后核对收据 `ok == true`、`verify_setup.py` 的 `kitState.kitVersion` 与 `kit.lock.json` 一致，并汇报 `pendingProviders`。

仅需 `paseo + node` 与至少一个 `agy` / `codex` / `grok`。缺失或未配置的可选 Provider 优雅降级，不触发回滚；已就绪 Provider 的角色校验失败仍拒绝。`--apply` 默认尝试拉取并快进当前分支，`--fetch` 要求拉取成功，`--to main` 会对齐远端；预检或终验失败会精确恢复原分支指针和检出状态。

`--packs`、`--install-external-skills`、`--disable-auto-archive` 显式值优先于状态账本；对应 `--no-install-external-skills` / `--no-disable-auto-archive` 可关闭。`--skip-tests` 跳过升级前测试，终验仍强制执行。`--keep-history 5` 控制历史清理，保留日志引用的备份和缓存不会被删除。`--fetch` 是显式网络操作，会写 Git 元数据；不带它的 check/plan 严格零写盘。新安装可加 `install.py --verify` 在终验失败时自动回滚。

状态账本 `~/.paseo/kit-state.json` 和事务记录均为 0600；缓存位于 `~/.paseo/kit-cache/external/<repoHash16>-<commit12>/`。无账本的 v1.0.0 从最新成功收据或已有配置推断。真机执行前先审阅脱敏计划，不输出配置原文或环境变量。

本地实例探测认证依次选择目标地址密码、本地凭据、`PASEO_PASSWORD`。已有本地凭据时不会被无关的环境密码覆盖；只有目标地址无密码且本地凭据不存在时才使用环境密码。
