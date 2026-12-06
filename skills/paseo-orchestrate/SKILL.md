---
name: paseo-orchestrate
description: Paseo 多 Agent 协作：四档分流、驻留续作、按返工代价转向与冻结验收。迭代或复杂协作按需读取。
---

# 用最小有效反馈推进，冻结全验后交付

## 1. 四档分流与领域路由

- **L0 Direct**：已知问答、≤2 次只读或单条 <5s 查询直答；0 create_agent / 0 list_profiles / 0 改名。
- **L1 Fast**：可逆小改仅派 1 个 Fast-Worker；UI 视觉派 Frontend-Gemini。免黑板/Planner/Worktree/独立 Validator；主控验差异与测试。
- **L2 Lite**：先自查，留一屏计划与 plan_rev；按领域派工，按需 Planner-GPT/Validator。
- **L3 Heavy**：高风险、难回滚或重大分歧；比较成本，用户明示同意后建黑板，必走 Planner-GPT 与冻结独立 Validator。黑板含 01-spec.md、03-final-plan.md、04-verify-plan.md、state.json，共用批准 plan_rev。

主控不代写业务代码，不降既定思考档。Carbon high 仅首轮定视觉语言/母版或解复杂冲突；日常局部迭代复用驻留作者，纯定值替换交 Fast-Worker。视觉禁交 GPT，Gemini 配额耗尽报 BLOCKED。

| 稳定 ID | 职责 |
|---|---|
| kit_fast_worker_hydrogen | Fast-Worker：Hydrogen high，机械快改/探路/试读 |
| kit_worker_neon | Neon-Worker：Neon xhigh，非审美实现/长文 |
| kit_frontend_gemini | Frontend-Gemini：Neon xhigh，UI/SVG/PPT 视觉 |
| kit_developer_sol61 | Developer：Sol high，后端/算法/数据/测试 |
| kit_planner_gpt | Planner-GPT：Sol xhigh，只读挑刺≤150行 |
| kit_validator_sol61 | Validator：Sol xhigh，冻结实测，不修代码 |
| kit_specialist_astra | Specialist-Astra：Astra xhigh，攻坚每题一次 |
| kit_researcher_grok | Researcher-Grok：Grok high，公开网络/X 查证 |

科研读 pack-research，前端读 pack-frontend，文字遵循 human-output-gate。首次派工仅 1 次 list_profiles，重载/缺失才重查。create_agent 无 profile 参数：稳定 ID 映射 provider=`<provider>/<model>`，settings 复制 modeId、thinkingOptionId（缺失省略）、systemPrompt；features 合并 `{...featureValues, ...options}`。Codex plan_mode=false、service_tier=default、multi_agent_v2=false，Planner read-only，Validator workspace-write；Grok auto_accept=false，角色契约内联 initialPrompt。

## 2. 驻留槽与双完成态

任务包给目标、路径、写域/调用者、plan_rev、验证与停止条件；禁漫读全仓。非 L0 确立主题命名，保留人工短名。worktree 按隔离需要开；Codex git add/commit/merge 需 sandbox_permissions="require_escalated"。

槽位记 `{lifetime, agentId, plan_rev, edit_rev, gate_state}`，并登记 slot/rev、独立产物与完成条件。同写域持续打磨标 `resident`，只保留一个作者；一次性槽收证即归档。
- 局部快检通过并检查最新预览记 `preview_ok`，即可呈交用户；保留原 agentId 驻留待续，不冷启重读全仓。
- 续作只送 edit_rev 差量与最新单份预览/关键报错（命令、退出码、最短上下文、全日志路径）；旧图与全日志留盘。
- 6–8 轮、窗口 >80% 或旧图/旧报错串台时，写 ≤30 行交接单：有效约束、当前候选、差量、作业、证据与下一快检。释放写权，原子换新 agentId；旧实例无未移交作业才归档。
- 用户确认收口后冻结全验，达 `release_ok` 才归档；preview_ok 不替代正式交付。

**派单即收尾**：同一回合发完本批并行 create_agent（notifyOnFinish）即收尾，禁止轮询，活跃作者控制 3–5。按 `(agentId, slot, plan_rev, edit_rev, candidate)` 五元组拒收迟到旧回调，旧结果不得覆盖新版。未齐静默记账，齐后一次总交付；NEED_DECISION/BLOCKED 只停受影响槽。
Stop 暂停队列或 Daemon 重启先按槽对账再续；create_agent 取消/异常先 list_agents(cwd) 按目录/任务查重认领。

