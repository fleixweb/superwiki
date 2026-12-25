<div align="center">

<h1><img src="assets/brand-icon.png" alt="SuperWiki 项目 Logo" width="52" height="52" align="absmiddle" style="vertical-align: middle;" />&nbsp; SuperWiki · 外贸知识库</h1>

<p><strong>Your Products. Your Knowledge. Any AI.</strong></p>

<p>
  <a href="https://github.com/fleixweb/superwiki/releases"><img src="https://img.shields.io/badge/Download-Windows-2563eb?style=flat-square" alt="Download Windows" /></a>
  <a href="#下载与快速上手"><img src="https://img.shields.io/badge/macOS-Coming%20Soon-0f172a?style=flat-square" alt="macOS Coming Soon" /></a>
  <a href="#核心能力"><img src="https://img.shields.io/badge/Search-50%2B%20Languages-1d4ed8?style=flat-square" alt="Search 50+ Languages" /></a>
  <a href="#一键连接-ai-工具与检查连接状态"><img src="https://img.shields.io/badge/AI%20Protocol-MCP%20Ready-16a34a?style=flat-square" alt="AI Protocol MCP Ready" /></a>
</p>

<p>
  <a href="#一键连接-ai-工具与检查连接状态"><img src="https://img.shields.io/badge/Codex-ChatGPT%20Desktop-087f69?style=flat-square" alt="Codex / ChatGPT Desktop" /></a>
  <a href="#一键连接-ai-工具与检查连接状态"><img src="https://img.shields.io/badge/DSH-DeepSeek%20Harness-315bea?style=flat-square" alt="DSH DeepSeek Harness" /></a>
  <a href="#一键连接-ai-工具与检查连接状态"><img src="https://img.shields.io/badge/AGY-Antigravity-7047cb?style=flat-square" alt="AGY Antigravity" /></a>
  <a href="#一键连接-ai-工具与检查连接状态"><img src="https://img.shields.io/badge/Claude-Desktop-D97757?style=flat-square" alt="Claude Desktop" /></a>
</p>

<p><strong>简体中文</strong> · <a href="README.en.md">English</a></p>

<p>
  <a href="#下载与快速上手">Windows 下载</a> ·
  <a href="#一键连接-ai-工具与检查连接状态">连接 AI 工具</a> ·
  <a href="#外贸应用示例">外贸应用示例</a> ·
  <a href="#核心能力">核心能力</a> ·
  <a href="#工作流程一览">工作流程</a> ·
  <a href="#常见问题">常见问题</a> ·
  <a href="#版本说明与商业授权">版本与授权</a>
</p>

<img src="assets/superwiki-startup.png" alt="SuperWiki 外贸产品知识库启动画面，展示 Claude、Codex、Antigravity 和 DSH 图标" width="100%" />

</div>

**SuperWiki 是一款面向外贸业务员、外贸 SOHO 和工厂外贸人员的本地 AI 知识库软件，个人桌面版永久免费。** 将 PDF 产品手册、Excel 参数表、产品图片和常见客户问答整理到自己的电脑上。核对并发布后，就能按型号、参数、图片或买家的描述查找产品。

**换 AI，不换知识库。** 用 ChatGPT Desktop 查到合适的型号，再让 Claude Desktop 根据同一份产品资料起草英文询盘回复。无需向每个客户端重复上传整本手册。

SuperWiki 通过本地 MCP（Model Context Protocol）连接 **Codex / ChatGPT Desktop、DSH（DeepSeek Harness）、Antigravity（AGY）和 Claude Desktop**。仅支持安装在本机的**桌面端或命令行客户端（CLI）**，不支持网页版直连。

<img src="assets/divider.svg" width="100%" height="3" alt="" />

## 下载与快速上手

**个人桌面版面向外贸行业个人用户永久免费。首发平台为 Windows。**

> **安装前了解一下**　为了适配 AI 工具的新版本、改善使用体验，SuperWiki 有时会要求升级后再继续使用。个人版启用匿名运行遥测和安全防护，遥测不收集产品或业务数据。如果介意这些设置，建议先别安装。

