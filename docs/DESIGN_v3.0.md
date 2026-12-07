# v2.0.1 · 零补丁编排架构

## 五层单一事实源

Paseo 原生技能负责 API、serverId 和服务生命周期；薄角色卡负责身份、模型、权限与回执类型；paseo-orchestrate 负责协作契约；human-output-gate 负责清晰表达；领域 pack 负责科学或视觉证据。脚本作为这些契约的确定性执行门，不再以提示词口号模拟状态机。

## 四原语组织责任

Contract 以 grill-me 作为冻结前置：先自查代码与现况中的可核事实，能自查的不问；L2/L3 或有缺口的 L1 对目标、边界/Non-Goals、异常降级与验收口径的真实歧义，用带推荐默认项的紧凑问题问清再冻结 plan_rev。L0 问答或已 100% 明确零歧义的任务不凑题直推；契约拍板后不对契约内常规动作重复讨批。

Contract 冻结目标与验收语义；Assignment 交出完整执行责任；Capsule 跨阶段传纯事实；Receipt 追加记录候选绑定证据。主控只管理控制面，作者不自签 PASS，独立 Validator 从新上下文起步，同契约驻留复验。

## 确定性门禁

scripts/orch_ctl.py 提供 materialize、freeze、record-verdict、status、monitor-check 五个 CLI 子命令，也可导入 execute。
materialize 保留 settings.features.features.multi_agent_v2 嵌套，拒绝拍平、只读越权与未批准升档；用户 override 继承语言、安全和验收底线。
freeze 拒绝脏树；非 Git 文件以 SHA-256 指纹冻结。record-verdict 按 receipt_id 幂等追加，过期回执不晋级。按 plan_rev 全局及 scope 统计独立 FAIL 的不同候选，取最大值；两候选失败后只允许一个诊断候选，其提交与验收共用名额，三候选失败锁死新准入；BLOCKED 不扣额度。
status 忽略手改 state.json，从冻结对象与回执推导 releaseAllowed；可传 checkout 实查 HEAD 与干净度。本地账本防误判，独立身份可信性仍由受保护 CI 或宿主权限保证。

## 上下文与长作业

Resident 续同一作者；Fact-Boundary Capsule 用于换模型、阶段与独立验收。原生 Fork 只在四同条件与实际宿主能力满足时启用，Web UI 文本分叉不视作原生缓存。
Submit-and-Yield 将作业寿命与会话分离。常驻服务由 paseo.json workspace_script 管理；monitor-check 每次入日志，常态零唤醒，仅异常、终态和新里程碑去重通知。

## 平滑升级与恢复

保留全部 13 个旧 ID，新增 Frontend-Carbon；AGY 叶子统一拒绝 full-access。packs、外部 pinnedCommit 与弃用清单不变。
安装器沿用既有私密备份、0600 原子写、AGY 权限合并与 symlink 拒绝。隔离真实历史版本安装、升级与 rollback，配置和 kit-state 逐字节恢复，技能链接与目录恢复原状；旧源目录须保留以维持回滚链接。
验收以行为和故障回放为准，删除死字节上限、三行限制与短语锁。渐进披露 references 随整个技能目录软链可读。
