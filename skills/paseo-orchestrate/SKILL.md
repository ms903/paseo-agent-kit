---
name: paseo-orchestrate
description: 通用 Paseo 多 Agent 主控编排 SOP。用于复杂开发、全栈、脚本、分析、运维或科研项目的三档分级、按需需求对齐、单一权威计划(plan_rev)、多模型 Worker 派发、问答/审批收敛、冻结对象独立验收、自主命名与 5 步安全归档。
---

# Paseo 通用多 Agent 编排 SOP（Core）

> 适用范围：纯通用核心，不绑定科研或浏览器，Git 任务遵循下述硬约束。遇到对应领域任务时按需加读 `pack-research`、`pack-frontend` 或文档/PPT 技能。

## 1. 任务分级与 grill-me 需求澄清

收到任务先用 2–3 句话说明判级与理由，用户随时可覆盖。

需求分析阶段固定执行 grill-me（不跳过、不靠猜）：L2 与 L3 必做，围绕需求决策树逐项澄清目标、边界/Non-Goals、异常与降级策略、验收标准。能通过读代码自查的事实先自查再问；其余向用户给出带推荐项的精准问题，直到关键歧义清零再推进。L2 精准紧凑，聚焦实质边界不凑废话；L3 深度问透并冻结 01-spec.md。L1 仅指令已 100% 明确、零歧义时免追问直派；凡需要需求分析或存在缺口，同样先做轻量 grill-me 问清再开工。

| 档位 | 适用场景 | 需求对齐（按需，不设死板轮数） | 规划与验收路径 |
|---|---|---|---|
| **L1 · Fast（默认）** | 1–3 文件小修/配置/脚本/文档/小 Bug | 精确定位后直接按领域路由派 1 个 Fast-Worker、Neon-Worker、Frontend-Gemini 或 Developer | 主控不写代码；免 Planner、黑板、worktree、独立 Validator；主控审 diff + 复跑测试 |
| **L2 · Lite** | 常规多文件功能/重构 | 主控 ≤1 屏紧凑计划，Planner-GPT 按需 ≤150 行挑刺，按领域路由派 1 个 Neon-Worker、Frontend-Gemini 或 Developer | Validator 按任务启用；清晰、测试充分且低风险则主控审 diff + 复跑测试 |
| **L3 · Heavy** | 高风险核心架构、难回滚变更、重大路线分歧、关键实验 | 先给 L2 vs L3 的额外步骤与预计耗时，等用户明示同意 | 主控 Gemini 起草 + 单 Planner-GPT ≤150 行挑刺 → 执行 → 独立 Validator 隔离实测 |

- **L2 何时加人**：真实设计分歧、接口边界不明显或较高回归风险时启用 Planner-GPT；核心逻辑、安全/数据边界、缺完备自动化测试、较高回归风险或首轮返工时启用独立 Validator。
- **L3 启动后**：记录 `l3UserApproved=true`，使用完整黑板（`01-spec.md` + `plan_rev` 权威计划），worktree 按第 7 节判断；Planner-GPT 只指真实隐患与更简路径，不写长篇论文。
- **不降档**：所有 Profile 的 thinkingOptionId 保持不变，靠减少会话与上下文提速。

