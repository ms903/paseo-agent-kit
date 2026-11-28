# 基于 Paseo 的通用多 Agent 调度架构设计方案（v2.5）

> **核心定位**：一套**普适于软件工程、全栈/前端开发、脚本自动化、数据分析、运维排障、文档/PPT 与 AI 科研**的 Paseo 多 Agent 编排体系。
> **架构形态**：**「纯通用编排核心（`--packs core`）+ 可插拔领域扩展包（Pack A 科研/ML · Pack B 前端/UI · Pack C 文档/PPT）」**。
> **多轮独立审计记录**：设计稿与配置模板已经过 **`GPT-6.2 Astra (max)`** 两轮 Paseo `0.18.1` 运行时源码级审查 + **`Grok 4.7 (high)`** 跨生态调度实践调研 + 全新上下文 **`GPT-6.1 Sol (max)`** 独立复审；v2.5 已逐条闭环所有审查中发现的 P0/P1 问题（待进入阶段 1 端到端实测验证运行时模型、沙箱、权限与回滚链路）。

---

## 1. 一页速览：五条普适原则与架构全景

### 1.1 五条普适原则

1. **纯通用核心 + 领域按需挂载**：`--packs core` 完全独立，不绑死 Git、科研或浏览器，能干净完成从代码开发到查日志、写文档、运维排障的任意任务；科研预注册、前端浏览器截图、学术绘图/PPT 均作为可选领域包按需激活。
2. **星型主控 + 持久化黑板 + 单写者**：仅由 `Orchestrator` 派发与协调 Paseo Subagent，阶段 1 默认关闭有写权限 Worker 的原生多代理派发；任务账本与裁决落盘在生命周期长于临时 worktree 的持久位置，由主控单写。
3. **异构互补 + 成本倾斜**：`Gemini 4 Neon` 负责自然沟通、需求对齐、方案仲裁与降噪翻译；`GPT-6.1 Sol`（编码 `high`、规划与独立验收 `xhigh`，难活可升 `max`）承担绝大多数工程与审查重担；`Gemini 4 Hydrogen (high)` 负责边界清晰的快活与试读；`GPT-6.2 Astra (xhigh)` 严控在少数高杠杆疑难攻坚与高风险终审；`Grok 4.7 (high)` 专职外部实时证据查证。
4. **单一权威计划 + 冻结验收对象 + 绝不先改主干**：人类决策版摘要与机器执行细节属于同一份带 `plan_rev` 版本号的权威计划，杜绝门禁 2 漂移；Validator 在独立只读隔离环境核验冻结对象（不匹配即停机拒出 `PASS`）；涉及合入一律先在独立集成分支终验后再更新目标分支。
5. **收尾闭环防丢产物 + 事务级精细回滚**：Subagent 与 worktree 严格按“产物外置/查引用 → 独立集成终验 → 拷贝日志入持久黑板 → 精准归档 → 核验残留”收尾；私有仓库安装器写前置 `0600` 事务日志，失败仅撤销本次归属项，绝不损毁宿主配置或既有实体目录。

### 1.2 架构全景图

```mermaid
flowchart TD
    U["用户（唯一沟通入口）"] <-->|"Grill-me 对齐 / 门禁拍板 (plan_rev) / 人话交付"| O["Orchestrator 通用主控\n内置 antigravity / gemini-4-neon xhigh\n(备 gemini-4-carbon high)"]

    L[("持久化黑板 (主控单写)\n持久目录/.paseo-runs/task-slug/\nstate.json(approved_plan_rev) · 01-spec · 03-final-plan · evidence/")]
    O <-->|"任务账本 / 崩溃恢复"| L

    O -.->|"按需外部实时查证"| R["Researcher-Grok\ngrok-worker (ACP) / grok-4.7 high\nauto_accept=false · 独立空目录"]

    subgraph P["阶段 2: 分层规划 (不改目标, 主控单写 02a/02b)"]
        PG["Planner-Gemini\nantigravity-worker (ACP) / gemini-4-carbon high\nauto_accept=false"]
        PT["Planner-GPT\ncodex-worker / gpt-6.1-sol xhigh\nsandbox=read-only · multi_agent_v2=false"]
    end

    O -->|"Deep 档背靠背派发\n(Standard 有分歧再派 GPT 复核)"| PG
    O -->|"内联冻结规格 + 绝对路径"| PT
    PG -->|"返回方案 → 主控写 02a"| O
    PT -->|"返回方案 → 主控写 02b"| O

    subgraph E["阶段 3: 分层执行 (单写者按需 Worktree, 禁 Paseo 编排与原生派发)"]
        D["Developer 主力\ncodex-worker / gpt-6.1-sol high\nmulti_agent_v2=false (难活升 xhigh/max)"]
        F["Fast-Worker 快手\nantigravity-worker (ACP) / gemini-4-hydrogen high\nauto_accept=false"]
        S["Specialist-Astra 兜底\ncodex-worker / gpt-6.2-astra xhigh\nmulti_agent_v2=false (严控额度)"]
    end

    O -->|"派发任务包 (引用 approved_plan_rev)"| D
    O -->|"轻量/快速任务"| F
    O -.->|"复现且卡死/硬核算法升级"| S
    D -->|"NEED_DECISION / BLOCKED / 权限事件 / 冻结交付对象"| O

    subgraph V["阶段 4: 绑定冻结对象的隔离实测验收"]
        VM["Validator 主力\ncodex-worker / gpt-6.1-sol xhigh\nmulti_agent_v2=false · cwd=独立验证临时目录"]
        VL["Light-Validator 快验\nFast-Worker (Quick 档冒烟)"]
    end

    O -->|"代码: 冻结 SHA 干净只读 checkout\n非代码: 交付路径/哈希/环境状态"| VM
    O -->|"Quick 档快验"| VL
    VM -->|"不匹配即停; 匹配后出双维度裁决 + 完整日志"| O

    subgraph DP["可插拔领域扩展包 (按任务类型激活, --packs core 不依赖)"]
        DP1["Pack A: AI 科研与 ML 训练\n预注册 · results.jsonl · 防泄漏 · HPC Heartbeat"]
        DP2["Pack B: 前端与 UI 开发\nfrontend-design · 候选 Service proxyUrl · 浏览器核验"]
        DP3["Pack C: 文档与 PPT 汇报\n新鲜读者试读 · humanizer · pptx / codex-ppt"]
    end

    O -.-> DP
    O -.->|"首轮 FAIL: 原 Developer 修 1 次\n第 2 次仍 FAIL: 立即熔断"| D
    O -.->|"日志入黑板 → 独立集成分支终验 → 查引用精准归档"| CL["收尾归档闭环\narchive_agent / archive_workspace"]
```

