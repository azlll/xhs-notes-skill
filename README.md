# xhs-notes-skill（图文笔记.skill）

`xhs-notes-skill` 是面向小红书/XHS/RedNote 图文内容的 Agent Skill。它按“单功能 + 工作流”组织选题、写作、封面成图、风险初筛、复盘和拆解，并提供用户可见的本地账号工作区。

版本：2.1.0

作者：程小朱

小红书主页：https://www.xiaohongshu.com/user/profile/5b589d65e8ac2b0abf539cd0

> 图片分析需要支持图片输入的多模态模型。本地脚本需要 Python 3；第三方生图需要用户自己的合法授权和 OpenAI-compatible Images API 配置。

## 一分钟上手

## 短版菜单

除了标准名称 `xhs-notes-skill`，也可以用这些中文别名触发：`小红书图文笔记skill`、`图文skill`、`笔记skill`、`小红书skill`。

```text
1. 选题工作流：使用 xhs-notes-skill 帮我从 0 到 1 拷问并规划小红书选题。
2. 写笔记工作流：使用 xhs-notes-skill 帮我完整写一篇小红书图文笔记并制作封面。
3. 复盘笔记工作流：使用 xhs-notes-skill 帮我复盘这篇笔记：[链接、截图或完整内容]
4. 拆解笔记工作流：使用 xhs-notes-skill 帮我拆解这篇小红书笔记：[粘贴笔记链接]
5. 单功能：使用 xhs-notes-skill 帮我生成标签 / 分析封面 / 查询热点 / 检查违禁词。
```

如果不确定用哪个功能，可以说：

```text
使用 xhs-notes-skill 帮我判断我现在该用哪个功能。
```

想看全部能力，可以说：`完整功能列表`。

## 完整功能列表

## 工作流

1. **选题工作流**：大方向确认 → 温和拷问 → 趋势查询 → 风格判断 → 5-8 个选题 → 优先推荐。
2. **写笔记工作流**：选题确认 → 趋势证据 → 三套封面标题组合 → 正文、标签和评论钩子 → 本地风险初筛 → 用户授权后生图／编辑导出。
3. **复盘笔记工作流**：当前笔记材料＋数据 → 当次索取历史对比文字、截图或链接及指标 → 可比数据与缺口 → 封面标题与内容诊断 → 当前补救 → 下一篇实验及结果回写。
4. **拆解笔记工作流**：链接、截图或完整内容 → 拆选题、封面、标题、正文、标签和评论 → 提炼可复用模板；用户要求时再基于自有素材写新笔记。

## 单功能

1. 选题：使用 xhs-notes-skill 帮我拷问并生成一组选题。
2. 笔记风格助手：使用 xhs-notes-skill 帮我判断这篇笔记适合什么风格。
3. 封面制作：使用 xhs-notes-skill 帮我设计封面，并在配置可用时生成和导出图片。
4. 热点查询：使用 xhs-notes-skill 帮我查询这个主题最近能借势的热点。
5. 热梗查询：使用 xhs-notes-skill 帮我查询这个主题适合用的热梗。
6. 热词查询：使用 xhs-notes-skill 帮我查询这个主题相关的小红书热词。
7. 活动查询：使用 xhs-notes-skill 帮我查询小红书里这个主题可参加的官方活动或话题挑战。
8. 违禁词查询：使用 xhs-notes-skill 帮我检查这段文案的风险表达并给出改写。
9. 标签生成：使用 xhs-notes-skill 帮我给这篇笔记生成小红书标签。
10. 评论钩子生成：使用 xhs-notes-skill 帮我生成置顶评论和评论区互动钩子。
11. 封面分析：使用 xhs-notes-skill 帮我分析这个封面的美观程度、点击欲和信息表达。
12. 标题分析：使用 xhs-notes-skill 帮我分析这个标题的关键词覆盖和点击欲。
13. 内容分析：使用 xhs-notes-skill 帮我分析这篇内容的关键词覆盖和目标人群。

