# 验收和作业：先保存证据，再推进状态

## 三层验收

局部 preview_ok 用于快速反馈；provisional_metrics_ok 用于未封版指标；release_ok 需要冻结对象的独立正式验收。
冻结判据语义，接纳违反原契约的真实反例，不冻结探针数量。
Validator 独立起步，同 plan_rev 驻留复验；输出目录读 VERIFY_OUT_DIR。
先核 HEAD、git status --porcelain -uall 与实际导入路径，不匹配就 BLOCKED。
同一候选的全仓重门禁只跑一次，各方引用同一有效日志；作者内循环跑反例和影响闭包。

## 2+1 硬熔断

按 plan_rev 全局及各 scope 统计收到独立 validator/ci FAIL 的不同候选数，取最大值；同候选多条 FAIL 只计一次，BLOCKED 不消耗额度。
两个候选失败后只允许唯一诊断候选；其 author 提交与 validator/ci 验收共用名额，可沿用准入标记。第三个候选失败后 locked_replan_required，拒绝新候选。
换 producer_id 或缺陷标签不清零；重规划须重新明确授权、边界与预算，不能改标签继续普通修。
回执 receipt_id 幂等，历史 FAIL/BLOCKED 永不覆写；旧候选回执标记 superseded。
state.json 仅是视图，放行必须重新从冻结记录和 receipts 推导。

## Submit-and-Yield：作业寿命独立于对话

预计 >2 min 的训练、跑批或构建先提交并核实 job_id、日志、输出与恢复路径。
执行者报 SUBMITTED 后交还控制权，不用 sleep、tail 或 squeue 死等。
常驻服务归 paseo.json 的 workspace_script（type: service）托管，记录端口与健康检查。
确定性采样器在唤醒前调用 monitor-check；queued/running 无新里程碑只写 heartbeat.log。
failed、unknown、completed 或新 milestone 才发一次去重事件。
通知绑定 {serverId, leadId, generation}；没有授权单向通知通道时保留账本供检查点读取，不开放叶子调度权限。

## 五步工作区收尾

1. 外置唯一产物与日志；停写或交接，核远端排队、数组任务和路径依赖。
2. 多分支或基线前移时在独立集成分支合成并终验。
3. 按授权更新目标分支，记录实际合入 SHA 与分支去向。
4. 先 archive_agent；共享区只归档会话。专用区核无共享 backing checkout 引用后 archive_workspace，不强制删除。
5. 核 removedDirectory、git worktree list 与持久产物；未自动移除的临时目录仅按明确授权清理，再处理已合并分支。

## 跨机能力不对称

先按目标 serverId 查实际工具能力；读写、浏览器、归档可能不对称。
不能因本机支持就假设远端支持，也不绕过真实拒绝。受阻支线记 deferred_blocked，绑定责任人与恢复条件。