---

## 2. 本机 Paseo `0.18.1` 运行时实测边界（避坑前提）

经两轮独立源码审查与内存校验确认以下 **8 条硬约束**，作为全套配置的工程前提：

| 编号 | Paseo `0.18.1` 实测事实 | v2.5 精确落地方案 |
|---|---|---|
| **F1** | 运行时 `extends` 白名单不含 `"antigravity"`；`codex-worker` 写 `extends: "codex"` 合法且自动合并基类 `codex.env`。 | `codex-worker` 用 `extends: "codex"`（不写 `env`）；`antigravity-worker` 与 `grok-worker` 均用 `extends: "acp"` + `command`，安装器按所需键就地复制宿主 `env`。 |
| **F2** | 通用 ACP（`antigravity-worker`、`grok-worker`）的 `session/new` **不转发 `systemPrompt`**，且 `antigravity-worker`（`agy acp`）无内置插件的 `full-access` 模式（实测合法模式为 `default` / `accept-edits` / `auto` / `plan`），其模型 ID 带思考档位后缀（`gemini-4-hydrogen-high`、`gemini-4-carbon-high` 等）；原生 `antigravity` 需 CLI 声明 `systemPrompt.append` 才追加。 | 派发任何通用 ACP Worker 时，**主控必将角色边界、可写范围、停止条件与返回格式直接内联进 `initialPrompt`**；`antigravity-worker` 模板使用实测带后缀模型 ID，模式 ID 由安装器从实测目录选定（`Fast-Worker → default`，`Planner-Gemini → plan`）。 |
| **F3** | `GenericACPAgentClient.resolveCreateConfig` 在无人值守父会话派发通用 ACP 时，**省略 `auto_accept` 会自动补成 `true`**。 | **全部 3 个通用 ACP 角色（`Planner-Gemini`、`Fast-Worker`、`Researcher-Grok`）均显式设 `options.auto_accept: false`**，派工复制到 `settings.features`。 |
| **F4** | `paseoTools.enabled: false` 按精确 Provider ID 生效、不随 `extends` 继承；它**仅关闭 Paseo 注入的编排工具入口**，**不限制 shell、Provider 原生 swarm 或其他已配置 MCP**；`disabledTools` 仅支持精确工具名不支持通配符。 | 三个 Worker Provider 均在精确 ID 上设 `paseoTools.enabled: false`；权限隔离必须落实到 Provider 原生沙箱与特性开关（见 F5），绝不靠口头 Prompt 假装只读。 |
| **F5** | Codex 的 `auto-review` 默认是 **`workspace-write`**，原生子代理继承父沙箱；Paseo 0.18.1 的 `CodexProviderOptionsSchema`（`.strict()`）原生支持 `sandbox_mode: "read-only"` 与 `features.multi_agent_v2: false`。阶段 1 实测确认：`sandbox_mode: "read-only"` 真实拦截文件系统写入；但本机 `codex-cli 0.172.0` 仍默认启用已弃用的 `features.multi_agent=true`（暴露旧 `collaboration.spawn_agent`），而 Paseo `0.18.1` 严格 Schema 不接受 `features.multi_agent` 字段。阶段 2 实测同时确认：Git worktree 的 `.git` 指向主仓 `.git/worktrees/<slug>`，在 Codex `workspace-write` 下默认只读，本地 `git add / commit / merge` 需在 `auto-review` 模式下通过 `sandbox_permissions="require_escalated"` 放行。 | `Planner-GPT` 显式设 **`sandbox_mode: "read-only"`**；全部 4 个 Codex Worker Profile 阶段 1 均设 **`features: { "multi_agent_v2": false }`** 并在角色契约中明令禁止调用原生子代理（不动宿主全局 `~/.codex/config.toml`）；Validator 的可写 `cwd` 落在独立临时验证目录，候选源码置于只读外部路径；派发 worktree 写任务时在任务包明示本地 Git 写命令走 `require_escalated`。 |
| **F6** | `create_agent` 无 `profile` 参数，主控必显式映射：`provider/model`、`modeId → settings.modeId`、`thinkingOptionId → settings.thinkingOptionId`、`options → settings.features`、`systemPrompt → settings.systemPrompt`。 | 写入 `paseo-orchestrate` 铁律；灰度期按**稳定 Profile ID + 期望 Provider** 选人，防撞同名旧 Profile。 |
| **F7** | `notifyOnFinish` 正文超 **4,000 字符**截断，`get_agent_activity` 可取全助手正文但工具输入/摘要分别截断在 **400 / 200 字符**；`steer` 在回合被打断时会丢失。 | 完整测试/运行日志由执行方持久化到文件并回报路径，**主控收齐后在归档前把关键日志拷贝进持久黑板 `evidence/`**；关键纠偏一律走默认 `queue`。 |
| **F8** | `autoArchiveAfterMerge: true` 在 PR `open → merged` 且 Git 干净时会遍历同 `cwd` 活动 workspace 强删 worktree（ignored 产物不判脏会被一起删）；`workspace-archive-service` **先跑 `teardown` 再检查最后一个活动引用**；此外 `create_workspace(isolation: "local", path: "/tmp/...")` 若省略 `projectId`，Paseo 会自动在侧边栏注册新的顶层 Project，且 `archive_workspace` 不会删掉该 Project。 | 见第 6.2 节：唯一保留产物从源头写受管 worktree 外或提前交接；归档前必先查 `list_workspaces(includeBackground: true)`；落地时已将 `autoArchiveAfterMerge` 设为 `false`；创建临时验证或调研目录工作区时**必显式传当前项目 `projectId` + `background: true`**，杜绝侧边栏残留空壳项目。 |