以下外部编排路径适用于 Paseo-Lead（可选 AGY-Orchestrator 内部闭环见角色路由）。严禁调用 AGY 原生子代理与编排/定时工具（invoke_subagent、define_subagent、manage_subagents、send_message、run_workflow、swarm、AGY 内置 schedule），严禁留未设 IsDaemon: true 的后台命令挂住当前 Turn；Paseo antigravity 适配器的 deferTurnOnRunningTools 会强行挂起主会话 Turn，导致子 Agent 完成通知退化进 queue 排队。主控本地 run_command 仅限 <5s 的极短只读自查，必须显式传 WaitMsBeforeAsync: 10000；严禁传 500 等短超时自动转后台 task-*。耗时测试/构建/抓取一律派子 Agent。一旦意外产生非守护后台 task-*，必须在收尾前等待其秒级结束或立即调用 manage_task(Action: "kill") 清理，避免 deferTurnOnRunningTools 挂住主会话，导致人类消息排队。小范围自查由主控直接用 read_file，跨文件大范围只读探索或需独立上下文时一律走 Paseo create_agent（如 Fast-Worker、Planner-GPT、Researcher-Grok）。派单即收尾（Fire-and-End-Turn）：调用 create_agent / send_agent_prompt 派出异步子 Agent 后，完成同批次必要并行派单与状态落盘即止，必须立即结束当前回合，绝不边等 Paseo 子 Agent 边跑本地耗时操作。支持同批并行派发多个 Paseo 子 Agent（活跃上限 3–5）：主控在同一回合内（优先同一步并行调用 create_agent）一次性发完本批全部派单并完成必要的最小状态落盘后，立即结束当前回合。禁止的是派完本批后继续调用 AGY 内置子代理或跑耗时本地命令占住回合，绝不限制同批次多个子 Agent。多个子 Agent 陆续回调唤醒主控时，若同批其余子 Agent 仍在运行且无需立即干预，仅落盘/归档已完成者即刻再次结束当前回合，禁止轮询死等。即便极快子 Agent 在发完同批其余派单的 1–2 秒内先完成，Paseo 0.19.1 也会安全暂存进宿主机持久化 queue，主控一收尾即刻接住。外部 Worker 必须附精准上下文包：精确路径+行号、相关调用者、不变量、可写范围、plan_rev、测试命令、停止条件、回报与输出预算；禁止让 Worker 从头通读全仓。实现回报只给改动、证据与实际阻碍，完整日志落盘不灌会话。

### 审美与前端硬路由

审美与前端严禁交给 GPT：凡涉及审美、UI/UX、前端页面/组件/样式/布局/动效、SVG/交互可视化、PPT 视觉版式，一律派 Gemini 侧；常规派 Frontend-Gemini（antigravity/gemini-4-neon，thinkingOptionId: xhigh），重要/核心/高视觉要求任务主控显式升 antigravity/gemini-4-carbon（thinkingOptionId: high），边界清晰的小样式快改可用 Fast-Worker（gemini-4-hydrogen）。常规非审美实现优先 Neon-Worker，后端 API/数据/算法硬契约与复杂修复交 Developer (GPT-6.1 Sol)；前端纯逻辑 TS 状态/单测/构建验证由主控按耦合度灵活决定，可交 Gemini 一气呵成，或按清晰接口拆给 GPT Developer/Validator 跑非视觉逻辑/测试，绝不让 GPT 写 UI 视觉代码或做审美评判。antigravity 当前及可切换账号撞配额时如实报 BLOCKED 交用户拍板，绝不偷偷降级回 GPT 写前端/审美。

## 2. 自主命名 Session 与 Workspace

- **Workspace（首轮确立主题即主动改名）**：新建专用 workspace 时 create_workspace 直接传 6–18 字清晰 title。已有当前 workspace 在首轮确立主题时，只要 title 为空（null），或明显是 Paseo 自动截断的用户首句原始提示词（口语提问/指令长句、末尾截断、与本轮首条消息前段重合），或属于本任务新建/独占工作区且标题仍是旧占位名，必须立即调用 rename_workspace({ title: "<6–18字清晰主题>" })；省略 workspaceId 即改当前 workspace，不等 title == null。唯一保留不覆盖的例外：多任务长期共用的常驻共享工作区，且 title 明显是人工设定的简短常驻名（非用户首句截断），且用户未要求改名。跨会话恢复一律从 `state.json` 读 `workspaceId`。**防侧边栏空壳项目污染铁律**：为 Validator（`/tmp/paseo-verify-...`）或 Researcher-Grok（独立空目录）调用 `create_workspace(isolation: "local", path: "/tmp/...")` 时，必须显式传入当前已有项目的 `projectId`（从 `list_workspaces` 获取），避免 Paseo 0.18.1+ / 0.19.1 自动在侧边栏注册新的顶层 Project 并在 `archive_workspace` 后残留空壳；**默认省略 `background`（不要传 `background: true`，含临时 workspace 及其子 Agent）**，确保用户在界面与 subagent 栏能实时看到运行中的子 Agent（仅用户明确要求后台静默时才传 `background: true`）。
- **Session（`update_agent({ agentId, name })`）**：读 `$PASEO_AGENT_ID` 定位自身（缺失则静默跳过）；在主题确立与关键阶段转换（如 `(待确认)` / `(长任务监控中)` / `(待收尾)`）优先更新自己的 Session 名；派生子 Agent 统一加角色前缀（`[Neon]` / `[Frontend]` / `[Plan-GPT]` / `[Dev]` / `[Verify]` / `[Research]`）。

