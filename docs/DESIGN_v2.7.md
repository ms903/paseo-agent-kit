# v2.7 · paseo-agent-kit v1.3.0

基于 v2.6，角色、思考档位及外部 10 个技能锁定保持不变。

## 避免主控 Turn 挂起

严禁调用 AGY 原生子代理与编排/定时工具（invoke_subagent、define_subagent、manage_subagents、send_message、run_workflow、swarm、AGY 内置 schedule），严禁留未设 IsDaemon: true 的后台命令挂住当前 Turn；Paseo antigravity 适配器的 deferTurnOnRunningTools 会强行挂起主会话 Turn，导致子 Agent 完成通知退化进 queue 排队。小范围自查由主控直接用 read_file 或秒级同步命令，跨文件大范围只读探索或需独立上下文时一律走 Paseo create_agent（如 Fast-Worker、Planner-GPT、Researcher-Grok）。派单即收尾（Fire-and-End-Turn）：调用 create_agent / send_agent_prompt 派出异步子 Agent 后，完成同批次必要并行派单与状态落盘即止，必须立即结束当前回合回到 idle，绝不边等 Paseo 子 Agent 边跑本地耗时操作。支持同批并行派发多个 Paseo 子 Agent（活跃上限 3–5）：主控在同一回合内（优先同一步并行调用 create_agent）一次性发完本批全部派单并完成必要的最小状态落盘后，立即结束当前回合回到 idle。禁止的是派完本批后继续调用 AGY 内置子代理或跑耗时本地命令占住回合，绝不限制同批次多个子 Agent。多个子 Agent 陆续回调唤醒主控时，若同批其余子 Agent 仍在运行且无需立即干预，仅落盘/归档已完成者即刻再次结束回合回 idle 等待剩余通知，禁止轮询死等。即便极快子 Agent 在发完同批其余派单的 1–2 秒内先完成，Paseo 0.19.1 也会安全暂存进宿主机持久化 queue，主控一收尾即刻接住。

## Paseo 0.19.1 兼容

探测优先使用 server/daemon-control 与 client/node 公开导出，按目标地址密码 → 本地凭据 → 环境密码的优先级直连，常规及只读模式均零写盘；旧版仅常规模式可回退 client.js。校验仅输出安全字段路径和错误码。

隔离 kit-home 自动定位 Paseo 根目录，homeDir 优先采用 kit-state.json，否则使用系统账号目录；普通 HOME 和显式目录保留原义。Paseo 0.19.0+ 才解析 daemon.tools：enabled=false 或 groups.orchestration=false 阻止工具注入；enabled=true 显式开启；其余情况默认开启，但仍受旧 MCP 关闭开关约束。旧版或未知版本忽略 daemon.tools，始终要求 mcp.enabled 未显式关闭且 mcp.injectIntoAgents=true。收据保留旧字段并新增 agentToolsEnabled。

## 消息、预览与归档

Paseo 0.19.1（#11915）与 0.19.0（#11583 / #11424）：Agent 间 send_agent_prompt 与子 Agent notifyOnFinish 默认均为 steer，目标 Provider 不支持实时 steer 时自动退回宿主机持久化的 queue 等待回合结束，不再误中断运行中回合；主控须查看返回 guidance 判断是已注入当前回合还是排队等待。若消息必须送达且不应打扰即将收尾的回合或系下一阶段任务，显式传 activeTurnBehavior: "queue"；跑偏止损传 activeTurnBehavior: "interrupt"，会按序携带此前已排队的 agent 消息。子 Agent 已主动调 send_agent_prompt 汇报时 Paseo 自动跳过重复完成通知。

预览从 service 脚本的实际 port 打开 http://localhost:<port>，Desktop 经 workspace daemon 路由；跨设备用内置 Tunnel。

Paseo 0.18.2（#11166）支持 update_workspace({ workspaceId?, title?, metadata? })，可在改名同时写入 plan_rev、issues、summary 等结构化元数据；单独改名仍可用 rename_workspace。

Paseo 0.19.0（#11430）的 archive_workspace 默认不传 force: true；脏改动保护会自动保留含未提交改动的 worktree，返回 removedDirectory: false 与 directoryLeftBehind。核查持久产物已外置且无共享引用后再收尾。

当前及可切换 antigravity-worker 账号耗尽配额时报 BLOCKED 交用户拍板，不降级 GPT 承接前端/审美。历史设计保留在 DESIGN_v2.6.md。