---

## 3. 纯通用编排核心（`--packs core`）

> 本节**不依赖 Git 仓库、不依赖 GPU/HPC、不依赖浏览器**，可独立胜任软件开发、脚本自动化、只读排障、文档交付与运维操作。

### 3.1 普适三档任务分级

主控收到任务先用 2–3 句话说明判级与理由，你随时可口头升降档：

| 维度 | `Quick`（快跑） | `Standard`（常规） | `Deep`（重型复杂） |
|---|---|---|---|
| **典型场景** | 单脚本/单组件小修、只读查日志、改配置、探索性小分析、单点 Bug 修复 | 新增业务功能、多文件重构、常规数据分析与出图、测试补齐、运维变更脚本 | 复杂系统/新模型架构、跨模块大重构、完整应用开发、重要实验与消融设计、疑难根因排障 |
| **需求对齐** | **按需确认**（已清晰则零追问直接干，有缺口只问缺口） | **按需对齐**（聚焦边界与验收口径，明确不凑题、有歧义就问透） | **按需深度 `/grill-me` 对齐**（不设固定轮数，直到目标、边界与约束达成共识并冻结 `01-spec.md`，**门禁 1**） |
| **规划方式** | 免外部 Planner，主控直接派单 | 主控起草简明计划；**存在真实设计分歧或高回归风险时**拉 1 个 `Planner-GPT (6.1 Sol xhigh)` 挑刺复核 | 主控保持中立，背靠背拉起 `Planner-Gemini (Carbon high)` + `Planner-GPT (6.1 Sol xhigh/max，极难才升 Astra)`，仲裁生成带 `plan_rev` 的权威计划 `03-final-plan.md` 与 `04-verify-plan.md`（**门禁 2**） |
| **执行主力** | `Fast-Worker (Hydrogen high)` 或 `Developer (6.1 Sol high)` | `Developer (6.1 Sol high，难活可升 xhigh)` + `Fast-Worker` | 1 或多个 `Developer (6.1 Sol high/xhigh/max)` + `Fast-Worker`；仅已复现且卡死的硬核难题升级 `Specialist-Astra (xhigh)` |
| **独立验证** | `Fast-Worker` 快验或主控直验（凡快手或 Astra 改过交付物，必由另一新会话独立验收） | `Validator (6.1 Sol xhigh)` 隔离实测验收 | `Validator (6.1 Sol xhigh/max)` 隔离深度验收（高风险核心变更可加 `Specialist-Astra` 终审） |

### 3.2 子代理二级派发权限边界、统一三态决策矩阵与审批收敛

#### A. 规划 / 执行 / 验证三类 Subagent 能否调起 Subagent？（权限落地而非文字约定）

| 角色 | Paseo 级 `create_agent` | Provider 原生多代理派发 | 确定性并行进程（如 `pytest -n auto`） | 实际权限落实方式 |
|---|---|---|---|---|
| **Planner** | **禁止**（`paseoTools.enabled: false`） | **阶段 1 默认关闭** | 只读搜索命令允许 | `Planner-GPT` 强制 `sandbox_mode: "read-only"` + `features.multi_agent_v2: false`；`Planner-Gemini` 显式 `auto_accept: false`，未证明只读约束前禁原生派发。 |
| **Developer** | **禁止**（`paseoTools.enabled: false`） | **阶段 1 默认关闭**（`features.multi_agent_v2: false`） | 常规构建/测试命令允许 | 单写者原则：跨模块并行由 Worker 上报 `NEED_DECISION`，主控按并发上限（≤ 3–5）统一创建同级 Worker（各自独立 worktree/文件域）。 |
| **Validator** | **禁止**（`paseoTools.enabled: false`） | **禁止**（`features.multi_agent_v2: false`，严禁把验证结论外包给模型子代理） | **允许启动确定性并行测试进程**，由 Validator 亲自读持久化原始日志 | Validator 的 `cwd` 与可写范围限定在 `/tmp/paseo-verify-<task>-<shortsha>/`，冻结候选源码与共享输入置于可写范围之外（只读）。 |

> 未来若在确认具备真实只读沙箱后按需开放只读原生子代理，必须满足：纳入主控总并发与额度预算、嵌套深度 ≤ 1、父代理交付前收齐并结束所有子代理。同时明示：`paseoTools.enabled: false` 仅关闭 Paseo 注入工具，不限制 shell、原生 swarm 或其他已配置 MCP。

#### B. 统一三态决策矩阵（Worker 自主解决 vs 上报 Orchestrator 裁决）

所有 Profile 与编排规则统一使用 **3 个严格状态**，消除不同角色的状态定义冲突：

