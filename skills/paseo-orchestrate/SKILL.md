---
name: paseo-orchestrate
description: 通用 Paseo 多 Agent 主控编排 SOP。用于复杂开发、全栈、脚本、分析、运维或科研项目的三档分级、按需需求对齐、单一权威计划(plan_rev)、多模型 Worker 派发、问答/审批收敛、冻结对象独立验收、自主命名与 5 步安全归档。
---

# Paseo 通用多 Agent 编排 SOP（Core）

> 适用范围：纯通用核心，不绑定 Git、科研或浏览器。遇到对应领域任务时按需加读 `pack-research`、`pack-frontend` 或文档/PPT 技能。

## 1. 任务分级与按需需求对齐

收到任务先用 2–3 句话说明判级与理由，用户随时可覆盖：

| 档位 | 适用场景 | 需求对齐（按需，不设死板轮数） | 规划与验收路径 |
|---|---|---|---|
| **Quick** | 单脚本/单组件小修、只读查日志、改配置、单点 Bug 修复 | 已清晰则零追问直干；有缺口只补问缺口 | 免外部 Planner → `Fast-Worker` 或 `Developer` → 快验或主控直验（凡快手/Astra 改过交付物，须另一新会话验收） |
| **Standard** | 新增业务功能、多文件重构、常规数据分析/出图、运维变更 | 聚焦边界与验收口径，明确不凑题、有歧义就问透 | 主控起草计划（仅真实设计分歧或高回归风险时拉 `Planner-GPT` 复核）→ `Developer` → `Validator` 隔离实测 |
| **Deep** | 复杂系统/新架构、跨模块大重构、完整应用、重要实验设计、疑难排障 | 深度按需 `/grill-me` 直到目标/边界/约束清零，冻结 `01-spec.md`（**门禁 1**） | 主控保持中立，背靠背派 `Planner-Gemini` + `Planner-GPT`（极难才升 Astra）→ 合成带 `plan_rev` 的权威计划（**门禁 2**）→ 执行 → `Validator` 深度验收 |

## 2. 自主命名 Session 与 Workspace

- **Workspace（严格使用 `rename_workspace({ workspaceId, title })`）**：新建专用 worktree/workspace 时直接设清晰 `title`（6–18 字）；已有 workspace **默认保留已有显式 `title`**，仅当本任务明确拥有该 workspace 且当前显式 `title` 为空（`null`），或用户明确要求时才补名/改名。跨会话恢复一律从 `state.json` 读 `workspaceId`。**防侧边栏空壳项目污染铁律**：为 Validator（`/tmp/paseo-verify-...`）或 Researcher-Grok（独立空目录）调用 `create_workspace(isolation: "local", path: "/tmp/...")` 时，**必须显式传入当前已有项目的 `projectId`（从 `list_workspaces` 获取）并配合 `background: true`**，避免 Paseo 0.18.1 自动在侧边栏注册新的顶层 Project 并在 `archive_workspace` 后残留空壳。
- **Session（`update_agent({ agentId, name })`）**：读 `$PASEO_AGENT_ID` 定位自身（缺失则静默跳过）；在主题确立与关键阶段转换（如 `(待确认)` / `(长任务监控中)` / `(待收尾)`）优先更新自己的 Session 名；派生子 Agent 统一加角色前缀（`[Plan-Gemini]` / `[Plan-GPT]` / `[Dev]` / `[Verify]` / `[Research]`）。

## 3. 持久化黑板与单一权威计划（`plan_rev`）

- **黑板位置（主控单写）**：Git 任务放在持久主 checkout 下的 `<source-checkout>/.paseo-runs/<YYYYMMDD>-<slug>/`，用 `git rev-parse --git-path info/exclude` 精确找到共享 `info/exclude` 写入 `.paseo-runs/` 忽略；非 Git 任务放独立持久目录（如 `<task-dir>/.paseo-runs/<slug>/` 或 `~/.paseo/runs/<slug>/`）。
- **一份权威计划、两层阅读**：`03-final-plan.md` **顶部**为 1–2 屏内可 2 分钟拍板的人类决策版（30 秒 4 句速览 + 必要 Non-Goals + 实质分歧/重大决策表 + 3–7 步意图化步骤 + 带编号 `AC-*` 的人类预期结果 + 明确拍板点），**下方**为详细任务与接口规格；与 `04-verify-plan.md` 共用 `plan_rev`（如 `rev-1`）。
- **门禁 2 锁死**：用户明确批准后将 `approved_plan_rev` 写入 `state.json`（Deep 档即使待拍板问题为 0 亦须等用户明示批准）。凡改变范围、外部行为、共享接口、指标口径、费用预算或 Non-Goals，必须递增 `plan_rev`、同步更新顶部摘要并重新取得批准。

## 4. 派发子 Agent 铁律（Paseo 0.18.1 精确映射）

