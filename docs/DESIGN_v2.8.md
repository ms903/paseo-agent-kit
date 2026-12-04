# paseo-agent-kit v1.4.0 · Design v2.8

基于 plan_rev: rev-3，适配 Paseo 0.19.1。

## 零新增 Provider 的可逆升级

13 个 kit_* Profile 使用原生 antigravity / codex / grok。安装与升级事务自动移除 codex-worker / antigravity-worker / grok-worker，保留宿主无关配置；rollback 从私密日志恢复旧 Provider 与 Profile。verify_setup 拦截残留废弃 Provider 及角色安全漂移。外部 10 个技能 pinnedCommit 不变。

只读探测通过 `probe_capabilities.mjs` 的内存随机 `clientId` 同步采集无作用域 `cliModels`，避免只读入口触发 CLI `cli-client-id` 首次写盘。

原生 catalog 与 CLI 双重校验覆盖全部实际 Provider；thinkingOptions 为空或字符串 none 时，仅省略 thinkingOptionId 才就绪。模板要求的 mode 缺失则 pending_enable，不猜替代权限档。Codex 禁 full-access/ultra 与原生多代理，Planner/Validator 保持指定沙箱；AGY 子角色禁 full-access，Grok auto_accept=false。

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

## 异步沟通与安全交付

Fire-and-End-Turn 保留同一回合批量派工与禁止轮询；多路回调后台静默归档，整批收齐再汇报。全部外部子角色显式禁止 paseo CLI 与 mcp_paseo_* 宿主工具。AGY-Orchestrator 仅人工选用，省略 thinkingOptionId，内部执行能力保留。

已有机器标准更新：`python3 scripts/upgrade.py --apply --fetch`，或指定版本 `python3 scripts/upgrade.py --apply --to v1.4.0`。默认 apply 尝试拉取 origin 并快进当前分支；显式 fetch 失败则报错，默认拉取失败可离线继续。`--to main` 拉取后快进本地 main；预检或终验失败精确恢复升级前分支指针和检出状态。check/plan/dry-run 未传 fetch 时严格零写盘。成功后可用 `--rollback` 回退安装配置。

宿主仅要求 paseo + node 和至少一个 agy/codex/grok。缺 CLI 或未启用/未配置的 Provider 角色标 pending_enable，收据列出 pendingProviders；至少一个 Profile enabled 且所有已就绪 Provider 角色通过才为 ready。零 enabled、三侧 CLI 全缺或活跃 Provider 的角色验证失败仍拒绝并回滚。目录写受限沙箱执行 install/apply 必须申请提权写入 ~/.paseo 与 ~/.codex、~/.gemini、~/.grok 技能软链；仅预览不能报成功。完成核对收据 ok == true，verify_setup.py 的 kitState.kitVersion 与 kit.lock.json 一致，并汇报 pendingProviders。验收覆盖迁移/回滚、空思考档、安全漂移和真实 Paseo schema，所有写入在隔离临时 HOME 中完成。