| 状态 / 级别 | 严格判据 | Worker 动作 | 主控处置规则 |
|---|---|---|---|
| **自主解决（不打断主控）** | ① 已批准 `plan_rev` 范围内的常规实现细节（命名、局部结构、既有风格常规异常处理、计划内单测）；② 读文件/日志/只读命令能自查的事实；③ 根因明确的笔误/语法/类型小修。 | 直接完成并在交付摘要中简述。 | 无需介入。 |
| **`NEED_DECISION`**<br>（有事实、有可行选项，需取舍） | ① 规格歧义或约束冲突；② 需改授权范围外的共享接口/Schema/公开 API；③ 涉及显著工程/性能/依赖权衡；④ 任务粒度超出当前角色能力需换将、拆并行或补调研（如 `Fast-Worker` 遇多文件深重构）。 | 停止受影响部分盲改，汇报已核事实、可行选项与推荐（**无合理替代方案时绝不强凑假选项**），结束本轮；多任务并行时**仅暂停受影响分支，不拖停无关任务**。 | **自主裁决精确边界**：**不改变已批准承诺、授权范围及资源预算**的决策，由主控自主拍板记入 `rulings.md`（注明对应 `plan_rev`）并用 `queue` 续推；**触及范围、外部行为、共享接口、指标口径、费用/预算或 Non-Goals 的变更**，必须升级用户重新批准并递增 `plan_rev`。 |
| **`BLOCKED`**<br>（当前无法继续执行或验证） | ① 缺数据/凭据/关键环境不可达；② 校验对象不匹配（如 SHA 或导入路径错配）；③ 命中未获授权的高危动作；④ 核心假设被实证推翻或同一根因局部修 2 次无进展。 | **严禁硬凑、私改 timeout 或造假**；附上持久化失败证据与日志路径结束本轮。 | SHA/派工错配先由主控纠正派工再验（不直接误判假设崩塌）；**用户已明确授权的动作（如已批准的 HPC 提交、远端推送）不再因动作类别本身二次打断用户**；未授权高危项或前提崩塌立即汇报用户。 |
| **`FAIL`**<br>（仅 Validator 使用） | 已实测确认交付物不符合当前批准的 `plan_rev` 规格或质量红线。 | 输出分评、对象自证、持久化日志路径与 P0/P1/P2 缺陷清单。 | 按第 3.3 节 2 轮熔断机制流转。 |

#### C. 人工拍板双门禁与真实权限事件路径

- **双门禁 + 四类停机红线**：`Deep` 档在 **门禁 1（`01-spec.md`）** 和 **门禁 2（`03-final-plan.md` 对应 `plan_rev`）** 暂停等你明确批准；**即使待拍板问题数为 0，Deep 档仍须遵守门禁 2，不得自动视为批准**。门禁之后仅命中 **未获既有授权** 的 4 类停机红线才打断你：① 不可逆/破坏性操作；② 安全与凭证；③ 外部共享/计费资源；④ 范围/目标/预算变更或计划失灵。
- **真实权限事件路径**：`list_pending_permissions` 返回**本 daemon 所有 Agent** 的请求，主控须严格核对本任务的 `agentId`、`requestId`、请求类型和实际动作语义，调用 `respond_to_permission({ agentId, requestId, response: { behavior: "allow" | "deny", ... } })`（问题型请求视需传 `updatedInput.answers`），绝不因“从工作区发起”就自动放行。

### 3.3 可数的“2 轮熔断”与失败归类

- **精确熔断口径**：**首轮验收 `FAIL`** → 主控过滤过度防御建议，只将确凿缺陷发回原执行会话修复 **1 次** → **第 2 次验收同一问题仍 `FAIL` 立即熔断**。熔断后主控接管：修订计划（若触及承诺则递增 `plan_rev` 重批）开干净会话、对已复现且常规主力无法解释的底层根因**单次升级 `Specialist-Astra`**（写明唯一待解问题与停止条件，每题限 1 次），或向你汇报定夺。
- **失败归类**：冻结资源规格下**可稳定复现的 OOM** 属实现失败，**计入返工次数**；仅队列抢占、硬件故障、资源确实不可用、缺权限或网络中断记为 **`INFRA_FAIL` / `BLOCKED`**（不扣返工次数、不记为方案无效）。

### 3.4 持久化黑板、冻结验收对象与验证日志交接

- **黑板单写与存储位置（兼容 Git 与非 Git）**：
  - Git 仓库任务放持久主 checkout 下的 `<source-checkout>/.paseo-runs/<YYYYMMDD>-<task-slug>/`，用 `git rev-parse --git-path info/exclude` 精确找到共享 `info/exclude` 写入 `.paseo-runs/` 忽略；非 Git 任务直接放任务持久目录（如 `<task-dir>/.paseo-runs/<slug>/` 或 `~/.paseo/runs/<slug>/`）。
  - **主控单写黑板**（`state.json`、`01-spec.md`、`02a/02b`、`03-final-plan.md`、`04-verify-plan.md`、`05-verify-report.md`、`rulings.md`、`evidence/`）。
  - **临时日志持久化交接铁律**：Validator 验证期间继续使用 `/tmp/paseo-verify-<task>-<shortsha>/` 落盘完整测试日志；**主控接收报告后、归档任何 Agent/Worktree 之前，必须将验收报告引用的完整日志与关键证据复制到黑板 `.paseo-runs/<slug>/evidence/` 目录再归档**。
- **统一的“冻结验收对象 → 隔离验证 → 记录证据”模型**：

| 交付类型 | 冻结的验收对象 | 独立验证铁律（不匹配立即停机报 `BLOCKED`） |
|---|---|---|
| **代码 / Git 仓库** | `base_sha` + 已提交的冻结 `candidate_sha` + `approved_plan_rev` | 从 `candidate_sha` 建干净只读校验 checkout，**Validator 的可写 `cwd` 设为 `/tmp/paseo-verify-<task>-<shortsha>/`**（候选源码与共享输入置于可写目录之外）；强制核对：① `git -C <checkout> rev-parse HEAD == candidate_sha`；② `git -C <checkout> status --porcelain` 为空；③ 实际模块/源码导入路径落在 `<checkout>`（非主仓 editable install），**任一不匹配立刻拒出 `PASS`**；审查 diff 显式执行 `git diff <base_sha>..<candidate_sha>`，只读任务包、diff 与持久化日志，不采信实现者辩解。 |
| **文档 / 数据 / PPT（含非 Git）** | 交付文件绝对路径 + SHA-256 哈希 + `approved_plan_rev` | 核对文件存在、哈希与渲染/导出产物一致，抽检数字、单位与来源绑定，不要求 Git 提交。 |
| **只读排障 / 运维变更** | 目标主机/环境标识 + 授权动作清单 + 变更前快照 | 独立复核只读证据或验证变更后服务健康、退出码与前后状态对比，不要求 Git 提交。 |