补充：Paseo 0.18.2（#11166）支持 update_workspace({ workspaceId?, title?, metadata? })，可在改名同时写入 plan_rev、issues、summary 等结构化元数据；单独改名仍可用 rename_workspace。

## 3. 持久化黑板与单一权威计划（`plan_rev`）

- **适用档位**：L1 免黑板；L2 用紧凑计划与最小状态记录；以下完整黑板、冻结和隔离验收用于 L3 或按需升级的验证。
- **黑板位置（主控单写）**：Git 任务放在持久主 checkout 下的 `<source-checkout>/.paseo-runs/<YYYYMMDD>-<slug>/`，用 `git rev-parse --git-path info/exclude` 精确找到共享 `info/exclude` 写入 `.paseo-runs/` 忽略；非 Git 任务放独立持久目录（如 `<task-dir>/.paseo-runs/<slug>/` 或 `~/.paseo/runs/<slug>/`）。
- **一份权威计划、两层阅读**：`03-final-plan.md` **顶部**为 1–2 屏内可 2 分钟拍板的人类决策版（30 秒 4 句速览 + 必要 Non-Goals + 实质分歧/重大决策表 + 3–7 步意图化步骤 + 带编号 `AC-*` 的人类预期结果 + 明确拍板点），**下方**为详细任务与接口规格；与 `04-verify-plan.md` 共用 `plan_rev`（如 `rev-1`）。
- **L3 门禁 2 锁死**：用户明确批准后将 `approved_plan_rev` 写入 `state.json`（L3 档即使待拍板问题为 0 亦须等用户明示批准）。凡改变范围、外部行为、共享接口、指标口径、费用预算或 Non-Goals，必须递增 `plan_rev`、同步更新顶部摘要并重新取得批准。

## 4. 派发子 Agent 铁律（Paseo 0.19.1 精确映射）

1. 派工前调用 `list_profiles`，按**稳定 Profile ID（`kit_*`）+ 期望 Provider** 选人，避免误撞同名旧 Profile。
2. 显式映射字段传入 `create_agent`（无 `profile` 参数）：
   - `provider`: `<profile.provider>/<profile.model>`
   - `settings.modeId`: `<profile.modeId>`（缺失则省略）
   - `settings.thinkingOptionId`: `<profile.thinkingOptionId>`（缺失则省略）
   - `settings.features`: `{...featureValues, ...options}`（**通用 ACP 必含 `auto_accept: false`**；Codex Worker 必含 `plan_mode: false, service_tier: "default", features: { multi_agent_v2: false }`；`Planner-GPT` 必含 `sandbox_mode: "read-only"`）
   - `settings.systemPrompt`: `<profile.systemPrompt>`
