# Changelog

## v2.1.0 — 2026-12-12

- 保留 14 个稳定 ID，新增 Astra 主控、开发和验收，共 17 个角色。Paseo-Lead (Astra 6.3 / Neon / Carbon) 并列主控，6 个控制面角色均执行 grill-me。
- Astra 6.3 负责主力开发、只读挑刺、独立验收和诊断；Sol 6.1 保留轻快开发与异构交叉验收。三站启用 Astra 前须逐站确认 `codex-cli >= 0.177.1`。
- Astra 主控默认 max；切换模型或显式请求 max/ultra/persistent 需 --user-override，不能绕过宿主能力校验。同模型按权限分层匹配，叶子不继承主控权限。
- 自检覆盖 7 个 Codex 角色的子代理开关、思考档和权限漂移；新增 v2.0.1 升级与逐字节回滚测试。

## v2.0.1 — 2026-12-07

- 原生恢复 grill-me 需求消歧闭环，常驻 5 个主控角色卡与 Contract 原语，零外部依赖。
- 先自查可核事实，仅对真实歧义用带推荐默认项的紧凑问题问清；明确不凑题，契约拍板后不重复讨批。
- 同步 DESIGN v3.0、版本文档与控制面契约防回退测试，9 个叶子角色保持不变。

## v2.0.0 — 2026-12-07

- DESIGN v3.0：薄角色卡、渐进披露技能、纯表达门与领域包分层。
- 新增 orch_ctl.py：安全物化、冻结、幂等回执、派生放行与去重监控。
- 保留 13 个稳定角色 ID，新增 Frontend-Carbon；Solo-AGY 明确单会话闭环。
- 保留历史安装、权限合并与精确回滚合同，新增事故回放测试。

## v1.3.0 — 2026-12-04

- 封禁 AGY 内置子代理、工作流、定时与非守护后台任务，主控派单即收尾。
- 修复 Paseo 0.19.1 公开 Client API 探测、隔离 HOME 默认目录和 daemon.tools 开关兼容；保持脱敏与只读契约。
- 同步默认 steer/持久化 queue、localhost 端口预览与 Tunnel、工作区元数据及脏 worktree 归档保护；配额判断覆盖当前及可切换账号。
- 增补新旧连接、工具开关、隔离账号与 v1.2.0 → v1.3.0 升级回滚测试；10 个外部技能锁定不变。

## v1.2.0 — 2026-11-29

- 新增 Frontend-Gemini，共 9 个角色 Profile；前端与审美一律派 Gemini（常规 neon xhigh / 重要 carbon high / 轻量 hydrogen high），禁止 GPT 承接视觉实现或审美裁决；全栈后端归 Developer，前端纯非视觉逻辑与测试由主控按耦合度灵活分配。单账号配额阻塞如实报 BLOCKED，不降级回 GPT。
- Frontend-Gemini 使用通用 ACP，auto_accept=false，安装时优先实测选择 accept-edits；安装、自检及升级/回滚测试覆盖新增角色。
- 修复 Workspace 自主改名：首轮确立主题即识别并替换 Paseo 自动截断的用户首句标题，不再等待 title 为 null；保留长期共享区人工简短常驻名。

## v1.1.2 — 2026-11-29

- 自动为 `antigravity-accounts` 隔离账号建立 `kit-home/.gemini/config/skills` 全局技能软链，并纳入自检、修复与回滚，解决 Antigravity 会话看不到 `pptx` 及全部 Kit Skills 的问题；保留隔离目录权限和用户已有目录、外部软链。

## v1.1.1 — 2026-11-29

- 临时 Validator/Researcher workspace 仅保留必传 `projectId` 防侧边栏空壳项目，移除默认 `background: true`，修复运行中子 Agent 在界面与 subagent 栏不可见的问题；仅用户明确要求后台静默时才启用 `background: true`。

## v1.1.0 — 2026-11-28

- L1/Fast 单 Worker、主控直验；L2/Lite 单 Developer，Planner-GPT 与 Validator 均按任务按需启用；L3/Heavy 须用户明示同意，单 Planner-GPT ≤150 行挑刺。
- 需求分析固定 grill-me：L2/L3 必做，L1 有缺口必做；先自查代码事实，再带推荐项问清关键歧义。
- 8 个 Profile，退役 Planner-Gemini；思考档位和 Worker 硬隔离不变。
- 明确 Git 分支与四种 worktree 开启条件。
- 新增私有状态账本、内容寻址外部技能缓存、事务升级/修复/回滚及只读计划。


## v1.0.0

- 首版通用编排核心与 research/frontend/docs 领域包。
- 9 个 Profile、三个隔离 Worker Provider、锁定外部技能与私有安装/回滚日志。