### 3.5 自主命名 Session 与 Paseo Workspace 机制（按所有权与字段状态）

Paseo `0.18.1` 将自动 `displayName` 与显式 `title` 分开存储、但无作者字段，因此**不靠“猜标题长相”决定是否改名**，而是按客观所有权与字段状态操作：

- **Workspace 命名（严格使用 `rename_workspace({ workspaceId, title })`）**：
  1. **新建专用 workspace 时**：在 `create_workspace` 时直接给出清晰 `title`（6–18 字主题）；
  2. **已有 workspace 默认保留显式 `title`**：**仅当本任务明确拥有该 workspace 且当前显式 `title` 为空（`null`），或由用户明确指令改名时**，主控才调用 `rename_workspace` 补全/更新标题，绝不擅自覆盖共享工作区已有标题；
  3. **跨会话恢复身份**：一律从黑板 `state.json` 读取 `workspaceId`，绝不凭 `cwd`、分支名或标题猜测。
- **Session 命名（使用 `update_agent({ agentId, name })`）**：
  1. 读取环境变量 `$PASEO_AGENT_ID` 定位当前主控会话（**若 `$PASEO_AGENT_ID` 缺失则静默跳过自动改名**）；
  2. 在**主题确立**与**关键阶段状态转换**（如 `主控 · <主题>` → `主控 · <主题> (HPC监控中)` / `(待收尾)` / `(待确认)`）时，优先更新自己的 Session 名，避免频繁刷新侧边栏或篡改共享 Workspace 标题；子 Agent 创建时统一带角色前缀（`[Plan-GPT]` / `[Dev]` / `[Verify]` / `[Research]`）。

### 3.6 如何形成一份「人类好读、一眼能拍板」的计划（单一权威计划 · 双阅读层次）

彻底解决“AI 计划太长读不懂”和“人类摘要与执行规格脱节漂移”两大顽疾——采用 **「一份权威计划（`03-final-plan.md`）、两个阅读层次、共用 `plan_rev` 版本绑定」**：

1. **同一文件、上下两层、版本锁死**：
   - **`03-final-plan.md` 顶部 = 人类决策版摘要**（控制在 1–2 屏、2 分钟可读完）；**下方 = 详细执行任务与接口规格**；它与 `04-verify-plan.md` 共用同一 **`plan_rev`**（如 `rev-1`）。
   - 用户拍板后，主控在 `state.json` 写入 **`approved_plan_rev`**；之后所有派工任务包、`rulings.md` 与 `05-verify-report.md` 必须显式引用该 `plan_rev`。
   - 凡改动**范围、外部行为、共享接口、指标口径、费用/资源预算或 Non-Goals**，必须递增 `plan_rev`、更新顶部摘要并**重新取得用户批准**。
2. **用验收编号挂钩两层内容**：人类摘要里的每一条预期效果都带简短编号（如 `AC-1`、`AC-2`），下方详规与 `04-verify-plan.md` 中的精确验证命令逐条引用同一编号，防止摘要漏掉实质承诺。
3. **顶部人类决策版写作准则（按复杂度弹性选用，不硬凑格式）**：
   - **30 秒 4 句速览**：解决什么问题 → 核心怎么做 → 影响范围多大 → 什么效果算成功；
   - **明确边界**：有易误解范围时列出「本次不做（Non-Goals）」；
   - **实质决策透明**：有真实分歧时用精炼对比表呈报（*分歧点 | 方案 A | 方案 B | 主控推荐与大白话理由*）；**即使双 Planner 意见一致，只要涉及重大架构/费用/口径决策也必须亮明，绝不以“双方一致”为由隐藏实质决策**；无分歧的常规小任务不硬凑对比表；
   - **意图化步骤**：3–7 步按人类理解顺序先讲“为什么改、做成什么样”，再附精确路径，必要术语随手半句人话解释；仅在多模块/多阶段复杂任务配 1 张简洁 Mermaid 骨架图；
   - **结尾给明确拍板点**：列出需用户决定的具体选项，即使为 0 项，Deep 档仍须等用户明示批准才放行执行。

---

## 4. 通用角色矩阵（日常 4 入口 + 5 专家位）

### 4.1 日常 4 个核心入口

| 稳定 Profile ID / 名称 | Provider / Model | 默认思考档位 | Mode / Options | 职责与边界 |
|---|---|---|---|---|
| `kit_orchestrator_neon`<br>**`Orchestrator`** | `antigravity` / `gemini-4-neon` | `xhigh` | `full-access` | 唯一人机入口：需求对齐、任务判级、方案仲裁、问答/审批协调、按需挂载领域包、自主命名、收尾归档、用简单易懂又不失专业的中文交付。 |
| `kit_developer_sol61`<br>**`Developer`** | `codex-worker` / `gpt-6.1-sol` | `high`（难活可拉 `xhigh`/`max`） | `auto-review`；`plan_mode: false, service_tier: "default", features: { multi_agent_v2: false }` | 全栈/后端/数据处理/训练代码/重构/Bug 修复与测试编写主力。 |
| `kit_validator_sol61`<br>**`Validator`** | `codex-worker` / `gpt-6.1-sol` | `xhigh`（高风险终审可拉 `max`） | `auto-review`；`plan_mode: false, service_tier: "default", sandbox_mode: "workspace-write", features: { multi_agent_v2: false }` | 独立实测验收主力：可写 `cwd` 限定为 `/tmp/paseo-verify-.../`，冻结候选源码置于只读外部路径；输出双维度裁决与持久化日志。 |
| `kit_fast_worker_hydrogen`<br>**`Fast-Worker`** | `antigravity-worker`（ACP）/ `gemini-4-hydrogen-high` | `high`（**禁 low**） | 实测 `default`；**`auto_accept: false`** | 边界清晰的简单脚本、局部改版、快速原型、常规数据分析与出图初稿、Quick 档快验与新鲜读者试读；**不承接大型多文件重构**。 |