## 默认拷问规则

Skill 默认先做温和顾问式拷问，补齐主题、目标人群、内容目标、素材和禁区。每轮最多问 3 个问题，优先使用客户端原生选项框；没有选项框时使用简短文本选项，不声称已弹窗。

用户明确说“不要问”“直接生成”“你自己决定”时，会使用合理默认值继续，例如“新手友好 + 收藏导向 + 真实分享”。同一任务的多轮修改沿用已知上下文。

单功能不越界：用户要标签就只给标签，用户要热点就只查热点，用户要写笔记才进入完整写笔记工作流。

## 默认联网查询

热点、热梗、热词和官方活动默认联网校验。活动查询只覆盖小红书官方活动、话题挑战和创作活动，不混入普通节日、电商节点或无法确认来源的信息。

采用趋势时给出来源标题、URL、来源发布时间、获取时间、有效期限和采用理由。联网失败时说明未完成校验，并回退到内置公式库；过期缓存只作历史参考。

## 风险初筛

本地词典脚本提供可复现的初筛结果：

```bash
python3 scripts/check_risk.py --input note.txt
python3 scripts/check_risk.py --text "这里放要检查的文案"
```

词典位于 `references/risk_terms.json`，每条规则包含分类、风险级别、匹配模式、替换建议、来源和复核日期。输出包含命中位置、规则 ID 和 `needs_context_review`。

它是项目内置审慎规则，**不是小红书官方违禁词库，不能保证过审或覆盖全部风险**。脚本负责初筛，Agent 继续复核否定语境、医疗、金融、功效、隐私、版权和 AI 标注等问题。

## 封面生图和封面编辑器

### 生图配置

实际生图需要 Pillow，先执行 `python3 -m pip install -r requirements-images.txt`。仅预览请求（`--dry-run`）无需 Pillow。单次接口响应上限 64 MiB，单图上限 20 MiB，最长边 8192 像素，累计上限 3200 万像素（动画按帧累加）。校验后才保存图片。

批量任务部分失败时返回 `status: partial` 和非零退出码。`results` 中保留成功文件，`failures` 标明提示词 ID、可定位的图片序号与错误。只处理失败项，避免重复计费。

复制示例配置，或设置对应的 `XHS_IMAGE_*` 环境变量：

```bash
cp config/image_model.example.json config/image_model.json
```

`config/image_model.json` 已被 `.gitignore` 排除。真实 API Key 只放在本地配置或环境变量中，不写入提示词、工作区、日志或版本库。

准备 `prompts.json`：

```json
{
  "prompts": [
    {"id": "cover", "prompt": "小红书封面画面描述", "size": "1024x1024"}
  ]
}
```

确认第三方 provider、base_url、发送的数据和输出位置后执行：

```bash
python3 scripts/generate_images.py --prompts prompts.json
```

base64 和图片 URL 响应都会校验并保存为本地 PNG、JPG、GIF 或 WebP，默认输出到 `outputs/images/`。调用失败时继续交付完整文案、Prompt 和明确标注的示意图，不假装已经生成真实图片。

### 本地封面编辑器

```bash
python3 scripts/cover_editor.py
```

编辑器默认只绑定 `127.0.0.1:8765`，支持模板、文字和图形图层、图片素材、项目保存及 PNG 导出。项目与导出默认位于 `outputs/cover_editor/`。它不会自动发布笔记或评论。

发布使用 AI 生成或 AI 辅助修改的图片时，按最新平台规则进行 AI 内容标注，并确认人物、品牌、字体和素材授权。

## 本地账号工作区

工作区保存账号定位、创作草稿、实验和趋势证据。默认目录为 `outputs/workspace/`，已被 `.gitignore` 排除；也可以通过 `--workspace` 指定其他本地目录。工作区不用于历史样本分析。

