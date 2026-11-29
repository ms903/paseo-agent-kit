# Changelog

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
