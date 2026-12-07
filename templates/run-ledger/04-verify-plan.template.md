# 04 · 独立验收测试计划

- **绑定 Plan Revision**：`rev-1`
- **交付类型**：`code` | `document_or_data` | `ops_or_readonly`
- **冻结验收对象**：
  - 代码类：`base_sha` = ``，冻结 `candidate_sha` = ``，干净校验 checkout = ``
  - 非代码类：交付文件路径与 SHA-256 = ``
  - 运维类：目标环境与授权动作清单 = ``

## 1. 对象匹配硬门（任一不匹配立即停止报 `BLOCKED`）
- [ ] 校验 `git -C <checkout> rev-parse HEAD == candidate_sha`
- [ ] 校验 `git -C <checkout> status --porcelain` 为空
- [ ] 校验被测源码/模块实际导入路径落在 `<checkout>`（非主仓 editable install）

## 2. 验收项映射（一一对应 `03-final-plan.md` 中的 `AC-*`）

| 验收编号 | 检查内容 | 必跑命令 / 实测方法 | 通过标准 | 持久化日志输出路径 |
|---|---|---|---|---|
| `AC-1` | | | | `$VERIFY_OUT_DIR/ac1.log` |

## 3. 归档前证据交接
- 主控收到 `05-verify-report.md` 后，先将上述持久化日志复制到黑板 `evidence/` 目录，再执行归档。

## 证据状态

preview_ok / provisional_metrics_ok 不替代 release_ok。作者提交，独立 Validator 或 CI 签 PASS。长作业 Submit-and-Yield 报 SUBMITTED；workspace_script 托管常驻服务，monitor-check 过滤常态观测。视觉首轮由 Frontend-Carbon 负责，任务包不预计算像素坐标。