```bash
python3 scripts/account_workspace.py init
python3 scripts/account_workspace.py profile-set --input profile.json
python3 scripts/account_workspace.py note-import --input note.json
python3 scripts/account_workspace.py show --kind notes
```

笔记输入示例：

```json
{
  "id": "note-001",
  "title": "上班族 AI 会议纪要整理",
  "content_type": "教程",
  "goal": "收藏",
  "traffic_source": "推荐流",
  "published_at": "2026-12-01T12:00:00+08:00",
  "source": {"type": "paste"},
  "metrics": {"exposure": 3200, "views": 680, "likes": 96, "favorites": 42}
}
```

需要历史对比时，Agent 会在本次复盘中请用户另外提供对比笔记的文字、截图或链接和必要指标，不使用工作区里的草稿或历史记录。对比只使用同账号、同内容类型、同目标和同流量来源的有效数据；缺曝光或观看时不计算对应比率，少于 3 篇有效记录时只作弱参考。

实验记录与结果回写：

```bash
python3 scripts/account_workspace.py experiment-add --input experiment.json
python3 scripts/account_workspace.py experiment-add --update --input completed-experiment.json
```

笔记、实验和趋势的 `id` 支持中文、字母、数字、点、下划线和短横线，省略时生成 UUID。默认只新增，重复 ID 会报错。更新必须带已有 ID、完整内容和 `--update`，会替换整条记录。账号资料用 `profile-set` 按字段合并。工作区通过文件锁串行写入，临时文件写完后原子替换。

`tags`、`topics`、`terms` 用字符串数组，时间使用 ISO 8601（未注明时区时按 UTC）。指标值为非负数字或空值。实验可选的 `note_id` 和 `baseline_note_id` 必须指向已有工作区笔记，删除笔记前先解除实验引用。`status` 支持 `planned`、`running`、`completed`。

查看和删除都由用户控制：

```bash
python3 scripts/account_workspace.py show --kind profile
python3 scripts/account_workspace.py delete --kind notes --id note-001 --yes
```

不得在工作区保存 Cookie、密码、API Key、私信、订单或无关第三方个人信息。脚本会拒绝常见敏感字段。

## 趋势证据缓存

公开搜索得到的必要证据可写入本地工作区：

```bash
python3 scripts/account_workspace.py trend-add --input trend.json
python3 scripts/account_workspace.py trend-list --topic AI
python3 scripts/account_workspace.py trend-list --topic AI --include-expired
```

记录字段包括 `query`、`source_title`、`url`、`fetched_at`、`source_published_at`、`topics`、`terms`、`valid_until`、`summary` 和 `adoption_note`。可选 `trend_type` 支持 `realtime`（24 小时）、`meme`（默认 7 天）、`industry`（30 天）、`event`（必须指定活动结束时间）。未填写期限的旧记录也按获取时间推算，明确指定的 `valid_until` 优先，到期即失效。缓存不保存第三方全文，不自动抓取或定时刷新。

## 复盘说明

复盘已发布笔记时，可以提供以下任一材料：

- 单篇笔记链接；
- 封面、正文或数据页截图；
- 标题、正文、标签等完整内容。

默认优先使用截图、粘贴内容和用户授权数据。链接不可访问、遇到验证码、登录或权限限制时，停止抓取并请用户补材料，不绕过限制。

需要历史对比时，必须在当次对话中向用户索取对比笔记，可以接受文字、数据截图或链接。未提供对比材料时只分析当前笔记，不读取本地工作区历史样本。

复盘默认按以下顺序输出：

- 一句话诊断、置信度和数据缺口
- 当前最重要的最多 3 个补救动作
- 下一篇实验卡（单变量）及结果反馈
- 数据依据：流量漏斗、账号可比基线、样本数和中位数
- 封面标题点击诊断、目标人群与关键词匹配
- 弱判断说明及附录六维评分