1. 派工前调用 `list_profiles`，按**稳定 Profile ID（`kit_*`）+ 期望 Provider** 选人，避免误撞同名旧 Profile。
2. 显式映射字段传入 `create_agent`（无 `profile` 参数）：
   - `provider`: `<profile.provider>/<profile.model>`
   - `settings.modeId`: `<profile.modeId>`（缺失则省略）
   - `settings.thinkingOptionId`: `<profile.thinkingOptionId>`
   - `settings.features`: `<profile.options>`（**通用 ACP 必含 `auto_accept: false`**；Codex Worker 必含 `plan_mode: false, service_tier: "default", features: { multi_agent_v2: false }`；`Planner-GPT` 必含 `sandbox_mode: "read-only"`）
   - `settings.systemPrompt`: `<profile.systemPrompt>`
3. **通用 ACP 双保险**：Paseo 0.18.1 通用 ACP（`antigravity-worker` / `grok-worker`）不转发 `systemPrompt`，派发时**必须将角色边界、可写范围、停止条件与回报格式直接内联进 `initialPrompt`**，并引用 `approved_plan_rev` 与绝对路径。
4. 并发上限：同时活跃写者/调研 Worker 控制在 3–5 以内；所有跨模型/跨 worktree 并行统一由主控派发，禁止 Worker 二级调用 `create_agent`。
5. **Codex Worktree 提交提示**：Codex `workspace-write` 沙箱将位于主仓 `.git/worktrees/<slug>` 的元数据目录挂载为只读；在 `auto-review` 模式下派发 worktree 内的写代码任务时，应在任务包中说明本地 `git add / git commit / git merge` 需使用 `sandbox_permissions="require_escalated"` 经 `auto-review` 审核执行，避免首次提交因只读 `.git` 误报 `BLOCKED`。

## 5. 统一三态决策、权限审批与 2 轮熔断

- **`NEED_DECISION`**：有事实、有可行选项需取舍。**不改变已批准承诺、授权范围与资源预算**的事项由主控自主拍板，记入 `rulings.md`（注明 `plan_rev`）后用 `send_agent_prompt`（默认 `queue`，绝不把必达约束走 `steer`）续推；触及承诺/边界/预算的升级用户。多分支并行时仅暂停受影响分支。
- **`BLOCKED`**：当前无法继续。SHA/派工错配先由主控纠正派工；**已获明确授权的动作不因动作类别二次打扰用户**；未授权高危动作或核心假设崩塌立即上报用户。
- **真实权限事件**：`list_pending_permissions` 返回本 daemon 全部 Agent 请求，必须严格核对本任务的 `agentId` + `requestId` + 请求类型 + 实际动作语义，再用 `respond_to_permission` 精准放行或拒绝，绝不仅凭“在工作区内发起”就自动批准。
- **2 轮熔断**：首轮验收 `FAIL` → 原执行会话修复 1 次 → 第 2 次验收同一问题仍 `FAIL` 立即熔断。冻结资源下可稳定复现的 OOM 计入实现失败；仅队列抢占/硬件不可用/缺权限记 `INFRA_FAIL` / `BLOCKED`（不扣返工次数）。熔断后按根因修订计划、单次升 `Specialist-Astra`（每题限 1 次，写明唯一问题与停止条件）或汇报用户。

## 6. 冻结对象隔离验收与 5 步安全归档

- **代码类验收**：从已提交的冻结 `candidate_sha` 建干净只读校验 checkout；将 Validator 可写 `cwd` 设为 `/tmp/paseo-verify-<task>-<shortsha>/`（候选源码与共享输入在可写目录之外）；强制核对 `HEAD == candidate_sha`、`status --porcelain` 为空、实际模块导入路径落在校验目录，任一不匹配立即报 `BLOCKED`；审查 diff 显式对比 `<base_sha>..<candidate_sha>`，不采信实现者自我辩解。
- **非代码/运维类验收**：分别冻结文件路径 + SHA-256 哈希 + 渲染产物，或目标环境 + 授权动作 + 前后状态，不强求 Git 提交。
- **日志交接**：`notifyOnFinish` 超 4,000 字符截断，`get_agent_activity` 工具输出有截断；归档前主控必须把验收报告引用的持久化完整日志转存至黑板 `evidence/`。
- **Subagent 归档**：一次性 Planner / Researcher / 快验 / Astra 诊断在收齐证据入黑板后即 `archive_agent`；待返工 Developer 与待复测 Validator 有界保留空闲（`PASS` 或熔断即归档）；主控最后归档（先逐个清完跨 worktree 与开标签子 Agent，防解绑成孤儿）；已归档是终态，严禁再发消息。
- **Worktree / Workspace 5 步收尾**：① 唯一保留产物从源头外置或提前停写交接，核查含排队/数组任务在内的远端作业全路径；② 单分支目标前移或多分支冲突一律先在**独立集成分支**合成并跑完整终验；③ 获用户许可后更新目标分支，在 `state.json` 记明实际合入 SHA 与分支去向（`merged` / `kept` / `abandoned`）；④ 共享主工作区只调 `archive_agent`；专用 worktree 归档前必先调 `list_workspaces(includeBackground: true)` 查无共享引用（防 `teardown` 误停共享服务）再调 `archive_workspace`；⑤ 检查 `removedDirectory` 及 `git worktree list`，外部已自动归档报 `Workspace not found` 时核对持久产物即可。
