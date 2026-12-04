---
name: pack-frontend
description: Pack B 领域扩展包：前端页面、UI 组件、Web 应用与交互式实验看板的分工规范、Paseo Service 代理与主控浏览器实测截图验收链路。仅在前端/Web/可视化界面任务按需挂载。
---

# Pack B · 前端、Web 与交互可视化扩展包

> 挂载条件：任务涉及前端页面、组件设计、样式改版、Web 全栈应用或交互式实验/数据看板时激活。

## 1. Gemini 全权负责前端与审美（严禁派 GPT）

- **视觉规格与终验**：主控（Paseo-Lead / AGY-Orchestrator） 把关视觉系统、布局层级与交互规格，以及浏览器截屏终验；按需联动 `frontend-design` / `pptx` / `scientific-visualization`。
- **实现路由**：全部审美、UI/UX、前端页面/组件/CSS/样式/布局/动效、SVG/交互可视化、看板与 PPT 视觉版式一律派 Gemini。常规用 `Frontend-Gemini`（`antigravity/gemini-4-neon`，`modeId: accept-edits`，`thinkingOptionId: xhigh`）；重要/核心/高视觉要求任务由主控显式升 `antigravity/gemini-4-carbon`（`modeId: accept-edits`，`thinkingOptionId: high`）；轻量局部样式快改用 `Fast-Worker`（`antigravity/gemini-4-hydrogen`，`modeId: accept-edits`，`thinkingOptionId: high`）。
- **非视觉边界**：全栈后端 API/数据/算法归 `Developer (GPT-6.1 Sol)`。前端纯逻辑 TS 状态/单测/构建验证由主控按耦合度决定：可交 Gemini 一气呵成，也可按清晰接口拆给 GPT `Developer` / `Validator`；绝不让 GPT 写 UI/样式或做审美裁决。
- **配额阻塞**：`antigravity` 当前及可切换账号撞配额时如实报 `BLOCKED` 交用户拍板，绝不偷偷降级回 GPT 写前端/审美。

## 2. Paseo Service 代理与主控浏览器实测验收链路

验收分为两段：**`Validator` 负责隔离编译/类型检查/单测/构建**，**主控（Paseo-Lead / AGY-Orchestrator） 条件执行真实浏览器视觉与交互验收**：

1. **检查浏览器宿主前提**：先调用 `browser_list_hosts` 确认存在 `canOpenTabs: true` 的已连接 Desktop 宿主；若无可用宿主，将视觉验收明确记为“待人工/无头测试验证”或改跑项目既有的 Playwright/无头浏览器测试，不得虚报通过。
2. **在候选 workspace 启动服务并获取实际端口**：
   - 在项目 `paseo.json` 配置 `type: "service"` 的脚本，监听 `$PASEO_PORT`；
   - 调用 `start_workspace_script`，再用 `list_workspace_scripts` 读取实际 `port`、健康状态与可选 `tunnel`。
   - Paseo 0.18.0+/0.19.x Desktop 浏览器标签原生经 workspace daemon 路由远端宿主机 `localhost:<port>`；需外网/跨设备分享时开启内置 Cloudflare / Tailscale Funnel Tunnel；多账号同站测试可用 Desktop 彩色隔离 Browser Profiles。
3. **主控打开标签实测与留档**：
   - 主控用 `browser_new_tab` / `browser_navigate` 直接打开该候选的 `http://localhost:<port>`；
   - 核对关键视图渲染、交互状态、响应式布局，并调用 `browser_logs` 检查控制台报错与网络异常；
   - 调用 `browser_screenshot` 截屏（返回 PNG 内容、无输出路径参数），需留档时由主控显式保存至黑板 `evidence/` 并注明所属候选 `workspaceId` / `candidate_sha`，验收完成后 `browser_close_tab` 并按需 `stop_workspace_script`。
4. **工具边界说明**：零新增 Provider 下，全部角色复用原生 `antigravity / codex / grok`，不设 `*-worker` Provider 级禁用。子角色边界由以下约束共同建立：
   - 显式 `modeId`（有该字段时禁用 `full-access`；Grok 省略该字段），以及各角色适用的 `options`（Codex 的 `multi_agent_v2: false`、Planner / Validator 的 `sandbox_mode`、Grok 的 `auto_accept: false`）；
   - Validator 可写目录之外的持久冻结 checkout，以及角色提示词契约：严禁子 Agent 调用 `mcp_paseo_*` 编排/浏览器工具与 `paseo` CLI；
   - 浏览器视觉验收统一由主控执行。若宿主在自定义 Provider 上使用 `paseoTools.disabledTools`，须**逐个精确枚举裸工具名**（Paseo 0.19.1 不支持 `browser_*` 通配符）。

Paseo 0.19.1 的 `daemon.tools` 及其 `groups` 控制宿主工具组（含 orchestration / browser）；原生 Provider 复用不提供独立 Worker 工具注入隔离，子角色仍须遵守上述权限与提示词契约。