小眼睛/观看和曝光不能混用。六维评分保留但弱化，只作为附录参考。

HTML 看板仍是可选交付：

```bash
python3 scripts/generate_review_report.py --input review.json
```

当次对比示例可保存为 `review.json`，同一份输入也可直接用于 HTML 看板。

```json
{
  "note": {"id":"当前","account_id":"A","content_type":"教程","goal":"收藏","traffic_source":"推荐流"},
  "metrics": {"views":200,"favorites":30},
  "comparisons": [
    {"id":"对照1","account_id":"A","content_type":"教程","goal":"收藏","traffic_source":"推荐流","metrics":{"views":100,"favorites":10}},
    {"id":"对照2","account_id":"A","content_type":"教程","goal":"收藏","traffic_source":"推荐流","metrics":{"views":200,"favorites":40}}
  ]
}
```

用 `python3 scripts/calculate_baseline.py --input review.json` 计算各指标和逐篇比率的中位数。以上两篇的收藏率中位数为 15%，仅作弱参考。账号和笔记 ID 可用当次材料的一致代号，指标用 JSON 数字。无法确认同账号或流量口径时不纳入。HTML 报告优先按 `comparisons` 重算，空数组表示无样本。未传该字段时兼容已有的 `baseline` 和 `experiment_results`。默认复盘使用 Markdown，不要求用户生成网页。

## 图片分析会看哪些信息

上传图片后，Skill 区分：

- 可见事实：主体、场景、构图、光线、色彩、文字、水印、品牌或地点线索。
- 合理推断：季节、氛围、适合人群、内容角度。
- 不确定信息：价格、店名、地点、真实体验、人物身份和品牌等需要确认的内容。
- 风险点：肖像、版权、个人信息、功效承诺、绝对化表达和 AI 内容标注。

## 怎样提需求效果更好

推荐输入结构：

```text
主题/图片 + 目标人群 + 内容目标 + 语气风格 + 必须保留/必须避免 + 希望输出的内容
```

例子：

```text
使用 xhs-notes-skill 帮我完整写一篇小红书图文笔记。
主题：通勤包收纳
目标人群：刚上班、包里经常乱的人
目标：提升收藏
风格：真实分享，不要太营销
要求：不要编造品牌和价格；给三套封面标题方向和推荐理由。我确认使用已配置的生图服务，请生成封面并导出。
```

## 输出格式

完整写笔记仍生成三套封面标题候选，分别考虑推荐流、搜索流和选题特有角度。每套都有画面方向、封面文案、标题、适配场景和简短推荐理由，但默认只展示推荐摘要，三套详情通过“看备选”展开。十维评分只在实图分析或用户明确要求时用表格展示；无实图但要求评分时说明估计限制。

### 三种输出模式

- **默认阅读版**：推荐方案 → 直接发布 → 推荐封面 → 发布前确认 → 继续查看入口。
- **只看发布稿**：输入“只看发布稿”或“只要发布内容”，只获取标题、正文＋标签、置顶评论和真实封面文件；未解决风险与事实确认项仍会提醒。
- **完整分析版**：输入“完整分析”或“展开全部依据”，在发布稿后查看备选方案、封面制作明细、创作依据、风险检查明细、可选评分和发布后验证。

默认阅读版模板：

````markdown
## 推荐方案

- 推荐：[A／B／C]
- 适合：[流量方向或内容目标]
- 理由：[一句选择理由]

## 直接发布

### 标题

```text
[可直接发布的标题]
```

### 正文＋标签

```text
[可直接发布的小红书正文]

#标签1 #标签2 #标签3
```

### 置顶评论

```text
[可直接发布的置顶评论]
```

## 封面制作

- 封面文案：
- 画面方向：
- 图片文件：[仅真实生成时展示]

## 发布前确认

- 事实与素材：[仅有待确认项时展示]
- 风险初筛：[一行摘要；未执行或有未解决项时明确说明]
- AI 标注：[仅涉及 AI 图片时展示]