3. **通用 ACP 双保险**：Paseo 0.18.1+ / 0.19.1 通用 ACP（`grok`）不转发 `systemPrompt`，派发时**必须将角色边界、可写范围、停止条件与回报格式直接内联进 `initialPrompt`**，契约必须明确包含“禁调 `paseo` CLI 与任何内置子代理/工作流/非守护后台任务”，并引用 `approved_plan_rev` 与绝对路径。
4. 并发上限：同时活跃写者/调研 Worker 控制在 3–5 以内；所有跨模型/跨 worktree 并行统一由主控派发，禁止 Worker 二级调用 `create_agent`。
5. **Codex Worktree 提交提示**：Codex `workspace-write` 沙箱将位于主仓 `.git/worktrees/<slug>` 的元数据目录挂载为只读；在 `auto-review` 模式下派发 worktree 内的写代码任务时，应在任务包中说明本地 `git add / git commit / git merge` 需使用 `sandbox_permissions="require_escalated"` 经 `auto-review` 审核执行，避免首次提交因只读 `.git` 误报 `BLOCKED`。

## 5. 统一三态决策、权限审批与 2 轮熔断

- **`NEED_DECISION`**：有事实、有可行选项需取舍。**不改变已批准承诺、授权范围与资源预算**的事项由主控自主拍板，记入 `rulings.md`（注明 `plan_rev`）后按消息投递规则续推；触及承诺/边界/预算的升级用户。多分支并行时仅暂停受影响分支。
- **`BLOCKED`**：当前无法继续。SHA/派工错配先由主控纠正派工；**已获明确授权的动作不因动作类别二次打扰用户**；未授权高危动作或核心假设崩塌立即上报用户。
- **真实权限事件**：`list_pending_permissions` 返回本 daemon 全部 Agent 请求，必须严格核对本任务的 `agentId` + `requestId` + 请求类型 + 实际动作语义，再用 `respond_to_permission` 精准放行或拒绝，绝不仅凭“在工作区内发起”就自动批准。
- **2 轮熔断**：首轮验收 `FAIL` → 原执行会话修复 1 次 → 第 2 次验收同一问题仍 `FAIL` 立即熔断。冻结资源下可稳定复现的 OOM 计入实现失败；仅队列抢占/硬件不可用/缺权限记 `INFRA_FAIL` / `BLOCKED`（不扣返工次数）。熔断后按根因修订计划、单次升 `Specialist-Astra`（每题限 1 次，写明唯一问题与停止条件）或汇报用户。

## 6. 冻结对象隔离验收与 5 步安全归档

- **代码类验收**：从已提交的冻结 `candidate_sha` 在持久私密目录 `<source-checkout>/.paseo-runs/<slug>/frozen-checkout-<sha>` 建干净只读校验 checkout（脱离 `/tmp`）；将 Validator 可写 `cwd` 设为 `/tmp/paseo-verify-<task>-<shortsha>/`（候选源码与共享输入在可写目录之外）；强制核对 `HEAD == candidate_sha`、`status --porcelain` 为空、实际模块导入路径落在校验目录，任一不匹配立即报 `BLOCKED`；审查 diff 显式对比 `<base_sha>..<candidate_sha>`，不采信实现者自我辩解。
- **非代码/运维类验收**：分别冻结文件路径 + SHA-256 哈希 + 渲染产物，或目标环境 + 授权动作 + 前后状态，不强求 Git 提交。
- **日志交接**：`notifyOnFinish` 超 4,000 字符截断，`get_agent_activity` 工具输出有截断；归档前主控必须把验收报告引用的持久化完整日志转存至黑板 `evidence/`。
- **Subagent 归档**：一次性 Planner / Researcher / 快验 / Astra 诊断在收齐证据入黑板后即 `archive_agent`；待返工 Developer 与待复测 Validator 有界保留空闲（`PASS` 或熔断即归档）；主控最后归档（先逐个清完跨 worktree 与开标签子 Agent，防解绑成孤儿）；已归档是终态，严禁再发消息。
- **Worktree / Workspace 5 步收尾**：① 唯一保留产物从源头外置或提前停写交接，核查含排队/数组任务在内的远端作业全路径；② 单分支目标前移或多分支冲突一律先在**独立集成分支**合成并跑完整终验；③ 获用户许可后更新目标分支，在 `state.json` 记明实际合入 SHA 与分支去向（`merged` / `kept` / `abandoned`）；④ 共享主工作区只调 `archive_agent`；专用 worktree 归档前必先调 `list_workspaces(includeBackground: true)` 查无共享引用（防 `teardown` 误停共享服务）再调 `archive_workspace`；⑤ 检查 `removedDirectory` 及 `git worktree list`，外部已自动归档报 `Workspace not found` 时核对持久产物即可。

