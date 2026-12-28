# 开源 Skill 来源与许可

感谢以下项目的作者与维护者。[项目首页](README.md)的“我做了哪些工作”一节介绍了 TKSBG 在机械专利写作、分级标号、结构与动作图取舍、改稿复核方面的实践，以及借助 Codex 完成的工具实现。

本项目自己的代码及文档采用 [MIT 许可](LICENSE)。下文按实际用途列出公开来源，保留上游署名与许可。版本链接用于复查出处，各项目的主分支可能已有更新。

## 专利挖掘、交底与检索

**[handsomestWei / patent-disclosure-skill](https://github.com/handsomestWei/patent-disclosure-skill/blob/3d0b1e2db14c30cf78005c3ecc34b0b480e0c1cb/SKILL.md)** · Copyright (c) 2026 handsomestWei · [MIT 原文](skills/cn-patent-innovation/licenses/patent-disclosure-skill.txt)

实际查阅的是 [fuzhenghuan-code / patent-skill](https://github.com/fuzhenghuan-code/patent-skill/blob/3d0b1e2db14c30cf78005c3ecc34b0b480e0c1cb/SKILL.md) 分叉。该提交的 `SKILL.md` 和 `LICENSE` 与原仓库同一提交逐字节一致。`cn-patent-innovation` 参考了从项目文档中筛选发明点、整理技术交底、回查逻辑和参数的流程。

**[SkillMedev / skills · patent-prior-art](https://github.com/SkillMedev/skills/blob/97a13607d669157a4a16d5ba79b77f208319f7b9/skills/patent-prior-art/SKILL.md)** · Copyright (c) 2026 Alexander Ouellet · [MIT 原文](skills/cn-patent-innovation/licenses/patent-prior-art.txt)

检索部分参考了必要特征拆解、同义词与分类号检索、非专利资料、前后向引证追踪和逐项证据对照。本项目另写了日期检查与分组脚本，保留不同版本及互斥实施例之间的界限。上述两个项目的技能正文和代码均未直接打包。

## 中文撰写调研

**[HuangXinzhe / cn-patent-drafting](https://github.com/HuangXinzhe/cn-patent-drafting/blob/9be95a93c096d682f1a72613725cda990c2ef594/SKILL.md)** · Copyright (c) 2026 Huang Xinzhe · [MIT 原文](skills/cn-patent-draft/licenses/cn-patent-drafting.txt)

前期查阅了该技能对交底、权项支持与修订的组织方式。本项目的 `cn-patent-draft` 来自机械专利起草与核稿实践。图号与标记双表、插图校验、五书排版和合订分册比对由本项目实现，未移植该仓库的脚本或模板。

## 专利附图扩展

**[品胜 AI Lab / china-patent-figure-skill](https://github.com/PisenAILab/china-patent-figure-skill/tree/6ced175436a557f0e27c0f12eaff42844f76d7fc)** · Copyright (c) 2026 patent-figure-kit contributors · [MIT 原文](skills/patent-sections/licenses/china-patent-figure-skill.txt)

`patent-sections` 源于为上述版本增写的本地 Route C。上游提供按计划出图、标记引线、出图检查的工作方式。独立版围绕模块分级标号、局部剖切、圆形放大和跨工况对照展开，并增加了单图导出与五书衔接。未打包上游 A/B 流程、Web 服务、样件或验收套件。两边的计划格式和检查结果独立。

剖切视向和消隐参考了 [TKSBG / GB-Mechanical-Skills 的机械制图技能](https://github.com/TKSBG/GB-Mechanical-Skills/blob/899618424df491c5fe10168cbd5ecb1e3a3314c4/skills/mechanical-engineering-drawing/scripts/section_hlr.py)。其中的 `section_hlr.py` 来自 [TKSBG / DimSift v0.3.0 的 view-planning](https://github.com/TKSBG/DimSift/blob/3e9daad4e6efdb0db93bc6715ec6431635be169f/skills/view-planning/scripts/section_hlr.py)。两处脚本内容一致，均采用 Apache-2.0，见 [GB-Mechanical-Skills 许可](https://github.com/TKSBG/GB-Mechanical-Skills/blob/899618424df491c5fe10168cbd5ecb1e3a3314c4/LICENSE)和 [DimSift 许可](https://github.com/TKSBG/DimSift/blob/3e9daad4e6efdb0db93bc6715ec6431635be169f/LICENSE)。本仓库未附带该脚本。

## 研究方法与辅助工具

| 项目 | 使用范围 | 上游许可 |
| --- | --- | --- |
| [TKSBG / RELAY-6](https://github.com/TKSBG/relay-6-long-horizon-research/tree/9731c41ea9512328a6d17d0571e5948019295414/resources/triz) | 本地科研创新技能沿用了其 TRIZ 工具。专利挖掘借鉴反例与低成本验证方法，未附带知识包和调度程序 | [MIT](https://github.com/TKSBG/relay-6-long-horizon-research/blob/9731c41ea9512328a6d17d0571e5948019295414/LICENSE) |
| [wzyn20051216 / solidworks-automation-skill](https://github.com/wzyn20051216/solidworks-automation-skill) | 早期建模和工程图工作使用过的辅助技能。公开教具用 Open CASCADE 生成，无需安装 SolidWorks | [MIT](https://github.com/wzyn20051216/solidworks-automation-skill/blob/d7ea6a5ec0ef5e44f8f011361589f043b38a862b/LICENSE) |
| [OpenAI / skill-creator](https://github.com/openai/skills/blob/49f948faa9258a0c61caceaf225e179651397431/skills/.system/skill-creator/SKILL.md) | 用于初始化技能目录和编写规范，未附带生成器 | [Apache-2.0](https://github.com/openai/skills/blob/49f948faa9258a0c61caceaf225e179651397431/skills/.system/skill-creator/LICENSE.txt) |

## 附图上游的 MIT 声明

以下保留原项目的完整声明。单独复制任一技能时，请一并保留该技能目录下的 `licenses/`。

```text
MIT License

Copyright (c) 2026 patent-figure-kit contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## 运行环境

Python 依赖由使用者按 requirements.txt 安装，遵循各自的许可。仓库不提供 CAD、Word、字体文件、专利数据库或第三方申请书。公开示例中的几何、行文和对照记录均为教学构造。
