# SpinShift

[English](README.md) · Codex 技能 · 候选版 1.0.0-rc.12

**给个主题或一份材料，做一套可编辑的转盘 PPT。** 物件从下方转入主位，再沿圆弧转出上缘。下一件同时从画外转进来，无需手动设置。看下面的寿司示例，留意餐盘在换位，筷子始终不动。

换页时，原有标题和正文平稳移出，新文字连贯移入。进出方向随阅读区的位置调整，固定参照物保持静止。

<a href="https://github.com/matthewquest/spinshift-skill/blob/main/docs/sushi.mp4">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="docs/sushi.jpg">
    <img src="docs/spinshift.gif" width="560" alt="《Sushi by Sight》放映片段。不同寿司盘依次旋转到主位，筷子和酱油碟留在原处。">
  </picture>
</a>

[看 26 秒放映片段](docs/sushi.mp4) · [只看静帧](docs/sushi.jpg)

## 第一次用，复制这一句到 Codex

```text
请用 $skill-installer 从这里安装 SpinShift
https://github.com/matthewquest/spinshift-skill/tree/v1.0.0-rc.12/skills/spinshift
装好后告诉我默认做 10 页英文 PPT，问我想讲什么。用 SpinShift 根据我的回复制作。
```

**装好后，直接回主题。** 比如“教第一次去日本的游客看图点寿司”。也可以直接附上材料。新作默认 **10 页英文**，含封面、独立章题和结尾。想做中文，顺口加一句“做成中文”就行。

已经安装，或在新对话里？在 Codex 中选 **SpinShift**，也可以把下面这句里的主题换成自己的。

```text
$spinshift 教第一次去日本的游客看图点寿司
```

## 之后一直在同一个对话里说

| 你想做什么 | 可以这样说 |
| --- | --- |
| 用自己的材料 | 附上笔记，说“给新同事讲清楚第一天要做什么，做 6 页中文”。 |
| 先看方案 | “比较同一场演出的两张竖版海报。先讲你打算怎么做，等我确认。” |
| 保留原稿 | 附上可编辑的 PPTX，说“只给第 3 页到第 4 页加转盘，其他地方不动”。 |
| 收到成品后再改 | “第 4 页的解释改成一句，图片和动效都保留。” |

**看转盘**　下载 PPTX，在支持平滑切换的 PowerPoint 里进入放映，按 **→** 翻页。默认 10 页有 9 次换位。预览窗口或 PDF 可能只显示静态画面。若看不到动效，直接说“只有淡入淡出，帮我检查一下”。

<details>
<summary>我只有海报、产品照片或一组数字，也能做吗？</summary>

可以。长方形海报可以整张转进来，保留原比例。街上先看开演时间，到大厅先找厅号。两张海报换位，就是在比较同一场演出要突出什么信息。异形产品可以沿实际轮廓转入。

比较数据时让数字留在一起，代表各组的实物依次转入。试着说“示例数据里，甲店出餐从 12 分钟降到 9 分钟，乙店从 10 分钟降到 8 分钟。哪家进步更大，哪家现在更快？”也可以要求减弱动态。

</details>

<details>
<summary>已经下载了 ZIP，或安装遇到问题？</summary>

- **本地安装**　解压 [SpinShift 安装包](https://github.com/matthewquest/spinshift-skill/releases/download/v1.0.0-rc.12/SpinShift-1.0.0-rc.12.zip)，在 Codex 打开解压后的文件夹，发送“请检查并安装这里的 spinshift，不覆盖已有修改。安装成功后问我想讲什么，下一条用 SpinShift 制作。”
- **找不到技能**　先在新对话发送 `$spinshift`。仍未识别时重启 Codex，或者说“请检查 SpinShift 是否装到了当前 Codex，暂不做 PPT”。
- **更新或移除**　说“请先检查已装版本，备份我的自定义内容后更新 SpinShift”，或“只移除 SpinShift，保留我的作品”。旧版有本地修改时，先核对备份再替换。

</details>

<details>
<summary>运行条件、文件和隐私</summary>

请使用可创建和编辑 PPTX 的 Codex 环境。动效工具需要 Python 3.9+ 和 `lxml`，自动轮廓识别为可选功能。可以说“检查 SpinShift 的版本和动效工具”。自检不涵盖图片生成、整套制稿或实际放映。可参阅 [PowerPoint 平滑切换](https://support.microsoft.com/en-au/powerpoint/training/use-the-morph-transition-in-powerpoint)。

修改时请提供可编辑、无宏的 PPTX。页码按文件顺序计算，包含隐藏页。默认另存，保留原语言、页数和未指定修改的部分。请勿在公开问题里上传客户文件、内部数据或个人信息。

</details>

项目许可证待定。欢迎[反馈体验](https://github.com/matthewquest/spinshift-skill/issues/new/choose) · [测试说明](CONTRIBUTING.md) · [敏感问题](SECURITY.md)