## 3. 按返工代价下行转向

发前核状态、写权与资源；同计划只升 edit_rev，批准规格变化才升 plan_rev。运行中改当前输入/结构/接口/布局或使动作作废属于耦合变更，不能按“不急”排队。

| 条件 | 动作 |
|---|---|
| 原 agentId 已自然结束 | 直接续发原作者，不冷启 |
| Codex 在途动作仍有用，且下一步能在作废写入前采纳 | activeTurnBehavior: "steer"；发后仅 1 次有界观测，确认仍卡作废旧长命令未采纳，补 1 次 interrupt |
| 旧路径/长命令已作废；或 antigravity/grok 即时改向 | 立即显式 activeTurnBehavior: "interrupt"；附完整有效约束与新 slot/rev，原作者非破坏盘点复用；禁赌默认 steer 静默退排队 |
| 前序产出完全有效、零返工纯追加收尾 | activeTurnBehavior: "queue"；禁先 queue 再 steer |
| 独立写域且资源无冲突 | 另开并行槽；共享总装/GPU/DB 分区不算独立 |

Stop/撤权先封住写入发布并中断，不自动续写。有界观测看可用的原回合、工具状态与新版动作；回执或旧命令摘要不证明采纳，也不证明仍运行；未知不轮询、不盲补打断，封住旧版晋级，完成时按新版核收。

**打断善后三铁律**：
1. 中间物隔离到 `work/<rev>/`；先只读盘点 diff、暂存与归属，禁 `git reset/checkout --/clean/rm *` 盲清，保留用户改动与兼容进展。
2. interrupt 不保证子进程/远端作业退出；按 processId/jobId 定向核停确属本轮的作废作业，确认停写再写同路径。归属不明不删锁，不能安全取消则到一致点交接。
3. 按上述五元组核收；旧候选、迟到通知不晋级，验证只重跑失效范围。

叶子严禁 paseo CLI、mcp_paseo_* 与内置子代理（invoke_subagent 等），仅自然结束 notifyOnFinish 回传。主控本地 run_command 仅 <5s 只读且 WaitMsBeforeAsync: 10000；意外非守护 task-* 收口或 manage_task(Action: "kill")。

## 4. 触碰即解耦，目标原生可寻址

存量大型脚本只抽本次触碰目标，局部/全量入口共用同一函数，不预防性拆碎全仓。新建多目标脚本从首版按共享配置+单元模块组织，支持 `--target/--slides/--only`；500 行是混入多目标的评审信号，不是机械行数门禁。硬门禁：选目标 A 时禁导入/执行无关目标 B 的重数据或重媒体；先解析目标再懒加载依赖。

内循环自动快检目标 `<15–30s`，超预算先定位重算依赖，不能删正式门禁换速度：

| 场景 | 内循环 preview_ok | 外循环 release_ok |
|---|---|---|
| 软件工程 | 靶向单测/调用者检查 | 冻结全仓回归 |
| DL | 预处理哈希缓存+1–2 step 小批冒烟/重载 | 冻结 split 全训与正式评测 |
| 数据 ETL | Parquet 分区指纹+含边界样本守恒快检 | 全表对账 |
| 前端/PPT/文档 | 当前组件/单页/段落局部预览 | 全站/成册全验与交互/动效 |

## 5. 冻结、审批与安全收尾

NEED_DECISION 给事实、选项与推荐；未改变批准承诺/预算/权限由主控拍板，否则交用户。缺前置或环境不通报 BLOCKED 附日志/恢复条件。首次 FAIL 返原作者修，第二次同根因 FAIL 熔断改计划或单次 Astra 诊断；
list_pending_permissions 覆盖整个 daemon，核 agentId/requestId/类型/实际动作后精准审批。
代码冻结 candidate_sha，只读候选与 Validator 可写目录隔离；核 HEAD、干净状态、导入路径及差异。非代码冻结路径/候选/证据，运维冻结授权与状态。完整日志落盘，归档前转存 evidence/。
禁未逐次授权 push/强推/破坏性 reset/删未合并分支，禁提交日志与密钥。归档核 backgroundWork.count==0 且无 pendingWork。
收尾核产物外置、远端作业路径和共享引用，再归档；分支合入须授权并终验。
所有面向用户回复：禁输出 idle、结束当前回合、等待回调、挂起 Turn 等内部调度术语。
