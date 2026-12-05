# v1.5.0 · 短提示词与确定性权限事务

日常问答直接回答，局部修改只派一个执行者，复杂任务再加载协作手册。权限由安装器同步到每个有效 AGY HOME，用户配置随事务保留并可恢复。

## 三层提示词各司其职

- `notes` 是≤150 B 的选人名片；`systemPrompt` 只留每回合必用的路由、安全与核收规则。
- `config/agent-profiles.template.json` <15,000 B，两个 Paseo-Lead 提示词各≤3,000 B；13 个稳定角色的 ID、名称、图标、颜色、模型、模式、思考档和 options 不变。
- `skills/paseo-orchestrate/SKILL.md` <8,000 B，提供复杂协作的单一操作手册；不在角色卡重复展开完整流程。

## 四档分流与消息协议

L0 Direct 面向已知事实、纯问答、≤2 次只读或单条 <5s 查询，不派工、不查角色、不改名。L1 Fast 面向小范围可逆写入，必派且仅派一个 Fast-Worker；UI 视觉用 Frontend-Gemini，免黑板/Planner/Worktree/独立 Validator。L2 Lite 按需规划和验收；L3 Heavy 必须先获用户明示同意，再走 Planner 与冻结独立验收。

首次派工查询一次 list_profiles，同会话复用；重载或缺失才重查。同批并行派完即收尾，禁轮询；主控本地只读命令 <5s 且 WaitMsBeforeAsync:10000，意外后台任务收口或终止。

下行 Codex 增量用 steer、跑偏用 interrupt；AGY/Grok 即时改向显式 interrupt，附完整有效约束，发前核状态。非紧急后续用 queue，禁先 queue 再 steer。叶子仅自然结束由 notifyOnFinish 回传。主控预登记 slot/rev，独立核产物与证据，过期/重复通知不计完成；未齐静默归档一次性叶子，齐后一次总交付。取消异常先按 cwd 查重认领；Stop 暂停队列或 Daemon 重启先按槽对账再续未完成项。

## AGY 配置按目标独立合并

模板 `config/agy-permissions.template.json` 同时管理 `toolPermission: "always-proceed"`、`allowNonWorkspaceAccess: true` 与 `permissions.allow/ask/deny`。用户显式设置的 `strict` 保留，并由自检报 `AGY_SETTINGS_STRICT_CONFLICT` 拦截。

`agy acp` 的细粒度规则受云端 `permissionsV2` 实验开关门控。未开启的账号依靠 `always-proceed` 消除常规命令审批卡顿，由 Worker `accept-edits` 与任务契约控界；开启的账号自动遵循 `deny > ask > always-proceed`。

目标为宿主 `home_dir/.gemini/antigravity-cli/settings.json`，以及所有合法非 symlink `profiles/<id>/kit-home/.gemini/antigravity-cli/settings.json`；不写历史 home/。目录链或目标含 symlink 拒绝，目标必须是 JSON 对象，permissions、规则列表及顶层标量类型须合法。全目标预检完成后才写任何配置，dry-run/check/plan 不建目录或文件。

四个占位符渲染为规范 POSIX 绝对路径。隔离目标中的 HOME 仍为真实 home_dir，TARGET_GEMINI 与 TARGET_GEMINI_CLI 指该目标自身目录。deny 仅保护明确敏感路径，不封整棵 .gemini/账号目录，skills 与 brain 仍可读取。

保留其他顶层键与自定义规则顺序；从上次 managed.agySettings 移除已退役受管规则，再按序去重追加当前规则。日常命令、测试/构建及 /tmp 文件操作 allow；推送、重置、删除、联网/安装等 ask；sudo、强推、破坏性重置和明确凭据路径 deny。用户更严格的既有规则仍保留。

### 写入和回滚的归属

写前将存在文件的原字节存入 `kit-receipts/<stamp>.agy-<idx>.bak`（0600），journal 记 previousMode、时间戳、afterHash、added、带原索引的 removed，以及标量的存在性、原值、安装值和变更状态。新父目录经 createdParents 登记后以 0700 创建；目标由 private_json 原子写为 0600。收据只给路径、数量、状态与变更标量键名，不回显配置内容。

回滚逆序处理 AGY 目标，先于 createdParents 清理：
- 当前字节匹配安装后指纹：原来不存在则删除；原来存在则用私密备份逐字节恢复原内容、权限和时间戳。
- 当前仍是合法对象但有后续编辑：仅撤销本次 added、恢复 removed；本次改过且当前仍等于安装值的标量恢复原值或移除，保留用户后改的标量与新增字段/规则，以 0600 写回；原来不存在且撤销后为空则删除。
- 当前被换成 symlink、目录或损坏 JSON：保留并报 ROLLBACK_SETTINGS_CONFLICT；其余独立目标继续撤销。

`upgrade.py --repair` 同步新账号；check/plan/dry-run 输出脱敏目标摘要。cleanup 保留被存续 journal 引用的私密备份，清理无引用 `.agy-*.bak`。verify_setup 只读检查全部目标存在、非 symlink、0600、合法对象、模板标量与规则齐备，并拦截用户显式 `strict`。

## 源码依据与验证边界

- [AGY 官方 settings schema](https://antigravity.google/schemas/v1/settings.json)：规则 action(target) 正则、deny > ask > allow、toolPermission 枚举与默认值。文件规则约束文件工具，不是解释器或 shell 的操作系统沙箱；命令 allow 也不等于任意组合命令的安全证明。
- Live-2 真机实测与 `jetski/cli/daemonsettings/daemonsettings.go`：`agy acp` 按账号的云端 `permissionsV2` 开关选择权限路径，未开启时读取 V1 `toolPermission`。
- 本机 Paseo 工具实现：`@getpaseo/server/dist/server/server/agent/tools/paseo-tools.js` 的角色映射与归档接口；`agent/agent-messages/delivery.js` 的静默通知合并/暂停队列；`@getpaseo/plugin/dist/server/acp-internal/connection.js` 与各 Provider 的消息转向差异。
- 账号插件 `antigravity-accounts/server/profiles.ts` 的有效 kit-home 路径。源码探针与交叉核查记录由 rev-1 权威方案保存，历史设计档保持归档。

隔离 unittest 验证安装、升级、拒写、漂移和回滚；真实工具审批、跨窗核收、实时插话及延迟由独立 Validator 后的 Live E2E 验证，不能用静态字符串测试替代。