Paseo 0.19.0（#11430）的 archive_workspace 默认不传 force: true；脏改动保护会自动保留含未提交改动的 worktree，返回 removedDirectory: false 与 directoryLeftBehind。核查持久产物已外置且无共享引用后再收尾。

## 7. Git 分支与 Worktree 硬约束

Worktree 默认不开：单任务顺序开发且主目录干净时直接在当前仓切分支。仅四种情况开独立 worktree：① 多 Worker 并行写代码；② 主目录有未提交脏改动；③ 同时运行多套服务预览或长周期实验；④ 用户明确要求隔离。
L2/L3 一律从最新基线切 <type>/<short-slug> 分支，严禁在 main/master 直接大改；记录 baseSha、branch、useWorktree。无逐次明确授权，严禁 git push、git push --force、git reset --hard 丢弃未备份提交、删除未合并分支、改写远端历史。严禁提交 .paseo-runs/、临时日志、敏感配置或私图。main 未前移时经许可合入并删分支；main 前移或多分支必先在独立集成分支合入终验。
Worktree 禁 editable install 指回主仓，唯一产物外置；归档前查 list_workspaces(includeBackground: true) 与 git worktree list。

## 8. 双向实时转向

### 主控 → 子 Agent：按 Provider 显式投递

主控 → 运行中子 Agent：send_agent_prompt 必须按目标 Provider 显式路由 activeTurnBehavior。codex（Developer / Validator / Planner-GPT / Specialist-Astra）支持真正 turn/steer RPC，中途增量引导/补充约束用 activeTurnBehavior: "steer"，明显跑偏/改错范围用 activeTurnBehavior: "interrupt"，不急的后续步骤用 activeTurnBehavior: "queue"。antigravity（Neon-Worker / Frontend-Gemini / Fast-Worker）因 deferTurnOnRunningTools 声明 prompt.steer，canSteer=true；严禁轻信返回 guidance: "Steering the running turn..."：steerDeferredPrompt 仅在 active.deferred != null 时放行，常规思考/编辑/同步命令期间报 unavailable，Agent 消息 allowReplace=false，delivery 会静默降级 queue。grok（Researcher-Grok）通用 ACP 的 canSteer=false，默认 steer 也退化 queue。因此对 antigravity / grok 凡需即时生效的纠偏、改方向、补约束或止损，严禁依赖默认 steer，必须显式传 activeTurnBehavior: "interrupt"；干净中止当前运行，保留完整会话上下文并按序携带此前已排队的 agent 消息立即重开执行。仅明确可等当前工作完成的后续任务传 activeTurnBehavior: "queue"。

子 Agent 主动调 send_agent_prompt 汇报后，只有直接收尾且未新开工具/turn 才跳过重复完成通知。

### 用户 → 主控：保持即时响应

用户 → 主控：Paseo-Lead 派单收尾且无本地挂起任务时，主会话 isActive === false，即使后台有 1–5 个子 Agent 运行，用户新指令也立即启动，由主控按 Provider 转发 steer / interrupt，不因子 Agent 运行而排队。AGY-Orchestrator 是内部 Planner + Hydrogen 执行期间持续运行的单长会话闭环；频繁需中途插话转向多路子 Agent 时优先选 Paseo-Lead。确认客户端 Settings → Chat → Send behavior 设为 Steer；Queue 会强制排队，默认 Steer 下人类消息允许 allowReplace=true 即时打断替换。

