---
name: paseo-orchestrate
description: 迭代或复杂协作的分流、驻留、转向与验收。
---

# 快检与全验

## 1. 四档分流与领域路由

- **L0 Direct**：已知问答、≤2 次只读或单条 <5s 查询直答；0 create_agent / 0 list_profiles / 0 改名。
- **L1 Fast**：可逆小改仅派 1 个 Fast-Worker；UI 视觉派 Frontend-Gemini。免黑板/Planner/Worktree/独立 Validator；主控验差异与测试。
- **L2 Lite**：自查后留一屏计划/plan_rev，领域派工；按需 Planner-GPT/Validator。
- **L3 Heavy**：高风险、难回滚、重大路线分歧或关键实验；比较成本、用户明示同意建黑板；必走 Planner-GPT 与冻结独立 Validator。黑板含 01-spec.md、03-final-plan.md、04-verify-plan.md、state.json，共用批准 plan_rev。

主控禁代写/降档。Carbon high 仅首轮视觉母版/复杂冲突；局部驻留，定值交 Fast-Worker。视觉禁 GPT；Gemini 配额尽报 BLOCKED。

ID 映射（模型/档位照配置）：
- kit_fast_worker_hydrogen → Fast-Worker
- kit_worker_neon → Neon-Worker
- kit_frontend_gemini → Frontend-Gemini
- kit_developer_sol61 → Developer
- kit_planner_gpt → Planner-GPT（只读≤150行）
- kit_validator_sol61 → Validator（冻结实测，不修代码）
- kit_specialist_astra → Specialist-Astra（每题一次）
- kit_researcher_grok → Researcher-Grok（公开网络/X 只读）

按领域读 pack-research/pack-frontend，文字遵循 human-output-gate。list_profiles 首查复用，重载/缺失才重查。create_agent 无 profile 参数；ID 映射 provider=`<provider>/<model>`，settings 复制 modeId、thinkingOptionId（缺失省略）、systemPrompt；features 合并 `{...featureValues, ...options}`。Codex plan_mode=false、service_tier=default、multi_agent_v2=false，Planner read-only，Validator workspace-write；Grok auto_accept=false，角色契约内联 initialPrompt。

## 2. 驻留与双完成态

任务包给目标/路径/写域/调用者/plan_rev/验证/停止条件；禁漫读全仓。非 L0 命名，保留人工短名。L2/L3 禁在非目标分支直接大改；临时 workspace 必传当前 projectId；需远端基线时显式 refs/remotes/origin/<branch>，核实际分支与 HEAD。worktree 按隔离需要开；Codex git add/commit/merge 需 sandbox_permissions="require_escalated"。

槽位记 `{lifetime, agentId, plan_rev, edit_rev, gate_state}`及 slot/rev/产物/完成条件；同写域 resident 单作者；一次性收证归档。
- 局部快检并实看最新预览，记 preview_ok 呈交；留原 agentId，禁冷启漫读。
- 续作只传 edit_rev 差量/最新单份预览或关键报错（命令、退出码、最短上下文、全日志路径）；旧图与全日志留盘。
- 6–8 轮、窗口 >80% 或旧图/旧报错串台时，写 ≤30 行交接单：约束/候选/差量/作业/证据/下一快检；释放写权、原子换新 agentId，无未移交作业再归档。
- 用户确认收口、冻结全验 `release_ok` 才归档，preview_ok 不替代交付。

**派单即收尾**：同一回合并行 create_agent（notifyOnFinish）即收尾，禁止轮询；作者 3–5。按 `(agentId, slot, plan_rev, edit_rev, candidate)` 拒收迟到旧回调，旧结果禁覆盖新版；未齐静默，齐后总交付；NEED_DECISION/BLOCKED 只停受影响槽。
Stop 暂停队列/Daemon 重启先按槽对账再续；create_agent 取消/异常先 list_agents(cwd) 按目录/任务查重认领。

## 3. 按返工代价转向

发前核状态、写权与资源；同计划升 edit_rev，批准规格变更升 plan_rev。输入/结构/接口/布局变更或动作作废即耦合，禁按“不急”排队。

