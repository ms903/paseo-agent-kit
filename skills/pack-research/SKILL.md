---
name: pack-research
description: Pack A 领域扩展包：AI 科研、深度学习模型训练、消融实验、数据分析、出版级科研绘图/写作与 HPC Slurm 作业 Heartbeat 巡检规范。仅在科研/训练/实验任务按需挂载。
---

# Pack A · AI 科研与模型训练扩展包

> 挂载条件：任务涉及模型训练、数据预处理、消融实验、指标分析、论文级图表/写作或 HPC 集群作业时激活。

## 1. 实验预注册冻结与三层验证

- **预注册冻结**：跑正式指标前，在 `01-spec.md` 冻结实验假设、主指标与方向、独立数据划分单位（`patient / subject / session / scene / time` 防泄漏）、随机种子与反驳/停止条件。看完指标后临时加做的分析必须显式标注 **`[探索性 Exploratory]`**。
- **三层验证互不替代**：
  1. **冒烟层**：1–2 step 前向/反向/梯度/非 NaN 与 shape 检查（仅证明代码可跑通）；
  2. **恢复与防泄漏层**：实际重载 checkpoint 再跑一步验证恢复一致，实查划分交集零泄漏、预处理仅在训练侧拟合、mask 与分母口径无误；
  3. **科研结论层**：冻结划分 + 强基线 + 完整正式运行产出，才允许支撑“指标提升”结论。
- 联动宿主前置训练规范（若存在）：`deep-learning-training`。

## 2. 防“数字张冠李戴”结果账本

- 训练与评测脚本将原始指标（强制包含 `run_id`、`attempt`、`commit`、`seed`、`split`、`metrics`、`artifact_dir`）追加写入**受管 worktree 之外的持久化实验目录**（避免 PR/worktree 归档竞态丢数据）。
- 主控核验原始输出文件后，单写登记进黑板 `results.jsonl` 索引（按 `run_id + attempt` 幂等识别重试结果，避免重复登记）。
- **绘图与写作硬规**：绘图脚本直接读取持久化结果文件；写作 Agent 引用任何指标必须绑定 `run_id + metric_key`（或由脚本渲染表格），严禁凭聊天记忆手抄数字。

## 3. 科研绘图与学术写作 Skills 路由

- **数据图与消融/训练曲线**：默认启用 `scientific-visualization` 作为出图合同（色盲友好配色 + 非颜色第二编码、期刊尺寸快照、矢量 PDF/SVG 与高 DPI）；遇库 API 查 `matplotlib` / `seaborn`；ML 曲线/消融/热力图取 `academic-plotting` **仅数据图章节**（禁用不可复现的 AI 生图架构图）。按图型决定误差条（SD/SE/CI 与样本量 $n$）与双格式导出，不强求探索草图双导出、不给纯 loss 曲线硬塞误差条。
- **科研正文与审稿**：正式论文与实验正文用 `scientific-writing`（证据 ID 绑定、保留阴性结果）；独立方法学与统计审稿用 `scientific-critical-thinking`（供 Validator / Specialist-Astra）。

- **论文双模型分工**：Related Work / 多篇 PDF 文献矩阵交 Neon-Worker 或 Carbon；Method 公式张量核对与 Rebuttal 辩驳交 Developer / Planner-GPT / Specialist-Astra。必须绑定 results.jsonl 的 run_id + metric_key，严防高思考档猜数；Gemini 核事实后去官腔收口。

## 4. 长周期训练与 HPC 作业（`cityu-hpc` / `eehpc`）巡检

- 获授权提交作业后，在持久黑板登记：**集群名 + `job_id` + 作业目录/脚本/输入/日志/输出全路径 + `heartbeat_id`**。
- >2 min 作业采用 Submit-and-Yield，核 job_id 与日志后报 SUBMITTED。常驻服务由 paseo.json workspace_script 管理；确定性采样器调用 monitor-check，常态只写日志，异常或新里程碑才去重唤醒。
- **终态判定**：`squeue` 查不到后必须查 `sacct`（`State` / `ExitCode`）并核对预期产物落盘；暂查不到记“待核实”。监控到期时，对**排队中、运行中与状态未知**的全部未终结作业一律交接或请示续监。
- 归档 worktree 前须确认包括**排队中作业与数组任务**在内的全部路径不依赖该 worktree；归档 Paseo 会话**不会**取消远端 Slurm 作业（取消须显式 `scancel`）。

## 5. 内循环只重算受影响输入

确定性分词/解码/特征按 `(数据版本, split, 变换配置)` 哈希分片缓存，调参不重跑预处理；拟合统计仅来自训练 split，键变化才失效。先跑 1–2 step 小批冒烟与 checkpoint 重载快检，再用冻结 split 全训形成正式结论。

多图脚本按单图细粒度输入键 `(recipe + 公共助手 + 配置 + 数据指纹 + quality)` 缓存，无关图修改不连坐失效；全量首建用 Agg + 多进程并锁 `OMP_NUM_THREADS=1`，选择单图不得导入无关重数据。

科学动图分 draft/final：必须在完整采样序列上完成滤波与数值计算，严禁先降采样输入再滤波。draft 仅从计算结果抽 4–6 个关键帧拼独立静态检查条带，不塞入正式幻灯片图框；final 才编码全帧调色板 GIF，并核验帧数、时序与实际播放。

未封版指标记 provisional_metrics_ok；正式结论仍须冻结实验与独立验收。