可继续查看：看备选 / 看创作依据 / 看风险明细 / 完整分析
````

后续回复“看备选”“看创作依据”或“看风险明细”时，只展开对应部分，不重复整篇笔记。客户端支持折叠时可将明细折叠；空文件、空评分和未采用信息等字段省略。生图失败、词典不可用、趋势回退和数据不足等实际限制继续明确展示。

## 使用案例

`examples/` 覆盖从 0 到 1 选题、完整写笔记、复盘已发布笔记、拆解优质笔记、发布前风险检查和改写，以及 AI 会议纪要、租房小厨房改造和根据已给图片设计封面标题。

完整案例使用 `推荐方案` 和 `直接发布` 前置结构，标题、正文＋标签、置顶评论分别放在独立代码块。默认阅读版案例只展开推荐结果；要求十维评分的案例使用完整分析版，并在发布稿后集中展示候选、评分、趋势和实际检测信息。

## 纯文本降级

如果 Python 不可用、脚本缺失、第三方配置不完整或本地输出目录不可写，Skill 会继续交付可读结果：

- 生图不可用：输出 Prompt 和 ASCII 示意图，明确未生成真实图片。
- 风险脚本不可用：说明未执行词典初筛，再按风险清单做语境检查。
- 工作区不可用：只整理当次数据，不虚构已保存的草稿或实验；历史对比仍使用用户当次提供的材料。
- HTML 不可用：输出 `发布后复盘报告（Markdown 降级版）`。

## 数据、权限与第三方服务

为符合《Red Skill 服务协议》第 4.3—4.7、5.1、5.4 条的要求，本 Skill 采用以下边界：

- 在功能说明中披露主要功能、限制、外部服务、数据流向和本地输出位置。
- 用户需拥有模型、API、词典、字体、图片和其他素材的合法授权，并遵守第三方服务条款与开源许可证。
- 不读取或打包真实密钥，不绕过登录、验证码、权限或风控，不恶意刷量、批量模拟调用或干扰统计。
- 公开可见内容仍受版权、个人信息和平台规则约束；只处理任务必要的数据。
- 所有文件生成能力均需通过项目校验和真实场景验证，不把降级结果描述成真实文件。

## 目录结构

```text
xhs-notes-skill/
├── SKILL.md
├── README.md
├── LICENSE
├── config/
│   └── image_model.example.json
├── scripts/
│   ├── check_risk.py
│   ├── account_workspace.py
│   ├── generate_images.py
│   ├── generate_review_report.py
│   ├── cover_editor.py
│   └── validate_skill.py
├── references/
│   ├── risk_terms.json
│   ├── capability_routing.md
│   ├── function_playbook.md
│   ├── post_publish_review.md
│   └── prompts/
└── examples/
```

## 校验

```bash
python3 scripts/validate_skill.py
python3 -m unittest discover -s tests -v
```

## 未来规划

以下能力不在 2.1.0 中实现：

1. 博主主页分析 / 蒸馏博主。
2. 视频方向：视频脚本、分镜、口播稿和视频复盘。
3. IP 生成：账号定位、人设表达、栏目设计和长期内容地图。
4. 找对标账号。
5. 自动数据获取和定时热词刷新；只有来源与调用授权明确后再评估。

封面生图和封面编辑器已在 2.1.0 接入，自动发笔记和自动评论不在规划中。

## 注意事项

- 不保证内容一定爆款，Skill 的目标是提升创作效率、证据透明度和内容完整度。
- 医疗、金融、功效、投资、减肥等高风险内容必须使用审慎表达。
- 不编造真实体验、地点、价格、品牌功效、活动资格和数据。
- 发布反馈截图需打码昵称、头像、私信、订单、联系方式和后台敏感数据。
- 不要把 `config/image_model.json`、工作区私密数据或任何真实 API Key 提交到版本库。