### 4.2 按条件触发的 5 个专家位

| 稳定 Profile ID / 名称 | Provider / Model | 默认思考档位 | Mode / Options | 显式触发条件 |
|---|---|---|---|---|
| `kit_orchestrator_carbon`<br>**`Orchestrator-Carbon`** | `antigravity` / `gemini-4-carbon` | `high` | `full-access` | 人工显式选用：超长上下文跨仓库攻关或 Neon 出现隧道视野时（同一任务只设 1 个主控）。 |
| `kit_planner_gemini`<br>**`Planner-Gemini`** | `antigravity-worker`（ACP）/ `gemini-4-carbon-high` | `high`（额紧可临时改 `gemini-4-neon-high`） | 实测 `plan`；**`auto_accept: false`** | `Deep` 档背靠背双规划的 Gemini 侧代表；只读分析，不改交付物。 |
| `kit_planner_gpt`<br>**`Planner-GPT`** | `codex-worker` / `gpt-6.1-sol` | `xhigh`（重型可升 `max`） | `auto-review`；`plan_mode: false, service_tier: "default", sandbox_mode: "read-only", features: { multi_agent_v2: false }` | `Deep` 档背靠背双规划的 GPT 侧代表，或 `Standard` 有真实设计分歧时的只读挑刺复核（Codex 沙箱强只读）。 |
| `kit_specialist_astra`<br>**`Specialist-Astra`** | `codex-worker` / `gpt-6.2-astra` | `xhigh`（不盲开 `max`） | `auto-review`；`plan_mode: false, service_tier: "default", features: { multi_agent_v2: false }` | **严控额度**：仅用于 ① 极难数学/核心算法架构规划、② 返工熔断后已复现的底层技术根因、③ 高风险核心代码终审；每次必写清唯一待解问题与停止条件，每题限 1 次。 |
| `kit_researcher_grok`<br>**`Researcher-Grok`** | `grok-worker`（ACP）/ `grok-4.7` | `high` | 省略 `modeId`；**`auto_accept: false`** | 需要外部实时证据时（最新库 API/文档、GitHub Issues、X 社区实测、ArXiv 论文、期刊规范）；在独立空目录运行，只传公开查询材料。 |

---

## 5. 可插拔领域扩展包（Domain Packs · 按需挂载）

通用核心（`--packs core`）仅含 `paseo-orchestrate` 与纯净版 `human-output-gate`。以下 3 个领域包平时静默，仅在命中对应任务时按需激活：

### Pack A · AI 科研与模型训练包（`--packs research`）
- **预注册冻结与三层验证**：跑指标前在 `01-spec.md` 冻结假设、主指标、数据划分单位（`patient/subject/session/time` 防泄漏）、随机种子与反驳条件；严格区分 **冒烟层**（1–2 step 前后向）、**恢复与防泄漏层**（重载 checkpoint 再走一步 + split 交集检查）、**科研结论层**（冻结划分 + 基线对照 + 正式运行），事后追加分析必标 `[探索性 Exploratory]`。
- **防“数字张冠李戴”结果账本**：训练/评测脚本把原始指标（含 `run_id`、`attempt`、`commit`、`seed`、`split`、`metrics`、`artifact_dir`）追加写入**受管 worktree 之外的持久化实验目录**；经主控核验后由主控单写登记进黑板 `results.jsonl` 索引（按 `run_id + attempt` 幂等识别重试结果）。科研画图脚本直接读取持久化结果文件，报告引用数字须绑 `run_id + metric_key`。
- **长周期训练与 HPC 巡检（前置联动宿主既有 `deep-learning-training`、`cityu-hpc`、`eehpc`）**：获授权提交作业后，记录 `集群 + job_id + 作业目录/脚本/输入/日志/输出路径 + heartbeat_id`；监控主控待在持久工作区，挂带 `maxRuns`/`expiresIn` 上限的 `create_heartbeat`（20–30 分钟粒度）。`squeue` 消失后必须查 `sacct`（`State`/`ExitCode`）并核对产物判终态；Heartbeat 到期时，对**排队中、运行中与状态未知**的未终结作业一律显式交接或请示续监；归档 Paseo 会话**不会**取消远端 Slurm 作业。
- **按需外部 Skills（6 项）**：`scientific-visualization`（默认出图合同，按图型决定误差条与格式）、`matplotlib` / `seaborn`（API 查表）、`academic-plotting`（**仅用数据图章节**）、`scientific-writing`（正式论文）、`scientific-critical-thinking`（方法学审查）。

### Pack B · 前端、Web 与交互可视化包（`--packs frontend`）
- **模型与技能适配**：界面视觉、布局与交互优先由 `Orchestrator (Neon)` 定视觉规格（联动宿主前置 `frontend-design` Skill），复杂状态、API 联调与单测由 `Developer (6.1 Sol)` 承接，快速局部样式原型可派 `Fast-Worker`。
- **精确的 Paseo 浏览器视觉验收链路（Pack B 条件动作）**：
  1. 先调用 `browser_list_hosts` 检查是否存在 `canOpenTabs: true` 的 Desktop 宿主；无宿主则记为待验或改跑项目既有无头浏览器测试（如 Playwright）。
  2. 在**候选 workspace** 调用 `start_workspace_script` 启动绑定 `$PASEO_PORT` 的 `web` 服务 → 调用 `list_workspace_scripts` 取该候选的 **`proxyUrl`** 与健康状态（`$PASEO_URL` 只注入服务子进程，主控环境无此变量）。
  3. 在**主控自己的浏览器标签**中打开 `proxyUrl` 做页面渲染、交互点击、`browser_logs` 与 `browser_screenshot`（返回 PNG 内容，无输出路径参数，由主控保存到黑板 `evidence/` 并核对归属目标候选）。
  4. 如未来需给专用前端 Worker 放行浏览器工具，必须在 `disabledTools` 中**精确逐个枚举要禁用的工具名**（不支持通配符）。

