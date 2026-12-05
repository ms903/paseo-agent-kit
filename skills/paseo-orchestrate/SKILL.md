---
name: paseo-orchestrate
description: Paseo 多 Agent 协作：四档分流、领域路由、按槽核收、冻结验收与安全收尾。复杂协作按需读取。
---

# 按任务规模选择最短闭环

## 1. 四档硬分流

- **L0 Direct**：已知事实、纯问答、≤2 次只读或单条 <5s 查询，主控直接答；0 create_agent / 0 list_profiles / 0 改名。
- **L1 Fast**：小范围可逆写入，必派且仅派 1 个 Fast-Worker；涉及 UI 视觉则派 Frontend-Gemini。免黑板、Planner、Worktree、独立 Validator；主控审差异与验证结果。
- **L2 Lite**：常规多文件功能或重构，先读现有材料消除普通疑问，仅问影响验收的关键歧义；写≤一屏计划，按领域派工。设计分歧或高回归风险时加 Planner-GPT 或独立 Validator。
- **L3 Heavy**：高风险、难回滚、重大路线分歧或关键实验。先比较 L2/L3 额外步骤与耗时，获用户明示同意才启动；必走 Planner-GPT 挑刺、冻结独立 Validator。

L2 留紧凑计划与 plan_rev；L3 黑板含 01-spec.md、03-final-plan.md、04-verify-plan.md 与 state.json，验收编号共用批准 plan_rev，变更同步所有依赖。

主控不代写业务代码；不降既定思考档。L2/L3 非目标分支直接大改不可接受；worktree 默认不开，仅并行写、主目录脏、多服务/实验或用户要求隔离时使用。非 L0 首次确立主题设 6–18 字清晰标题，保留长期共享区人工短名。

## 2. 按领域选人，复用会话配置

| 稳定 ID | 角色与职责 |
|---|---|
| kit_fast_worker_hydrogen | Fast-Worker：Hydrogen high，只读探路、局部快改、试读 |
| kit_worker_neon | Neon-Worker：Neon xhigh，常规非审美实现、长文与中文初稿 |
| kit_frontend_gemini | Frontend-Gemini：Neon xhigh，全部 UI/UX、SVG/PPT 视觉；重要视觉显式升 Carbon high |
| kit_developer_sol61 | Developer：Sol high，后端、算法、数据硬契约、复杂修复与测试 |
| kit_planner_gpt | Planner-GPT：Sol xhigh，只读挑刺≤150行；L2 按需、L3 必走 |
| kit_validator_sol61 | Validator：Sol xhigh，冻结候选独立实测，不修代码 |
| kit_specialist_astra | Specialist-Astra：Astra xhigh，极难攻坚或熔断诊断，每题一次 |
| kit_researcher_grok | Researcher-Grok：Grok high，公开文档、网络/X 只读查证 |

视觉/审美一律 Gemini，禁交 GPT 实现或裁决；配额耗尽报 BLOCKED，不偷换模型。前端纯逻辑/单测可按接口交 Developer。科研读 pack-research，前端读 pack-frontend，文字遵循 human-output-gate。

同会话仅首次派工调 1 次 list_profiles，以稳定 ID + provider 选人；后续复用，重载或配置缺失才重查。create_agent 无 profile 参数，显式映射：provider=`<provider>/<model>`；settings 中复制 modeId、thinkingOptionId（缺失则省略）、systemPrompt；features 合并 `{...featureValues, ...options}`。Codex 保持 plan_mode=false、service_tier=default、multi_agent_v2=false，Planner read-only，Validator workspace-write；Grok auto_accept=false，角色契约必须内联 initialPrompt。

## 3. 派单与按槽核收

任务包写清目标、plan_rev、绝对路径、调用者、不变量、可写范围、验证命令、停止条件、输出预算。禁止从头漫读全仓。临时 workspace 传当前 projectId；需远端基线时显式 refs/remotes/origin/<branch>，核实际分支与 HEAD。Codex worktree 的 git add/commit/merge 需 sandbox_permissions="require_escalated"。

**派单即收尾（Fire-and-End-Turn）**：同一回合发完本批并行 create_agent，启用 notifyOnFinish，不默认 background:true；完成最小落盘即结束，禁止轮询。活跃写者/调研控制 3–5，叶子禁二级派发。

