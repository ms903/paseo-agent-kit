# v2.6 · paseo-agent-kit v1.2.0

## 少开会话，不降思考档位

L1 · Fast（默认快跑）：1–3 文件小修/配置/脚本/文档/小 Bug，主控精准定位文件与行号，直接按领域路由派 1 个 Fast-Worker、Frontend-Gemini 或 Developer；主控不写代码。免 Planner、黑板文件、worktree 与独立 Validator 会话，主控审 git diff + 复跑测试闭环。
L2 · Lite（常规弹性）：主控读关键代码写 ≤1 屏紧凑计划；Planner-GPT 按任务按需启用，有真实设计分歧、接口边界不明显或较高回归风险时派 1 个做 ≤150 行精简挑刺，清晰则免。按领域路由派 1 个 Frontend-Gemini 或 Developer 附精准上下文包执行。Validator 按任务决定：核心逻辑、安全/数据边界、缺完备自动化测试、较高回归风险或首轮返工则派独立 Validator 隔离实测；边界清晰、测试充分且低风险则主控审 git diff + 复跑测试闭环。
L3 · Heavy：高风险核心架构重构、难回滚变更、重大技术路线分歧或关键实验。启动前强制先向用户给出“L2 轻快 vs L3 重型（多出的步骤与预计耗时）”对比，等用户明示同意才启动，记 l3UserApproved=true。完整黑板（01-spec.md + plan_rev 权威计划），按需 worktree 隔离；主控(Gemini)起草紧凑方案 + 1 个 Planner-GPT 精简挑刺（≤150 行，只指真实隐患与更简路径，禁长篇论文）→ 执行 → 独立 Validator 隔离实测。
所有 Profile 的 thinkingOptionId 保持不变，提速靠减少会话与上下文，不降思考档位。

## 固定需求澄清

需求分析阶段固定执行 grill-me（不跳过、不靠猜）：L2 与 L3 必做，围绕需求决策树逐项澄清目标、边界/Non-Goals、异常与降级策略、验收标准。能通过读代码自查的事实先自查再问；其余向用户给出带推荐项的精准问题，直到关键歧义清零再推进。L2 精准紧凑，聚焦实质边界不凑废话；L3 深度问透并冻结 01-spec.md。L1 仅指令已 100% 明确、零歧义时免追问直派；凡需要需求分析或存在缺口，同样先做轻量 grill-me 问清再开工。

## 精准派工

只读探索可优先利用 Antigravity 内置轻量 research 子代理（免 Paseo 冷启动）。外部 Worker 必须附精准上下文包：精确路径+行号、相关调用者、不变量、可写范围、plan_rev、测试命令、停止条件、回报与输出预算；禁止让 Worker 从头通读全仓。实现回报只给改动、证据与实际阻碍，完整日志落盘不灌会话。

## Git 与隔离

Worktree 默认不开：单任务顺序开发且主目录干净时直接在当前仓切分支。仅四种情况开独立 worktree：① 多 Worker 并行写代码；② 主目录有未提交脏改动；③ 同时运行多套服务预览或长周期实验；④ 用户明确要求隔离。
L2/L3 一律从最新基线切 <type>/<short-slug> 分支，严禁在 main/master 直接大改；记录 baseSha、branch、useWorktree。无逐次明确授权，严禁 git push、git push --force、git reset --hard 丢弃未备份提交、删除未合并分支、改写远端历史。严禁提交 .paseo-runs/、临时日志、敏感配置或私图。main 未前移时经许可合入并删分支；main 前移或多分支必先在独立集成分支合入终验。
Worktree 禁 editable install 指回主仓，唯一产物外置；归档前查 list_workspaces(includeBackground: true) 与 git worktree list。
## 状态账本与升级流水线

9 个角色 Profile（新增 Frontend-Gemini）；退役 kit_planner_gemini，保留三个 paseoTools.enabled=false 的 Worker Provider。外部 10 个技能锁定 SHA 不变。

~/.paseo/kit-state.json 以 0600 原子写入版本、commit、仓库路径、安装参数、托管清单与最近 5 条历史；journal 保存 previousState 与每项原始配置/软链，精确回滚不覆盖无关宿主改动。