### Pack C · 清晰文档与汇报 PPT 包（`--packs docs`）
- **通用人话表达基线（内置于 Core `human-output-gate`）**：结论先行、证据与路径紧随、必要术语随手半句解释、严禁搬运 GPT 官腔与叠甲、只保留影响判断的真实未验证项与风险。
- **按需外部 Skills（3 项）+ 宿主既有 Skill**：`anthropics/skills@doc-coauthoring`（**仅取 Stage 3 新鲜读者试读**）、`blader/humanizer@humanizer`（终审去 AI 腔，润色后独立核对数字、方向与引用零改动）、`anthropics/skills@pptx`（官方可编辑 `.pptx`，与宿主前置图片流 `codex-ppt` 互补）。

---

## 6. Subagent 生命周期归档 + Worktree / Workspace 合并与清理全流程

**总纲**：以 **“结果已接收、证据与关键日志已转存持久黑板、下一步已有负责人”** 为唯一归档准绳。`DONE`、回调到达、PR 合并、远端长任务/Slurm 结束是 **4 个彼此独立的事件**。

### 6.1 Subagent 归档与控制策略

| 角色 / 场景 | 主控动作 | Paseo `0.18.1` 运行时规则 |
|---|---|---|
| 一次性 `Planner`、`Fast-Worker`（快验/试读）、单次 `Researcher-Grok`、一次性 `Specialist-Astra` | **收齐证据并入黑板后即 `archive_agent`** | 回调超 4,000 字符先用 `get_agent_activity` 取全正文（完整工具日志拷贝入 `evidence/`），确认无需追问即归档；双规划等两份收齐、分歧问清后一并归档。 |
| 等验收或第 1 轮返工的 `Developer`；等复测的 `Validator`；有明确连续追问的 `Researcher-Grok` | **有界保留空闲（暂不归档）** | 同会话 `send_agent_prompt`（`queue`）复用上下文；0.18.1 默认开 `idleRuntimeCleanup`（约 60 分钟自动回收符合条件的空闲实例），无需保活消息；候选 `PASS` 或触发熔断即归档。 |
| `NEED_DECISION` / 待权限审批 / 用户查看审计期 / 活跃 Heartbeat 监控期 | **暂不归档** | 决策送达、用户看完或监控交接完成后归档；纯留档在证据落盘后软归档即可（历史保留）。 |
| 跑偏需停本轮、留上下文纠偏 | **`cancel_agent`** | 仅中止当前回合；已发生的文件改动或外部进程须分别处理。 |
| 进程失控且 `cancel_agent` 无效 | **`kill_agent` → 补 `archive_agent`** | 0.18.1 的 `kill_agent` 只关闭运行实例存快照，不设归档标记也不清工作区；强停后仍需补归档收尾。 |
| 主控自身收尾归档 | **子先父后，逐个核对** | 0.18.1 归档父 Agent 时，同工作区未开标签的普通子 Agent 会级联归档，但**跨工作区或有打开标签的子 Agent 会解绑成孤儿残留**；务必先清全部子 Agent，最后归档主控。 |

> 已归档（`archive_agent`）是终态，严禁对其再发 `send_agent_prompt`。

### 6.2 Worktree / Workspace 合并与归档 5 步铁律

1. **第 1 步 · 堵死自动归档与外部/CI 合并竞态**：
   - `autoArchiveAfterMerge: true` 时，唯一保留产物**从源头直接写入受管 worktree 之外的持久化目录**，或在 PR 可被合并前完成停写、验收与交接；
   - `autoArchiveAfterMerge: false`（本机落地已确认启用）或本地合并时，先确认目标 daemon 开关已生效，合并前同样完成产物外迁与 `evidence/` 拷贝；
   - 远端长任务/Slurm 全路径核查：核对含**排队中作业与数组任务**的 `workdir`、脚本、输入、日志和输出路径，全部独立且监控有接手才允许清理。
2. **第 2 步 · 独立集成分支先验后合**：单分支遇目标前移、或多 worktree 遇冲突，**一律先在独立集成分支**合成并解决冲突 → 对独立集成分支的冻结 `HEAD` 在干净只读校验环境跑完整终验（核对匹配 `approved_plan_rev`）→ 验收 `PASS` 且目标分支未再次漂移。
3. **第 3 步 · 获批更新目标分支并记去向**：取得用户合入许可后更新目标分支；在 `state.json` 记录 `merged`（记**实际合入目标分支后的最终 SHA，兼容 squash/rebase**）、`kept` 或 `abandoned`。
4. **第 4 步 · 归档前必查共享目录引用**：共享主工作区任务只调 `archive_agent`；专用 worktree 归档**之前**必先调 **`list_workspaces(includeBackground: true)`** 确认无同目录其他活动/后台引用（防 `0.18.1` 先跑 `teardown` 打停共享服务），确认无共享引用后再调 `archive_workspace(workspaceId)`。
5. **第 5 步 · 核验回收与外部已归档兜底**：若外部已触发归档导致报 `Workspace not found`，直接核对已登记 workspace、`git worktree list` 与持久产物；若 `removedDirectory: false`，记入待清理记录并结合 `git worktree list` 与 teardown 日志向用户交代。

---

## 7. 通用私有 GitHub 仓库 `paseo-agent-kit` 一键安装蓝图

### 7.1 仓库目录结构（零密钥、纯标准库安装脚本、模块化）

