---
name: pack-frontend
description: 前端/Web/可视化协作：Gemini 负责视觉实现，隔离构建与实际浏览器验收。
---

# 让实际页面与交互决定是否交付

## 视觉只派 Gemini

全部 UI/UX、页面、组件、样式、布局、动效、SVG、交互看板、PPT 视觉一律 Frontend-Gemini（Neon xhigh、accept-edits）；Frontend-Carbon（Carbon high）仅限首轮定视觉语言/母版/解多目标版式冲突；日常单页/组件微调由驻留 Frontend-Gemini（Neon xhigh）完成，成批纯定值修改在交接写权后交 Fast-Worker。L1 也只派这一名 Worker，不因修改小而改派其他角色。Gemini 账号配额耗尽报 BLOCKED，不降级让 GPT 写视觉或裁决审美。

后端 API、算法、数据交 Developer。前端纯逻辑 TS/单测/构建按耦合度交 Gemini 或通过清晰接口交 Developer/Validator；视觉决策仍归 Gemini。按需联动 frontend-design、pptx、scientific-visualization。

## 构建与实际渲染分别核验

1. Validator 仅做隔离编译、类型、单测、构建；主控检查实际视觉和关键交互。
2. 主控 browser_list_hosts 确认 canOpenTabs:true；无可用宿主则用项目现有无头浏览器测试，缺失视觉证据明确交人工，不报通过。
3. 在 paseo.json 配置 type:"service"、监听 $PASEO_PORT；start_workspace_script 后用 list_workspace_scripts 读取真实 port、健康状态和 tunnel。
4. browser_new_tab / browser_navigate 打开候选 http://localhost:<port>。Desktop 标签经 workspace daemon 路由远端 localhost；外网分享才开 Tunnel。多账号测试使用隔离 Browser Profiles。
5. 检查关键视图、状态、响应式与交互；browser_logs 检查异常，browser_screenshot 返回 PNG，由主控保存 evidence/ 并标 workspaceId/candidate_sha。结束关闭标签，按需停止服务。

## 保持角色和工具边界

原生 antigravity/codex/grok 复用不提供独立叶子工具隔离。Worker 保持限定 modeId/options，Grok auto_accept:false，Codex multi_agent_v2:false；禁止叶子调用 mcp_paseo_*、paseo CLI、内置子代理。冻结候选放 Validator 可写目录之外；浏览器验收由主控执行。

宿主 daemon.tools/groups 决定工具组。自定义 Provider 的 disabledTools 必须逐个枚举裸工具名，不能用 browser_* 通配符。

## 局部预览与正式交付双轨

每轮只附当前 edit_rev 目标图，对照最多加 1 张标明基准图；旧图与全日志留盘，不回灌历史媒体。

PPT 与重视觉内循环优先 `--slides N`，传 `{slideId, logicalNo, total, section, layoutId}`，生成不含无关重媒体的单页轻包；局部与全量共用目标函数，保留逻辑页码和母版上下文。无源码生成器时用 LibreOffice `impress_pdf_Export` JSON `PageRange` 导出目标页；这只缩小导出范围，不保证跳过整包加载。用单页 `pdftoppm` 与 `pdftotext -bbox` 检查渲染、文字边界和裁切，实看最新图后记 preview_ok；目录/续页等耦合内容扩大至相关页组。

用户确认收口后，release_ok 必须回完整源生成全包，跑满 pptx 结构校验、跨页一致性与动效终验，实际核验动画播放；单页预览不替代成册交付，不修改外部锁定 pptx 技能本身。

任务包只给目标与约束，禁止预计算像素坐标或待抄实现。预计 >2 min 采用 Submit-and-Yield，报 SUBMITTED 并记录作业与日志。workspace_script 管理常驻服务；monitor-check 确定性过滤常态观测，只有异常或里程碑唤醒。