外部技能按 repoHash16-commit12 内容寻址缓存。detached HEAD 与全部所需 SKILL.md 验证通过后零网络复用，否则临时 clone、校验后原子发布。

upgrade.py：check / plan 默认只读；--to 的预览使用 git show，不切工作区。apply 在切目标前检查干净仓库，运行目标测试，继承状态参数，事务安装并强制终验；失败恢复配置、软链、状态和 Git ref。repair 原地重链，rollback 选择最近可回退 journal。清理保留历史依赖闭包，避免删掉回滚所需备份与缓存。

历史架构保留在 DESIGN_v2.5.md。

## 主控消息投递

Worker 执行中，新增约束/纠偏直接影响当前正在写的文件或方向时立即用 steer 注入当前回合；若随后异常中断/被取消导致 steer 丢失，恢复时补发一次。下一阶段独立任务，或不应打扰当前即将收尾的回合，用默认 queue。Worker 明显走偏、改错范围或正在跑耗时错误命令，立即 interrupt 止损。

## 临时子 Agent 前台可见（v1.1.1）

Paseo 0.18.1 只要传入已有项目的 `projectId` 即可避免侧边栏空壳项目。因此临时 Validator/Researcher workspace 与子 Agent 默认省略 `background`（不传 `background: true`），保持界面和 subagent 栏实时可见，归档后自然收起。仅用户明确要求后台静默时才启用 `background: true`。

## antigravity-accounts 隔离目录技能兼容（v1.1.2）

安装时为已有的非软链 `kit-home` 目录建立 `.gemini/config/skills` 软链，指向宿主全局技能目录，供隔离 Antigravity 会话读取全部 Kit Skills 与已安装的外部技能（含 `pptx`）。保持 `kit-home` 与 `.gemini` 的原有权限，新建父目录使用 `0700`，保留用户实体目录和第三方外部软链。自检报告各账号缺失技能，升级检查只读报告断链，repair 与事务回滚复用安装日志完成修复和撤销。

## 前端与审美硬路由（v1.2.0）

审美与前端严禁交给 GPT：凡涉及审美、UI/UX、前端页面/组件/样式/布局/动效、SVG/交互可视化、PPT 视觉版式，一律派 Gemini 侧；常规派 Frontend-Gemini（antigravity-worker/gemini-4-neon-xhigh，thinkingOptionId: xhigh），重要/核心/高视觉要求任务主控显式升 antigravity-worker/gemini-4-carbon-high（thinkingOptionId: high），边界清晰的小样式快改可用 Fast-Worker（gemini-4-hydrogen-high）。全栈后端 API/数据/算法归 Developer (GPT-6.1 Sol)；前端纯逻辑 TS 状态/单测/构建验证由主控按耦合度灵活决定，可交 Gemini 一气呵成，或按清晰接口拆给 GPT Developer/Validator 跑非视觉逻辑/测试，绝不让 GPT 写 UI 视觉代码或做审美评判。antigravity-worker 单账号撞配额时如实报 BLOCKED 交用户拍板，绝不偷偷降级回 GPT 写前端/审美。

## Workspace 首轮自主命名修复（v1.2.0）

Paseo 0.18.1 会把截断的用户首条提示词写入 workspace.title，title 几乎不为 null；旧规则仅在 null 时改名，导致自主命名失效。

新建专用 workspace 时 create_workspace 直接传 6–18 字清晰 title。已有当前 workspace 在首轮确立主题时，只要 title 为空（null），或明显是 Paseo 自动截断的用户首句原始提示词（口语提问/指令长句、末尾截断、与本轮首条消息前段重合），或属于本任务新建/独占工作区且标题仍是旧占位名，必须立即调用 rename_workspace({ title: "<6–18字清晰主题>" })；省略 workspaceId 即改当前 workspace，不等 title == null。唯一保留不覆盖的例外：多任务长期共用的常驻共享工作区，且 title 明显是人工设定的简短常驻名（非用户首句截断），且用户未要求改名。

跨会话恢复从 state.json 读 workspaceId；Session 名优先用 update_agent({ agentId: $PASEO_AGENT_ID, name }) 更新阶段状态。子 Agent 统一加角色前缀（[Frontend] / [Plan-GPT] / [Dev] / [Verify] / [Research]）。