多路并行预登记 `slot/rev`、负责人、预期独立产物和完成条件。通知只唤醒核收，不等于验收通过：
1. 按 slot/rev 核产物、冻结对象与验证证据；过期、重复或错槽通知不能补齐槽位。
2. 未收齐且无需决策时静默记账，归档已完成一次性子代理，不发半截汇报；保留待返工执行者及待复测 Validator。
3. 收齐有效产物才一次性总交付。NEED_DECISION/BLOCKED 只暂停受影响槽，独立工作继续。
4. Stop 暂停队列（held）或 Daemon 重启后，先按槽对账现存产物与 Agent 状态，再续未完成项，不重做已完成项。
5. create_agent 取消/异常可能已建实例；先 list_agents(cwd) 按目录、标题、任务查重认领，再决定重派。

## 4. 下行显式转向，上行单通道

send_agent_prompt 发前核状态与归档记录，防重开已结束会话：
- codex 增量约束用 activeTurnBehavior: "steer"，明显跑偏用 activeTurnBehavior: "interrupt"。
- antigravity / grok 即时改向必须显式 activeTurnBehavior: "interrupt"，携带完整有效约束、plan_rev 与受影响 slot，不能依赖默认行为。
- 非紧急后续用 activeTurnBehavior: "queue"；禁先 queue 再 steer 赌顺风车递送。

上行叶子严禁调用 paseo CLI 或 mcp_paseo_*，仅自然结束通过 notifyOnFinish 回传，保留宿主静默合并窗口。用户频繁插话优先 Paseo-Lead；AGY-Orchestrator 是内部 Planner + Hydrogen 的单长会话闭环，可自身读写，不与外部主控执行边界混用。客户端 Send behavior 选 Steer。

防挂起：外部主控与叶子禁内置子代理/工作流/定时工具（invoke_subagent、define_subagent、manage_subagents、send_message、run_workflow、swarm、schedule）。主控本地 run_command 仅 <5s 只读且必传 WaitMsBeforeAsync: 10000；耗时任务派工。意外非守护 task-* 收尾前收口或 manage_task(Action: "kill")。

## 5. 决策、审批与验收

NEED_DECISION 给事实、可行选项与推荐；未改变批准承诺/预算/权限的由主控拍板，否则交用户。缺前置、环境不通、未授权高危动作、核心假设崩塌报 BLOCKED，附日志与恢复条件。首次 FAIL 返原作者修一次；第二次同根因 FAIL 熔断，按根因改计划或单次 Astra 诊断。基础设施失败单列，不冒充实现失败。

list_pending_permissions 面向整个 daemon，必须核 agentId + requestId + 类型 + 实际动作，再精准批准/拒绝，不能只因位于工作区便放行。

代码冻结已提交 candidate_sha。持久私密只读 checkout 放 `<source-checkout>/.paseo-runs/<slug>/frozen-checkout-<sha>`，Validator 可写 cwd 放独立 `/tmp/paseo-verify-<task>-<sha>/`；核 HEAD、干净状态、导入路径，比较 base_sha..candidate_sha 与原规格。非代码冻结绝对路径 + SHA-256 + 渲染产物，运维冻结目标/授权/前后状态。完整日志先落盘；通知可截断，归档前转存 evidence/。

## 6. 安全交付与归档

禁未逐次授权 push、强推、破坏性 reset、删未合并分支或改远端历史；禁提交 .paseo-runs/、日志、密钥。一次性叶子收证后归档；归档前核 backgroundWork.count==0 且无 pendingWork。主控最后逐个清完跨区/开标签子代理。

Worktree / Workspace 五步收尾：
1. 唯一产物外置、停写或交接，核远端排队/数组任务全路径。
2. 基线前移或多分支先在独立集成分支合成并终验。
3. 获许可更新目标分支，记实际合入 SHA 与分支去向。
4. 共享区仅归档 Agent；专用区先 list_workspaces(includeBackground:true) 查 backing checkout 无共享引用，再 archive_workspace，不传 force:true。
5. 核 removedDirectory、git worktree list 与持久产物；local 临时目录未自动移除则显式清理，移除 worktree 后再删已合并分支。

对人只给结果、依据与所需决策。所有面向用户回复：禁输出 idle、结束当前回合、等待回调、挂起 Turn 等内部调度术语。
