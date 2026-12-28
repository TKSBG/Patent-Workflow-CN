# 专利撰写与出图工作流 · Patent Workflow CN

**由 [TKSBG](https://github.com/TKSBG) 发起、设计与维护**　·　[项目出处与引用](AUTHORS.md)　·　[引用信息](CITATION.cff)

**面向中国机械发明专利，从工程交底到五书和附图。** 从一个具体动作入手，找出真正起作用的零件关系，再决定权利要求怎么写、附图剖哪里、哪些状态要放在一起看。

[看完整方法](docs/workflow.md) · [复制给 AI 的任务](docs/agent-prompts.md) · [下载演示成品](https://github.com/TKSBG/Patent-Workflow-CN/releases/latest) · [开源来源与致谢](THIRD_PARTY.md) · [MIT 许可](LICENSE)

![带导套的插销定位教具。左为总图，右侧两图沿同一剖面展示插销插入及提起。](examples/demo/preview.png)

**图 2 到图 3，只有插销 1202 提起了 13 mm。** 销端从插入滑板 8 mm 变为高出滑板 5 mm，销身仍留在导套 1103 内。这正是[权利要求 1](examples/demo/draft.json)中写的第二个位置。图 3 画到提销为止，滑板还没换到下一个孔。

## 我做了哪些工作

我是 [TKSBG](https://github.com/TKSBG)。这套流程来自我自己写机械专利、改装配图的经历。有一次我觉得附图太多，要求精简。改完再看，零件怎么装倒是清楚了，机构怎么换位却看不出来了。最后我把旧版中交代动作顺序的图挑出来，和新版结构图放在一起。从那次改稿里，我总结出一条审图经验，**看完结构图能说清零件怎么装，看完动作图还得能讲出机构怎么动。**

我用自己以前写过的专利作五书样稿，把几轮改稿中反复用到的做法整理进了四个 Skill。

- **写背景时，先拿同样的问题问自己的方案。** 现成零件能不能解决？我指出的缺点，换成自己的结构还存不存在？我会核对已有专利的公开号和原文，把现有做法的局限逐条写清，再看自己的方案具体解决了哪一条，有益效果有没有写过头。
- **沿用我画图时的分级标号。** 总图认模块，拆开后认组件，再往下才是零件。比如上图的 `1000 → 1100 → 1101` 分别指定位教具、固定组件和底座。图 1 用箭头在底座外侧指出整个固定组件 1100。到图 2 单独介绍底座时，才用 1101。
- **沿装配顺序复核连接。** 从基座装起，检查定位、锁紧、承载和防脱。若一个件靠在另一个件上，试着提起、卸载或反向运动，看看靠什么保持它的位置。
- **把图留给真正需要解释的地方。** 外购电机、气缸和滑台通常画清安装与传动关系就够了。为了看清被遮挡的配合面，我提出给出图工具补上三维局部剖视和局部放大。动作前后尽量用相同视角和倍率，让人一眼看出哪一个件动了。
- **模型改了，回头查旧图和旧稿。** 我遇到过模型已经改了、前面的附图还停在上一版的情况。现在我会先找出受影响的视图，再沿标号查到实施方式，核对正文讲的动作和图上画的状态是否一致。

我负责提出工程问题、确定写法和拆图规则、审阅各版结果并决定取舍。代码和测试借助 Codex 完成，包括[引线命中检查](skills/patent-sections/scripts/local_section/geometry.py)、[图文双表与五书组稿](skills/cn-patent-draft/scripts/compose.py)和[合订稿与分册比对](skills/cn-patent-draft/scripts/audit_books.py)。上面的插销教具是为公开演示单独制作的例子。

## 按需要选入口

| 你手上有什么 | 可以做什么 | 入口 |
| --- | --- | --- |
| 样机、旧案、论文或实验记录 | 找最简单的替代方案，按单份披露和特征记录证据，准备交底 | [cn-patent-innovation](skills/cn-patent-innovation/SKILL.md) |
| 结构草案、三维装配或接口清单 | 拆成可加工零件，设计定位、锁紧与运动关系，检查干涉并重读 STEP | [mechanical-assembly-design](skills/mechanical-assembly-design/SKILL.md) |
| 交底材料、标号表、专利稿 | 写背景与权项，生成图文双表、合订 Word 和五份分册，核对导出结果 | [cn-patent-draft](skills/cn-patent-draft/SKILL.md) |
| 实体 STEP 装配 | 从总图拆到组件，局部剖切、圆形放大、同视角动作对照，检查引线命中 | [patent-sections](skills/patent-sections/SKILL.md) |

四个技能可分别使用。Python 工具在本地运行，无需模型 API 或 CAD 桌面软件即可复现示例。引线落点、预期实体、视图、剖切和正文须由作者或助手根据实际资料指定。

## 从三维模型回到图文

机械建模技能也在[独立仓库](https://github.com/TKSBG/Mechanical-Assembly-Design-CN)发布。两处内容相同，任选一处安装。在本仓库安装依赖后，可另行运行下面两条命令。

```sh
python skills/mechanical-assembly-design/scripts/selftest.py
python skills/mechanical-assembly-design/scripts/build_indexer.py --out build/indexer
```

![插销在四个位置的装配与纵剖](skills/mechanical-assembly-design/references/indexer.png)

**两套教具有各自的尺寸。** 五书示例用 5 个实体说明插入和提起，提销 13 mm。上面的[装配练习](skills/mechanical-assembly-design/references/indexer.md)增加导向条和紧固件，用 11 个实体说明横移及重新落销，提销 11 mm。不要把两套示例的尺寸写进同一份交底。

改模后先查同类连接，再按装配清单[逐图核对标号](skills/patent-sections/references/view-coverage.md)，最后按[改模重投与机械序号回读](skills/patent-sections/references/revision-readback.md)检查交付件。脚本可生成普通 DXF。需要中望机械原生序号时，须另用本机机械版命令创建、保存和重开核对。

## 开源 Skill 来源与致谢

| 本项目用到的环节 | 来源与作者 | 具体关系 |
| --- | --- | --- |
| 发明挖掘与交底 | [handsomestWei / patent-disclosure-skill](https://github.com/handsomestWei/patent-disclosure-skill)，经 [fuzhenghuan-code 的分叉](https://github.com/fuzhenghuan-code/patent-skill) 查阅 | 参考从项目资料筛选发明点、整理交底和自检的流程 |
| 现有技术检索 | [SkillMedev / patent-prior-art](https://github.com/SkillMedev/skills/blob/97a13607d669157a4a16d5ba79b77f208319f7b9/skills/patent-prior-art/SKILL.md) · Alexander Ouellet | 参考特征拆解、分类号检索、引证追踪与逐项证据对照 |
| 中文撰写调研 | [Huang Xinzhe / cn-patent-drafting](https://github.com/HuangXinzhe/cn-patent-drafting) | 前期查阅了中文交底和权项支持检查流程。五书排版和核对脚本由本项目编写 |
| STEP 专利附图 | [品胜 AI Lab / china-patent-figure-skill](https://github.com/PisenAILab/china-patent-figure-skill) | 本项目将原先为该技能增写的 Route C 整理为独立的局剖、放大和动作对照工具 |

感谢以上作者和维护者。[完整出处与许可证](THIRD_PARTY.md)列出对应版本、版权声明，以及 TRIZ、剖视消隐与建模工具的来源。

## 先看结果，再动手

[发行页](https://github.com/TKSBG/Patent-Workflow-CN/releases)提供五书样稿、矢量图册和含 STEP、DXF、Word、PDF 的完整教学包。只想看写法，可直接打开 [文字稿](examples/demo/draft.json)、[对应附图计划](examples/demo/section-plan.json) 和 [特征对照表](examples/demo/features.csv)。

使用 64 位 Python 3.12。在仓库根目录执行。以下为 Windows PowerShell 命令。

```powershell
git clone https://github.com/TKSBG/Patent-Workflow-CN.git
cd Patent-Workflow-CN
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run_demo.py
```

Linux 或 macOS 使用带对应依赖轮子的 Python 3.12 环境，把解释器路径换成 `.venv/bin/python`。没有可用中文字体时图册会显示英文图号，中文图号设置见[绘图说明](skills/patent-sections/references/local-sections.md)。

| 运行后打开 | 可核对的内容 |
| --- | --- |
| `build/demo/plates/figures.pdf` | 两页矢量附图，三幅视图 |
| `build/demo/plates/DXF/` | 按页输出的可编辑线图、分层文字和引线 |
| `build/demo/plates/checks.json` | 源文件摘要、剖切结果、倍率及每条引线的命中实体 |
| `build/books/combined.docx` | 说明书摘要、摘要附图、权利要求书、说明书、说明书附图 |
| `build/books/01.docx` 至 `05.docx` | 五份独立文稿，每节页码从 1 开始 |
| `build/books/nums.csv`、`figs.csv` | 从标记找图与段落，从图找页码和标记 |

再次试跑可加 `--out build-v2`。脚本保留已有示例目录。Windows 安装了 Word 时，可[批量导出五书 PDF 并逐页比对](skills/cn-patent-draft/references/compose.md)。图册 PDF 由绘图脚本直接生成。

## 换成自己的项目

1. **写下限制。** 先说明同类装置怎样工作，以及在何种条件下还会遇到什么问题。逐条记录已有证据和推断，使用[空白表格](templates/)起步。没有查到原文时不填造公开号。
2. **安排结构和动作。** 总图认模块，分图讲配合，动作图讲相对位置变化。已有编号优先。新案例可用 [1000 → 1100 → 1101](skills/patent-sections/references/modular-numbering.md)。不必把每个标准件都拆开画。
3. **在实施方式中写清图和标记。** 例如“如图2所示，插销{1202}穿过导套{1103}。”脚本根据计划核对标记、图号和名称，将花括号去掉后排版。详见[组稿命令](skills/cn-patent-draft/references/compose.md)。
4. **交叉检查。** 按标号回看实体，查同一工况下的接触面与间隙。修改后从新目录导出，再[核对合订与分册](skills/cn-patent-draft/references/check-books.md)。DWG 需由 CAD 软件另存和重开，可用[回读脚本](skills/patent-sections/scripts/check_roundtrip.py)比较转换前后的 DXF。

### 给 Codex 或其他助手

可直接让助手阅读仓库内所选的 `SKILL.md`，配合[五段任务示例](docs/agent-prompts.md)。若使用 Codex 项目技能，将 `skills/` 下所需的完整子目录复制到目标项目的 `.agents/skills/`。保留已有同名技能，先比较版本。运行教程和一键示例时保留完整仓库。

### 仅用标准库试读数据

```sh
python skills/cn-patent-innovation/scripts/check_chart.py examples/demo/evidence.csv --before 2026-01-01
python skills/cn-patent-draft/scripts/compose.py examples/demo/draft.json examples/demo/section-plan.json --out build/text
```

第一条只审查人工录入的示例证据，不联网检索。第二条生成 Markdown 文字底稿和双表，不验证模型。测试可运行 `python -m unittest discover -s tests -v` 和 `python -m unittest discover -s skills/patent-sections/tests -v`，完整几何回归包含在 `run_demo.py` 中。

## 公开范围与局限

教具、数据与对照记录均为教学构造。五书示例只验证两种静态几何状态，独立装配示例验证四个静态位置，未做实物实验。引线命中一个零件后，仍需辨认它是否指向正确的孔或台阶。Word 中使用高分辨率 PNG，保留独立矢量 PDF 与 DXF。复杂公式、人工补图、原有模板和递交格式另行复核。

请将未公开材料放在仓库之外。不要把真案原件、身份信息或保密模型发到公开 Issue。脚本不能判定新颖性、创造性、授权前景或能否递交。
