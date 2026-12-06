# v1.6.0 · 驻留作者与双层反馈

`plan_rev=v160-r1`。用户持续打磨同一目标时，复用热会话与兼容进展，先交局部反馈，确认收口后再做冻结全验。实现落在现有角色卡与三个技能正文；不新增 Skill、权限、角色或锁定依赖。

## 驻留到收口，快检不替代发布

槽位 `{lifetime, agentId, plan_rev, edit_rev, gate_state}` 区分一次性与 resident。后者在 preview_ok 后保留作者，续作只给差量、最新预览或关键报错；全日志与历史图留盘。6–8 轮、窗口 >80% 或证据串台时，以 ≤30 行交接单在安全点原子换绑作者。用户确认收口，冻结完整源跑完正式门禁达到 release_ok 后才归档。

同一 agentId 保留任务语境，不保证服务端 Prefix/KV-Cache 命中。稳定前缀和少量最新输入有利于复用，但收益还受缓存期限、路由、媒体与上下文管理影响；本次没有把理论缓存收益写成实测速率。

## 转向以返工代价拍板

发前核状态、写权与资源：已结束直续；Codex 在途动作仍有用且下一步能在作废写入前采纳才 steer，随后一次有界观测确认卡住作废长命令时补一次 interrupt；作废路径直接 interrupt。AGY/Grok 即时改向显式 interrupt；queue 仅零返工纯追加收尾。独立资源可新开槽，同写域始终一个作者。

中断不回滚磁盘，也不保证 detached 进程或远端任务停止。原作者先盘点改动与进程，隔离版本目录，定向核停本轮作废作业再写同路径；五元组核收拒绝旧结果晋级。

## 将重算边界缩到受影响单元

存量触碰即解耦，单靶与全量入口调用同一函数；新建多目标脚本原生模块化、可寻址，500 行仅评审信号。选 A 不导入 B 的重数据/媒体。

- 软件：靶向单测/调用者检查 → 冻结全仓回归。
- DL：按数据版本/split/变换配置缓存，1–2 step 与重载 → 冻结 split 全训。
- ETL：Parquet 分区指纹、边界样本守恒 → 全表对账。
- 前端/PPT/文档：局部预览 → 全站/成册结构、跨页与动效终验。

自动快检目标 <15–30s 是构建方向，不是本次测得的跨场景延迟保证。Carbon high 仅首轮母版/复杂冲突，常规视觉由驻留 Neon xhigh 完成，成批定值交 Fast-Worker。科学动图始终全采样计算后抽关键帧，final 再编码全帧。

## 技术依据归档

本次以两轮互评的本地证据为依据：`20261206-inner-loop-speedup-research/evidence/astra_r2.md` 与 `carbon_r2.md`；以下实现细节集中归档，不进入常驻角色卡。

- `@getpaseo/server` 的 `agent/agent-messages/delivery.js`：忙碌投递可能经 `clearUrgency` 退到回合末；同步 steer 回执不证明及时采纳。
- `activity-curator.js` 的活动摘要可将 running/completed 的同一命令渲染成相同文本；不能拿摘要单独判断工具仍在跑。互评记录的合成记录测试退出码为 0。
- `codex-app-server-agent.js` 的 turn/steer 与工具边界：同步长命令占用期间，不保证新增约束先于旧命令副作用生效。原始事件的 turnId/callId/status 比摘要更有区分力；缺证据时不轮询凑结论。
- [LibreOffice PDF 导出参数](https://help.libreoffice.org/latest/en-US/text/shared/guide/pdf_params.html)：7.4+ 命令行 JSON `impress_pdf_Export` 的 `PageRange` 可限制页范围；它不保证避免加载全包。首选项目 `--slides N` 单页轻包，保留 `{slideId, logicalNo, total, section, layoutId}`；无生成器才用导出范围。
- [Gemini 图像理解](https://ai.google.dev/gemini-api/docs/image-understanding#media-resolution)说明媒体分辨率影响输入成本；每轮只给当前目标图，必要时加一张标明基准图。
- Prefix/KV-Cache 是输入复用机制，不消除实际工具执行和全量构建成本；同 ID 驻留首先解决上下文重建与旧证据串台。

## 发布与恢复合同

模板 <14,850 B，Lead 各≤3,000 B，notes≤150 B，编排技能 <8,000 B；13 角色非文案字段对齐 911ba3e，packs 与外部 pinnedCommit 不变。AGY 权限事务沿用 toolPermission always-proceed、allowNonWorkspaceAccess true 与既有更严格规则；不改外部锁定 pptx。

隔离测试覆盖真实 51725e8 基线升级与逐字节配置/状态恢复、旧技能链接恢复。回滚恢复安装归属项，不倒退用户后续编辑；旧源目录须保留以便链接仍可读。单测证明配置、协议和升级恢复合同；真实跨 Provider 中断时序及项目局部构建延迟需在各自运行环境测量。