| 条件 | 动作 |
|---|---|
| 原 agentId 自然结束 | 直续原作者 |
| Codex 在途动作有用且下一步可在作废写入前采纳 | activeTurnBehavior: "steer"；发后仅 1 次有界观测，仍卡作废旧长命令未采纳则补 1 次 interrupt |
| 旧路径/长命令已作废；或 antigravity/grok 即时改向 | 显式 activeTurnBehavior: "interrupt"；附完整有效约束/新 slot/rev，原作者非破坏盘点复用；禁默认 steer 静默退排队 |
| 前序完全有效、零返工纯追加收尾 | activeTurnBehavior: "queue"；禁先 queue 再 steer |
| 独立写域且资源无冲突 | 另开并行槽；共享总装/GPU/DB 分区不算独立 |

Stop/撤权先封住写入发布并中断，不自动续写。有界观测核原回合/工具状态/新版动作；回执或旧摘要不证明采纳/仍运行；未知不轮询、不盲补打断，封住旧版晋级，完成时按新版核收。

**打断善后三铁律**：
1. 中间物写 `work/<rev>/`；先只读盘点 diff、暂存与归属，禁 `git reset/checkout --/clean/rm *` 盲清，保留用户改动与兼容进展。
2. interrupt 不保证子进程/远端作业退出；按 processId/jobId 定向核停确属本轮的作废作业，确认停写再写同路径。归属不明不删锁，不能安全取消则到一致点交接。
3. 五元组核收，旧候选/迟到通知不晋级；只重验失效范围。

外部主控与叶子禁内置子代理/工作流/定时工具（invoke_subagent、define_subagent、manage_subagents、send_message、run_workflow、swarm、schedule）。叶子禁 paseo CLI、mcp_paseo_*，仅自然结束 notifyOnFinish 回传。AGY-Orchestrator 是内部 Planner + Hydrogen 单长会话闭环，可自身读写；不与外部主控边界混用。主控本地 run_command 仅 <5s 只读且 WaitMsBeforeAsync: 10000；意外非守护 task-* 收口或 manage_task(Action: "kill")。

## 4. 触碰即解耦，目标原生可寻址

存量只抽本次触碰目标，局部/全量共用同一函数，禁预防性拆全仓；保留无参全量、旧参数、原输出路径及数据/页码语义，不要求旧调用者预建缓存。新建多目标脚本原生共享配置+单元模块，支持 `--target/--slides/--only`；500 行仅多目标评审信号，非硬门禁。硬门禁：选目标 A 时禁导入/执行无关目标 B 的重数据或重媒体；先解析目标再懒加载依赖。

自动快检 `<15–30s`，超预算定位重算依赖，禁删正式门禁。preview_ok → release_ok：
- 软件：靶向单测/调用者检查 → 冻结全仓回归。
- DL：预处理哈希缓存+1–2 step 小批冒烟/重载 → 冻结 split 全训/评测。
- ETL：Parquet 分区指纹+含边界样本守恒快检 → 全表对账。
- 前端/PPT/文档：组件/单页/段落预览 → 全站/成册全验、交互/动效。

## 5. 冻结与收尾

NEED_DECISION 给事实/选项/推荐；承诺/预算/权限未变由主控拍板，否则交用户。缺前置/环境不通报 BLOCKED，附日志/恢复条件。首次 FAIL 返原作者修；同因再 FAIL 熔断改计划或单次 Astra 诊断。
list_pending_permissions 全 daemon，核 agentId/requestId/类型/动作再审批。
冻结 candidate_sha，只读候选与 Validator 写域隔离；核 HEAD、干净状态、导入路径及差异。非代码冻结路径/候选/证据，运维冻结授权与状态。全日志归档前存 evidence/。
禁未逐次授权 push/强推/破坏性 reset/删未合并分支，禁提交日志与密钥。归档核 backgroundWork.count==0 且无 pendingWork。
Worktree/Workspace 五步安全收尾：
1. 唯一产物外置、停写或交接，核远端排队/数组任务全路径。
2. 基线前移或多分支先在独立集成分支合成并终验。
3. 获许可更新目标分支，记实际合入 SHA 与分支去向。
4. 共享区仅归档 Agent；专用区先 list_workspaces(includeBackground:true) 查 backing checkout 无共享引用再 archive_workspace，不传 force:true。
5. 核 removedDirectory、git worktree list 与持久产物；local 临时目录未自动移除则显式清理，移除 worktree 后再删已合并分支。
所有面向用户回复：禁输出 idle、结束当前回合、等待回调、挂起 Turn 等内部调度术语。
