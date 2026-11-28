# paseo-agent-kit

一套面向 **Paseo** 的**通用多 Agent 调度底座 + 可插拔领域扩展包**，兼顾日常软件工程、全栈/前端开发、脚本自动化、数据分析、运维排障、文档/PPT 与 AI 科研训练场景。

## 核心特点

- **纯通用编排核心（`--packs core`）**：不绑定 Git 仓库、不绑定科研或浏览器，内置三档任务分级（`Quick / Standard / Deep`）、双门禁与四类停机红线、候选冻结对象独立验收、2 轮返工熔断、Subagent 归档与 Worktree 5 步安全收尾，以及**自主重命名 Session 与 Paseo Workspace**。
- **异构互补与成本倾斜**：
  - 主控：`Gemini 4 Neon (xhigh)`（备 `Carbon high`）—— 负责自然沟通、意图理解、方案仲裁、降噪翻译与收尾统筹；
  - 工程与独立验收主力：`GPT-6.1 Sol`（编码 `high`，规划与验收 `xhigh`，难活可拉 `max`）；
  - 极速轻量与试读：`Gemini 4 Hydrogen (high)`；
  - 高杠杆攻坚兜底：`GPT-6.2 Astra (xhigh)`（严格控量）；
  - 实时文献/网络/API 查证：`Grok 4.7 (high)`。
- **可插拔领域扩展包**：
  - `research`（Pack A）：实验预注册、防“数字张冠李戴”持久化结果账本 `results.jsonl`、防数据泄漏校验、HPC Slurm Heartbeat + `sacct` 巡检、出版级科研绘图/写作 Skills；
  - `frontend`（Pack B）：前端审美分工 + `paseo.json` Service 反向代理 + 主控 `browser_*` 截屏验收；
  - `docs`（Pack C）：新鲜读者试读 + 保数字去 AI 腔 + Anthropic 官方可编辑 `pptx`。
- **安全可回滚、零密钥入库**：所有宿主密钥与 `env` 均留在目标机本地；安装器先写 `0600` 事务日志，失败仅回滚本次新增项，不覆盖宿主无关配置或既有实体 Skill 目录。

## 在新机器上一句话安装

对新机器上的任意 Agent 说：

> 克隆我的私有仓库 `git@github.com:<你的用户名>/paseo-agent-kit.git` 到本地目录（如 `~/paseo-agent-kit`），严格按里面的 `INSTALL_FOR_AGENT.md` 运行安装与自检脚本（不要擅自修改其他宿主配置），并把脱敏后的校验收据贴给我。

## 手动常用命令

在仓库根目录执行（纯 Python 标准库，无第三方 pip 依赖，需宿主已安装 Paseo CLI / `@getpaseo/client`）：

```bash
# 仅装通用核心（保留宿主已有旧 Profile 供灰度过渡）
python3 scripts/install.py --packs core --keep-existing-profiles

# 安装全套（通用核心 + 科研/前端/文档扩展包），同时关闭 PR 自动强删 worktree
python3 scripts/install.py \
  --packs core,research,frontend,docs \
  --keep-existing-profiles \
  --disable-auto-archive

# 只读自检
python3 scripts/verify_setup.py

# 按事务日志精准回滚某次安装
python3 scripts/rollback.py ~/.paseo/kit-receipts/<timestamp>.journal.json
```
