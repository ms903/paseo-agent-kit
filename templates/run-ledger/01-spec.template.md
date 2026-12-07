# 01 · 需求与规格冻结（SPEC）

- **任务标识**：`YYYYMMDD-<task-slug>`
- **任务档位**：`L1` | `L2` | `L3`
- **挂载领域包**：`core`（按需加 `research` / `frontend` / `docs`）

- **baseSha**：
- **branch**：`<type>/<short-slug>`
- **useWorktree**：`false`（仅四种隔离场景开启）

## 1. 目标与背景
- 要解决的核心问题：
- 预期交付物：

## 2. 边界与不做项（Non-Goals）
- 明确不做：

## 3. 约束与验收口径
- 环境/性能/安全/兼容性约束：
- 核心成功标准（`AC-1`, `AC-2`, ...）：

## 4. 领域冻结项（仅挂载对应 Pack 时填写）
- **Pack A（科研/ML）**：假设、主指标与方向、独立数据划分单位（防泄漏）、随机种子、反驳/停止条件、持久化结果目录。
- **Pack B（前端/UI）**：视觉/布局约束、关键交互路径、目标浏览器/视口。

## 证据状态

preview_ok / provisional_metrics_ok 不替代 release_ok。作者提交，独立 Validator 或 CI 签 PASS。长作业 Submit-and-Yield 报 SUBMITTED；workspace_script 托管常驻服务，monitor-check 过滤常态观测。视觉首轮由 Frontend-Carbon 负责，任务包不预计算像素坐标。