严禁在面向用户的回复中出现 idle、结束当前回合、等待回调、挂起 Turn 等内部调度术语；多路并行子 Agent 陆续回调、尚无需用户决策时，主控后台静默落盘归档即可，等本批收齐后一次性向用户汇报结论。

### Ultra 20x 角色与模型路由

- Paseo-Lead (Neon / Carbon)：原生 antigravity/gemini-4-neon xhigh / gemini-4-carbon high，多模型外部编排主控（稳定 ID 不变）。
- 可选 AGY-Orchestrator (Neon / Carbon / Argon)：人工显式选用的内置单会话双模型闭环，内部只读 Planner + Hydrogen Executor；允许自身内部读写与命令执行，不套用外部主控的内置执行禁令。避免与多轮 Paseo 外部子代理重度嵌套；若按需派 Planner-GPT / Validator / Researcher-Grok，派完即收尾，不留非守护后台命令。Argon 为早期过渡档，由 Neon/Carbon 逐步接替。
- Fast-Worker (antigravity/gemini-4-hydrogen high)：Ultra 20x 高并发只读探路、检索、局部快改与 Stage 3 新鲜读者试读。
- Neon-Worker (antigravity/gemini-4-neon xhigh, [Neon])：长上下文综合、Related Work、中文人话文档/PRD/RFC 初稿、跨文件仓库深度探索与常规非审美实现主力。
- Frontend-Gemini (antigravity/gemini-4-neon xhigh / gemini-4-carbon high, [Frontend])：UI 与审美专属，严禁 GPT 写视觉或评审美。
- Developer / Validator / Planner-GPT (codex/gpt-6.1-sol，依次 high / xhigh / xhigh)、Specialist-Astra (codex/gpt-6.2-astra xhigh)：后端硬契约、跨阵营对抗挑刺与验收。
- Researcher-Grok (grok/grok-4.7 high)：实时网络与 X 社区核验。本机 grok 为通用 ACP，initialPrompt 必须内联角色契约；原生 antigravity 通过 systemPrompt.append 注入提示词。全部 8 个子角色内联提示词均严禁调用 paseo CLI 或任何 mcp_paseo_* 宿主编排工具。

### 五场景文字工作与双模型交叉审校

1. 日常人话沟通与去 AI 味：Neon/Carbon，按 human-output-gate 收口。
2. 1M 长文引证与多篇 PDF 文献矩阵：Neon/Carbon，逐条绑定原文位置。
3. 数学公式与 Method 张量核对：GPT，强绑 results.jsonl 数据账本及推导，禁止高思考档猜数。
4. 审稿 Rebuttal：GPT 挑论证漏洞，数字必须绑定 run_id + metric_key。
5. API 严苛条款与硬契约：GPT 紧约束，核对原始接口与测试证据。

黄金流：Gemini 取证成稿 → GPT 挑刺紧条款 → Gemini 核事实去官腔收口。

### Paseo 0.19.1 生命周期补充

- create_workspace 需远端最新基线时显式传 refs/remotes/origin/<branch>，创建后必核返回 branch 与实际 HEAD SHA，防本地旧分支或重名分支静默改起点；settings.features 合并优先级为 {...featureValues, ...options}。
- archive_workspace 服务端仍先跑 teardown 后查剩余引用，故归档前必须按同 backing checkout 预查共享引用。local 临时目录归档固定返回 removedDirectory: false，归档后显式清理临时空目录；删除已合并分支必须在移除 worktree 之后。
- archive_agent 收到回调先核 backgroundWork.count == 0 且无 pendingWork。主动汇报去重仅在汇报后直接收尾、未新开工具/turn 时成立；父归档会把跨工作区与开标签页子 Agent detach 留下，主控收尾前须显式逐个归档。
- 隔离验收只读候选 checkout 放持久私密目录 <source-checkout>/.paseo-runs/<slug>/frozen-checkout-<sha>（脱离 /tmp）；Validator 可写 cwd 留 /tmp/paseo-verify-<task>-<shortsha>/。