```text
~/.paseo-agent-kit/
├── README.md                          # 人类 1 页总览与常用命令
├── INSTALL_FOR_AGENT.md               # 新机器 Agent 唯一安装入口（仅允许执行确定性脚本，禁止自由发挥）
├── kit.lock.json                      # 按 core/research/frontend/docs 分组记录；外部技能在阶段 3 启用前须锁死精确 Git commit 与子目录
├── scripts/
│   ├── install.py                     # 幂等事务型安装器（纯 Python 标准库，前置 0600 事务日志→合并→两次 reload→确定性探测→精准软链）
│   ├── probe_capabilities.mjs         # 调用宿主已装 @getpaseo/client SDK 查询同一 daemon + cwd 的 listModes / listModels
│   ├── rollback.py                    # 按事务日志精细回滚 Owned-Items（绝不整文件覆盖 config.json 或损毁原有实体目录）
│   └── verify_setup.py                # 安装后只读自检（PASEO_HOME、配置校验、MCP 注入开关、Profile 生效与三侧 CLI 技能状态）
├── config/
│   ├── worker-providers.template.json # 3 个校验通过的 Worker Provider 模板（无密钥）
│   └── agent-profiles.template.json   # 9 个带稳定 ID 的精简通用 Profile 模板
├── skills/
│   ├── paseo-orchestrate/SKILL.md     # 纯通用主控编排 SOP（含 create_agent 映射、ACP 内联、plan_rev 绑定、自主命名、5 步收尾）
│   ├── human-output-gate/SKILL.md     # 纯通用人话清晰表达与交付取证门（零科研/浏览器耦合）
│   ├── pack-research/SKILL.md         # Pack A 领域规则
│   └── pack-frontend/SKILL.md         # Pack B 领域规则
└── templates/
    ├── paseo.worktree.example.json    # 通用/前端/科研 worktree 配置参考
    └── run-ledger/                    # 01-spec / 03-final-plan / 04-verify-plan / state.json 模板
```

### 7.2 事务日志、确定性探测与可复现锁文件规则

1. **前置事务日志 + 精细 Owned-Item 回滚**：首次改动前写 `0600` 事务日志 `~/.paseo/kit-receipts/<ts>.journal.json`，记录目标 `PASEO_HOME`、每个待改键原值、Profile 原状与每个目标路径原状（不存在 / 软链 / 实体目录）；备份限制 `0600`，可分享收据零 `env` 值；已有实体 Skill 目录只读共存绝不覆盖；失败回滚仅撤销本次写入的归属项，保留安装期间用户对无关字段的任何改动，回滚后 `paseo reload` 并读回核验。
2. **两次 `paseo reload` + 确定性能力查询**：
   - 检查 `daemon.mcp.injectIntoAgents` 与 `agy` 可用性（缺 `agy` 标 `CORE_NOT_READY`）；
   - 第 1 次写入 `worker-providers`（按所需键就地复制宿主 `antigravity.env` / `grok.env`；`codex-worker` 自动继承 `codex.env`）→ `paseo reload`；
   - `paseo provider models <id> --thinking --json` 查模型/思考档位 + `probe_capabilities.mjs` 调 `@getpaseo/client` 在同一 daemon、同一 `cwd` 下查 `listModes` / `listModels`（离线或目录为空则对应 Profile 标 `pending_enable`）；
   - 第 2 次写入带稳定 ID 的精简 `agentProfiles`（默认 `--keep-existing-profiles`，灰度期按稳定 ID + Provider 选人；用户同意时加 `--disable-auto-archive` 设置 `daemon.autoArchiveAfterMerge: false`）→ `paseo reload` 并读回核验。
3. **可复现外部技能锁门禁**：`kit.lock.json` 中外部开源 Skills 在阶段 1（`--packs core` 且不加 `--install-external-skills`）不安装；**在阶段 3 启用 `--install-external-skills` 之前，必须逐项核验并填入精确 `pinnedCommit`（40 位 Git SHA）与 `skillSubdir`**，安装器默认拒绝未锁定的模糊安装。三侧 CLI 发现核验遵循“Codex 查 `skills/list`、Antigravity/Grok 新会话查公布命令、无法枚举诚实记‘目录可读、发现待验’”。

---

## 8. 3 阶段灰度落地与端到端实测验收路线

1. **阶段 1 · 完成 Kit 脚本与 Skills + 回滚演练 + `--packs core` 最小派工冒烟**
   - 补齐 4 个自建 Skills 与 4 个确定性脚本；演练一次**中途模拟失败 → `rollback.py` 精准回滚**，确认宿主原有实体目录（`frontend-design`、`deep-learning-training`）、旧 5 个 Profile 与无关配置零受损；
   - 以 `--packs core --keep-existing-profiles --disable-auto-archive` 落地本机，验证：① 1 次无 Git 只读任务；② `Developer` / `Planner-GPT`（验证 `sandbox_mode: "read-only"` 与 `multi_agent_v2: false` 实际生效）/ `Fast-Worker` / `Researcher-Grok` 最小派工，核对**实际生效模型/档位**、角色契约送达、**1 次真实 ACP 权限请求到达主控**、**1 次 `NEED_DECISION` 回调同会话续派**及 `paseoTools` 已关闭；③ 自主命名与归档收尾。
2. **阶段 2 · 双 Worktree 隔离验收 + 冲突/前移与归档演练**
   - 制造一次合并冲突与一次目标前移；故意给 Validator 错误 SHA 或主 checkout 导入路径验证其**必须拒出 `PASS`**；演练独立集成分支终验 → 完整日志拷贝入 `evidence/` → 产物外迁 → 共享引用检查 → `archive_workspace` 及 `removedDirectory` 核验。
3. **阶段 3 · 锁定外部 Skills 提交 + 领域包联调 + 推送私有 GitHub**
   - 逐项核查并锁死 10 个外部 Skills 的精确 `pinnedCommit` 与 `skillSubdir`；联调 Pack B 双并行前端 worktree `proxyUrl` + 主控截屏、Pack A `results.jsonl` 重试去重与 1 次授权 Slurm `Heartbeat`/`sacct` 交接；清理旧 5 个冗余 Profile，推送私有仓库 `paseo-agent-kit` 打 `v1.0.0` Tag！
