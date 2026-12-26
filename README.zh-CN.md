# SpinShift

[English](README.md) · [下载 ZIP](https://github.com/matthewquest/spinshift-skill/releases/download/v1.0.0-rc.4/SpinShift-1.0.0-rc.4.zip) · [观看 26 秒演示](https://github.com/matthewquest/spinshift-skill/raw/refs/heads/main/skills/spinshift/assets/sushi.mp4)

**SpinShift 用一句话生成可编辑的连续转盘 PPT。** 上一件旋出，下一件旋入同一个主位。只需给出主题，Codex 会根据内容选择转盘主体、构图和节奏。

<a href="https://github.com/matthewquest/spinshift-skill/raw/refs/heads/main/skills/spinshift/assets/sushi.mp4">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="skills/spinshift/assets/sushi.jpg">
    <img src="docs/spinshift.gif" width="720" alt="《Sushi by Sight》放映片段。餐盘依次旋转到同一个位置，筷子和酱油碟保持静止。">
  </picture>
</a>

*画面取自《Sushi by Sight》的 PowerPoint 放映。[查看静帧](skills/spinshift/assets/sushi.jpg) · [完整视频](skills/spinshift/assets/sushi.mp4)*

**候选版 · 1.0.0-rc.4**　|　[许可证待定](#项目状态)

## 从下载到第一份作品

1. **安装一次。** 下载上方的版本包并完整解压，打开 **START-HERE.html**，点“首次安装”。在 Codex 中打开同一文件夹，发送页面里的安装请求。也可直接用下方的 GitHub 安装方式，任选一种即可。
2. **给个主题。** 在新对话发送 `$spinshift 欧洲蝴蝶识别`。想用自己的材料时，在 Codex 附上文件，写 `$spinshift 用附件给新同事做一份入门演示`。网页只帮你写请求，素材由你在 Codex 中提供。
3. **放映和修改。** 打开生成的可编辑 PPTX，按放映模式观看。需要调整就在原对话说“只放慢进入第 4 页的换位，其他页保持不变，另存副本”。

默认 10 页英文。主题、内容语言、篇幅和设计都可以改。单件实物可沿轮廓旋转，带文字的完整设计保留原比例。图像工具可用时支持自动识别干净背景上的主体。复杂照片适合保留场景或换用透明素材。

## 直接从 GitHub 安装

请在能制作和编辑 PowerPoint 的 Codex 环境中，把下面这句话发给 Codex。

```text
请用 $skill-installer 安装 https://github.com/matthewquest/spinshift-skill/tree/v1.0.0-rc.4/skills/spinshift
```

安装后打开新对话。如果还识别不到技能，先重启 Codex。接下来只需要说清主题。

```text
$spinshift 帮第一次去日本的游客看图点寿司。
```

新建演示默认 **10 页英文**，含封面、独立章节标题页和有收束感的结尾。想改页数、语言或风格，直接写在同一句话里。你可以全程用中文沟通。

## 想让观众看清什么？

| 目标 | 可以直接复制给 Codex 的请求 |
| --- | --- |
| 对照两种设计 | `$spinshift 给新手讲音乐会海报怎么引导视线。比较街头和大厅里各要突出什么信息，用虚构演出举例。` |
| 逐件看清细节 | `$spinshift 介绍五款腕表的表盘。从封面到结尾用连续转盘逐一换位，每只表停稳后让 12 点朝上。` |
| 看懂两组数字 | `$spinshift A 店出餐时间从 12 分钟降到 9 分钟，B 店从 10 分钟降到 8 分钟。说明谁改善更多、谁现在更快。请标明是示例数据。` |
| 先看方案 | `$spinshift 给小学生讲月相，6 页中文。先给方案，等我确认再做文件。` |
| 局部修改 | 附上原稿，再发 `$spinshift 只调整进入第 4 页的转场，图表和数字的位置保持不变，另存副本。` |

**试试引导页里的“竖版海报”。** 点“几点开演”和“在哪个厅”，看两张海报保持原比例旋转换位。街头的观众先找时间，走进大厅先找厅号，最大的字也跟着变。自己做时，输入主题就可以开始，也可以补充受众和希望他们看懂的内容。

默认 10 页，从封面、章题到结尾，共 9 次连续换位。每次都要讲清一个变化、依据或判断。可以用背景交代场景、用静止的细节提供参照，或把上一件缩小叠放，方便回看比较。具体设计随内容和你的要求调整。比较门店时，可以让每家店的招牌餐盘轮流转入主位，数字留在固定区域。引导页单独展示了对照区。修改原稿时只在指定范围内换位。

## 安装和放映

- **检查环境**　发送 `$spinshift 检查安装和版本，暂不制作文件。` 随附动效工具需要 Python 3.9 以上和 `lxml`。自动轮廓工具单独列在 `requirements-outlines.txt`，无此依赖也能使用连续转盘。自检覆盖动效工具，制稿、图片生成和放映能力取决于当前环境。
- **查看动效**　用[支持平滑切换的 PowerPoint](https://support.microsoft.com/en-au/powerpoint/training/use-the-morph-transition-in-powerpoint) 打开文件，进入放映后按右方向键。部分播放器可能显示淡化，PDF 只能查看静态画面。也可以直接要求减少动态。
- **修改现有演示**　请提供可编辑、无宏的 `.pptx` 副本。默认保留原来的语言、页数和指定范围之外的内容。页码按文件顺序计算，包含隐藏页。
- **更新与卸载**　先找到已安装的 `spinshift` 文件夹。更新前把自定义内容备份到技能目录之外，卸载时只移出这个文件夹。也可参阅 [Codex 技能文档](https://learn.chatgpt.com/docs/build-skills)。

## 项目状态

当前为候选版，项目许可证尚未确定。欢迎用中文或英文[反馈使用体验](https://github.com/matthewquest/spinshift-skill/issues/new/choose)。请勿在公开问题中上传客户演示、个人信息或内部材料。

[测试与反馈](CONTRIBUTING.md) · [敏感问题反馈](SECURITY.md) · [技能说明](skills/spinshift/SKILL.md)
