---
name: paseo-orchestrate
description: 以授权、所有权和证据组织复杂协作；按需加载验收、作业与上下文交接参考。
---

# 从目标走到可用结果

需要多角色协作时，先明确交付对象、唯一作者与验收依据，再创建任务。
简单问题直接回答；已有授权内的必要动作连续完成，不重复讨批。
Paseo 原生技能负责 API 语法、主机寻址与服务管理，本技能只定义协作契约。

## 先做三个独立判断

### 授权轴：这轮允许做到哪里

区分只读诊断、指定修改与外部发布。
分析深度不等于修改权限；要求详细方案不自动授权实施。
已有明确授权就推进，只有影响目标、成本或不可逆后果的缺口才需要决策。
把必要修复列为 Must-Fix，把无关重构和新平台列为 Optional，默认不捆绑。

### 所有权轴：谁负责把结果做完

主控负责方向、任务接口、依赖、综合与验收接纳。
主控严禁编业务代码，也不亲跑 SSH、运维、编译、DB 和部署。
任务包写清结果与约束，不预计算像素坐标、精确行号或待抄代码块。
同一写域和状态机始终只有一个执行作者。
只有资源与交付接口独立才并行；共享 CPU、IO、GPU 须有明确占用人。

### 证据轴：结果支持哪一级结论

preview_ok 代表局部可看、可反馈，不代表发布。
provisional_metrics_ok 代表未封版科研指标可讨论，不代表正式结论。
release_ok 来自干净冻结对象的独立验收，主控和作者不能自签。
FAIL 与 BLOCKED 是追加事实，不能用手改 state.json 覆盖。

## 用 L0–L3 导航，不增加仪式

- L0 Direct：问答或短只读查询，直接交付，不创建代理或改名。
- L1 Fast：小范围可逆修改，一名合适作者完成并验证。
- L2 Lite：有耦合或不确定性时明确接口，按需分析和独立验收。
- L3 Heavy：高风险、难回滚、关键实验或重大路线分歧，先冻结契约。

档位不绑定额外审批；实际授权和风险决定下一步。
非 L0 首轮同步 update_agent 与 update_workspace 短名，保留有意义的共享区名称。

## 四个原语足够承载协作

### Contract：冻结要解决的问题

冻结前先读代码与现况，自查仓库、配置或日志可核事实，能自查的不反问用户。
L2/L3 或有缺口的 L1，对目标、边界/Non-Goals、异常与降级策略、验收口径存在的真实歧义执行 grill-me：
给出带推荐默认项的精准紧凑问题问清，不靠猜，再冻结 plan_rev、目标、约束、范围和可观测通过条件。
L0 问答或已 100% 明确零歧义的任务不硬凑题，直接推进；契约冻结后，执行中途不对契约内常规动作重复讨批。
冻结判据的语义，不冻结测试数量；真正违反契约的反例必须接纳。
新偏好留在后续，不在复验中移动目标。

### Assignment：把可完成的责任交给作者

给出 slot、plan_rev、输入位置、写域、接口、资源与完成条件。
说明已验证事实、当前未知和必要恢复路线。
Type A 只读分析仅交结论、出处、反例、建议与未核实项。
Type B 执行构建交实际改动、验证命令、退出码、日志与缺口。
Type C 独立验收交冻结对象、PASS/FAIL/BLOCKED 与最小反例。
不要让分析者编造改动与退出码，也不要把作者自评当独立证据。

### Capsule：只带下一个人需要的事实

跨模型、换阶段或独立首验，用纯事实胶囊，不传作者辩护历史。
同一作者连续迭代优先 Resident，沿用原 agentId 与有效进展。
具体选择见 [上下文与交接](references/context-handoff.md)。

### Receipt：让状态可追溯

以 receipt_id 幂等登记，绑定 plan_rev、candidate、role、scope 与 producer_id。
旧候选迟到回执保留为 superseded，不晋级当前候选。
完整日志放持久目录，聊天只给决定下一步的结果与反例。
消费一次性叶子的回执后，同回合先 archive_agent，再回复用户。
驻留作者保留到确认收口，独立验收者可在同契约下驻留复验。

## 角色选择围绕当前未知

17 个角色中，Paseo-Lead (Astra 6.3 / Neon / Carbon) 是并列主控，按任务选一个。
Astra 主控统一通过 Paseo MCP 派单，禁止 Codex 内置子代理 spawn_agent；审美、UI、前端视觉和 PPT 版式必须跨模型交给 Gemini，不亲写或裁决。
三站启用 Astra 6.3 前逐站确认 `codex-cli >= 0.177.1`。

Astra 6.3 主力梯队：Developer 做后端、算法、数据和测试，Planner-GPT 只读挑刺，Validator 独立验收，Specialist-Astra 按授权诊断或定向修复。
Sol 6.1 梯队：Developer 做轻快开发，Validator 从新上下文对 Astra 候选做异构交叉验收。
Researcher-Grok 查证来源。
Frontend-Carbon 负责首轮视觉语言、母版与复杂版式冲突。
Frontend-Gemini 负责常规视觉实现与驻留迭代。
Neon-Worker 做通用实现，Fast-Worker 做小范围定值修改。
Solo-AGY (Neon / Carbon / Argon) 是内部 Planner + Hydrogen 单会话闭环，默认不外派。
多路并行、独立验收、专职视觉或跨天作业切换 Paseo-Lead。

## 用确定性工具守门

scripts/orch_ctl.py materialize 从薄角色卡生成 create_agent 参数。
Codex options 原样放入 settings.features，保留双层 features 嵌套。
只读任务必须满足安全沙箱底线；隔离声明不豁免 full-access 禁令。
Astra 主控可直接使用模板默认 max。切换模型或用 --override-thinking 指定 max/ultra/persistent 时，须经用户明确授权并传 --user-override。
通过 --capabilities 核对宿主支持的思考档；授权不豁免物理能力、语言、安全或验收约束。
同模型按控制面与叶子分开匹配；普通叶子切换到 Astra 或 Neon 时按通用执行叶子物化。
freeze 拒绝脏 checkout，记录候选和矩阵；record-verdict 追加独立回执。
status 从冻结账本与回执派生状态，不信任手改 state.json。
monitor-check 在唤醒前去重过滤，普通运行观测只入日志。

## 转向先看返工代价

已完成的代理直接续发；仍有效的在途动作才考虑 steer。
旧路径作废立即 interrupt；queue 只用于零返工追加。
AGY/Grok 即时改向使用宿主支持的明确中断能力。
新 rev 或中断后，作者先只读盘点磁盘与本轮长进程，禁盲清 git reset/clean。
中断不等于撤销磁盘或远端作业；复用有效进展，只定向处理作废任务。

## 按触发条件加载参考

需要冻结验收、2+1 熔断、长作业、跨机收尾时，读
[验收与作业](references/verification-and-jobs.md)。
需要换作者、隔离 A/B、原生 Fork 或主控换代时，读
[上下文与交接](references/context-handoff.md)。
领域证据只在对应 pack 维护，不在角色卡重复展开。
工具调用语法以宿主原生技能与实际 schema 为准，不复制第二套 API 手册。

## 交付让读者能继续行动

遵循 human-output-gate，先给结果和关键证据，再给真实缺口与责任人。
所有面向用户回复：禁输出 idle、结束当前回合、等待回调、挂起 Turn 等内部调度术语。