- **Windows**　请在 [GitHub Releases](https://github.com/fleixweb/superwiki/releases) 查看发布状态。安装包上架后，在版本的 Assets 中下载 `.exe`。
- **macOS**　`.dmg` 安装包计划于 **2027 年元旦后**发布，暂未提供下载。

**Windows 安装**　下载 `.exe` 安装包后，右键点击并选择「以管理员身份运行」，然后按提示完成安装。

**使用内置 AI 助手前，请先在本机安装并完成初始化对应的客户端：Claude 助手需要 Claude Code CLI，Codex 助手需要 Codex CLI，Antigravity（AGY）助手需要 AGY CLI，DSH 助手使用 DSH Web UI 版本。**

安装好 SuperWiki 后，三步就能查到自己的产品。

1. **连接 AI**　打开「系统设置 → 连接 AI 工具」，点击「一键连接」，完全退出并重新打开对应的 AI 客户端。
2. **导入产品**　打开「资料导入」，上传 PDF、Excel 或产品图片，核对型号与参数后发布到本机产品库。
3. **查询产品**　在已连接的 **Claude、Codex / ChatGPT Desktop、Antigravity（反重力）或 DSH** 桌面端或 CLI 终端中新建会话，任选一句试试。

> 查询 SuperWiki 中的产品。

> SuperWiki 能做什么？

<img src="assets/divider.svg" width="100%" height="3" alt="" />

## 一键连接 AI 工具与检查连接状态

### 在 SuperWiki 中配置本机客户端

1. 在安装 SuperWiki 的电脑上启动 AI 桌面端或 CLI。仅在浏览器中登录网页版无法完成连接。启动 SuperWiki，等待左下角显示「本机资料库正常」。
2. 点击左下角「系统设置」，向下滚动到「连接 AI 工具」。找到 **Codex / ChatGPT Desktop、DSH、Antigravity 或 Claude Desktop**，点击对应卡片上的「一键连接」。使用多个客户端时，分别操作即可。
3. 看到「已配置 · 密钥有效」后，保持 SuperWiki 运行。保存会话，从应用菜单或系统托盘**完全退出对应的外部 AI 客户端，再重新打开**。如果使用命令行，请结束原会话并重新启动。

已配置的卡片会显示「轮换密钥」。日常使用无需点击，轮换后旧密钥立即失效，需要再次重启对应客户端。

### 在 Windows 桌面端查看 MCP 连接状态

| 客户端 | 在哪里查看 | 如何判断 |
| --- | --- | --- |
| **Codex / ChatGPT Desktop** | 设置 → 插件 → MCP → 服务器 | 找到 `superwiki`，确认开关已开启，显示启动耗时与工具数量，没有「启动失败」提示。 |
| **DSH（DeepSeek Harness）** | 插件 → 连接器 → 向下滚动到「自定义 MCP 服务器」 | 找到 `superwiki` 并确认右侧开关已开启。 |
| **Antigravity（AGY）** | Plugins（插件）→ Installed（已安装）→ 展开 MCP Servers（MCP 服务） | `superwiki` 旁显示绿色圆点和已启用工具数量（tools enabled）。 |

<img src="assets/divider.svg" width="100%" height="3" alt="" />

## 外贸应用示例

SuperWiki 支持 **50 多种外贸常用语言的跨语言检索**。即使产品手册是中文的，也可以直接用客户发来的西班牙语、法语、德语等原文查产品，省去先翻译再找关键词的步骤。

### 礼品定制 · 用西班牙语询盘查中文产品库

客户问 *“¿Tienen botellas de acero inoxidable de 500 ml con logotipo personalizado?”*（有没有能定制 Logo 的 500 毫升不锈钢水瓶？）

把询盘原文贴给 AI，再加一句。

> 帮我从 SuperWiki 找几款符合要求的水瓶，用西班牙语回复客户，带上起订量和交期。

### 汽配询盘 · 客户只发了一张爆炸图

把图粘贴到「混合检索」，框选客户要找的零件。用以图搜图找到相似产品后，把型号发给 AI。

> 查一下 SuperWiki 里这几个型号的 OE 号和适配车型，帮我把差别标出来。

### 五金选型 · 用法语描述安装环境

客户写道 *“Nous cherchons des supports pour une installation en extérieur, en bord de mer.”*（我们想找适合海边户外安装的支架。）

> 帮我从 SuperWiki 挑几款支架，用中文对比材质和表面处理，再用法语给客户介绍各款的特点。

<img src="assets/divider.svg" width="100%" height="3" alt="" />

## 核心能力

- **多语言与语义搜索**　支持 50 多种语言。可以直接用买家的描述查产品，也能按型号、OE 号和参数范围筛选。本地检索不消耗外部 AI 额度。
- **产品图谱**　从一款产品找到同系列型号、替代款和配套零件，方便对比选型。
- **以图搜图**　粘贴产品照片、工程图或爆炸图，框选其中一个零件就能查找相似产品。
- **资料导入**　支持 PDF、Excel、Word、PPT 和图片。内置外贸常用的 8 大分组、62 项基础字段，还能自定义字段。每次发布都会保留版本记录。
- **跨 AI 续聊**　通过 MCP 连接常用客户端，换个 AI 也能接着聊，回复偏好和业务规则保存在本机。
- **自主学习**　从本机外贸对话中提取产品知识和常见问答。打开「内容确认」，逐条选择要保存的内容。
- **隐私设置**　把成本、底价、供应商等字段设为「仅内部使用」。想跳过某一轮对话的学习，在消息里加上 `/no-wiki` 即可。

<img src="assets/divider.svg" width="100%" height="3" alt="" />

## 工作流程一览

<p align="center">
  <img src="assets/workflow-zh.svg" alt="从 PDF 和 Excel 导入、人工审核到本地检索与 MCP 查询" width="100%" />
</p>

<img src="assets/divider.svg" width="100%" height="3" alt="" />

## AI 能帮你查哪些产品资料？

产品发布后，你可以让 AI 查询这些允许对外使用的信息。

| 信息维度 | 可读取内容 |
| --- | --- |
| **产品身份** | 中英文名称、别名、型号、SKU、品类、品牌、产品系列与变体关系 |
| **规格与性能** | 材质、颜色、尺寸、重量、参数表、测试条件，以及标准单位换算（`g/kg`、`mm/inch`、`W/kW`） |
| **合规与商务** | CE / UL / RoHS 等认证、适用标准、HS 编码、目标市场、MOQ、交期、OEM/ODM 与定制能力 |
| **包装与物流** | 包装方式、装箱数、内外箱尺寸、净重/毛重、托盘与装柜信息 |
| **知识与图谱关系** | 核心卖点、应用场景、适用行业、FAQ、配套配件、替代型号与长期记忆规则 |

<img src="assets/divider.svg" width="100%" height="3" alt="" />

## 常见问题

### SuperWiki 适合哪些外贸用户？个人版免费吗？

外贸业务员、独立经营的外贸 SOHO 和工厂销售人员都可以用它管理个人产品库。外贸行业个人用户永久免费，适合需要经常查型号、比参数、回复海外询盘的人。

### 如何让 ChatGPT 查询自己的 PDF 产品手册？

先按[连接指南](#一键连接-ai-工具与检查连接状态)接入 Codex / ChatGPT Desktop，重启客户端。接着在 SuperWiki 导入手册，核对并发布产品。回到 ChatGPT Desktop，输入「帮我查一下 SuperWiki 里有哪些型号」。

### 多个 AI 能共用一份知识库吗？和聊天记忆有什么区别？

可以。把常用的 AI 客户端分别连到本机的 SuperWiki，就能查到同一份产品资料和业务知识。每个客户端仍保留自己的聊天记录。

### 客户用不同语言询价，能直接查中文产品资料吗？

可以。直接粘贴买家的询盘原文，SuperWiki 会从中文资料里查找相关产品。选好型号后，还可以让 AI 用客户的语言起草回复。

### 能用产品照片或爆炸图查找零件吗？

可以。在「混合检索」中使用以图搜图，也可以框选图中的单个零件。结果来自已建立图片索引的本机产品库。

### 需要另买大模型 API 吗？

本地检索、以图搜图和字段筛选无需购买大模型 API。使用外部 AI 客户端时，沿用你已有的账号和订阅，费用及额度由对应服务商决定。

### 可以离线使用吗？

本地资料管理和检索可以离线使用。调用在线 AI 服务时需要网络，软件更新和匿名运行遥测也会使用网络。

### 产品资料会发送给外部 AI 吗？

知识库保存在你的电脑上。通过 MCP 查产品时，SuperWiki 会把相关的对外资料片段发给你连接的 AI 客户端，其服务商可能会处理这些内容。想把成本和底价留在本机，可以在「字段词典」里设为「仅内部使用」。[了解隐私设置](PRIVACY.md)

### 换电脑能恢复产品库吗？能合并两台电脑的备份吗？

换电脑时，在「系统设置」导出完整备份，再恢复到新电脑的空白资料库。个人版支持整库迁移，不能把两台电脑分别新增的资料合在一起。

### 团队能共享个人版产品库吗？

个人版供一个人在本机使用。几位同事想一起维护同一个产品库，可以联系 Fleix 了解团队版。

<img src="assets/divider.svg" width="100%" height="3" alt="" />

## 版本说明与商业授权

- **个人桌面版**　外贸行业个人用户永久免费，可以在自己的电脑上连接常用的 AI 工具。SuperWiki 是闭源软件，源码、界面和相关算法归开发者所有。
- **团队版与定制服务**　团队协作、功能定制和外贸独立站智能客服是付费服务。想了解价格或部署方式，可以发邮件给 Fleix（`45186482@qq.com`）。

<img src="assets/divider.svg" width="100%" height="3" alt="" />

<h3 align="center">⭐ 支持 SuperWiki</h3>

<p align="center">如果 SuperWiki 对你的外贸工作有所帮助，欢迎在<a href="https://github.com/fleixweb/superwiki">页面</a>右上角点个 <strong>⭐ Star</strong>。你的支持是我持续维护和优化 SuperWiki 的动力！</p>

<img src="assets/divider.svg" width="100%" height="3" alt="" />

## 使用条款与隐私

- [版权与归属声明 / NOTICE](NOTICE)
- [使用条款 / Terms of Use](TERMS.md)
- [隐私政策 / Privacy Policy](PRIVACY.md)
- [第三方许可证清单 / Third-Party Licenses](THIRD-PARTY-LICENSES.md)
