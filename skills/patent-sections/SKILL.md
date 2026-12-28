---
name: patent-sections
description: 根据实体 STEP 装配生成专利附图，支持模块分级标号、三维局部剖视、圆形放大、动作前后对照、引线命中核查，以及用于插入文稿的独立 PNG。用于装配结构和配合关系的说明，不用于从照片猜测隐藏结构。
---

# 按结构和动作组织专利附图

分级标号、剖视和动作图复核由 [TKSBG](https://github.com/TKSBG) 设计与维护。[Patent-Workflow-CN](https://github.com/TKSBG/Patent-Workflow-CN/tree/main/skills/patent-sections) · [MIT 许可](LICENSE)

先说明每幅图要让读者看清什么，再选视角、剖切范围和标号。需要用户原件时只在本地操作，保留 CAD 窗口、原始模型及未保存修改。没有实体模型时，先给出视图清单、缺少的剖面依据和待核标记。

1. 核实装配版本、单位、工况、可省略的部件和已有标记表。分别记录原始导出状态、按已知位移复现的状态和未经验证的构想。若仍无正文，明确标号暂定。
2. 从 [分级标号](references/modular-numbering.md) 选用已有标号或四位分级方式。一般先画总图，内配合被遮挡时剖切，间隙或端面看不清时再配局部放大图。动作前后保留同一基准、观察方向和倍率。
3. 按 [命令和计划格式](references/local-sections.md) 生成实例目录，编辑 JSON 计划。所有引线填写预期实例，启用 `audit_leaders`。用小批次试图检查指向，再对整套图无缓存复算。
4. 在 `checks.json` 核对源摘要、`partial`、`audit_leaders`、各图的切前切后体积及命中结果。打开图册检查关键轮廓、贴合面、引线、同页多图留白和缩印可读性。射线命中了某个零件，仍需确认引出的正是正文所说的孔、槽或台阶。
5. 交付审核过的图册、可编辑 DXF、预览、图名表、标记表和检查报告。用于组装文稿时加 `--book-images`，凭报告中的每图摘要核对插图版本。列出遗漏、疑点和人工修订。脚本只核查图纸的部分几何及排版问题。

## 逐图复核

- 按[标号覆盖](references/view-coverage.md)从装配清单独立列出应标件，逐图对照。安装图说明连接，原理图交代作用关系，动作图交代状态改变。改变视向或局剖范围后重新确认目标露出了足够的面积。
- 通过 [group_arrows](references/modular-numbering.md#箭头和区域标记的选择)在总图和拆图指出模块。三维局剖保留外形，配合面用完整平剖补足。按[母图索引](references/local-sections.md#母图和局部图的对应关系)检查独立局部图的出处。
- 改完模型后按[改模重投与机械序号回读](references/revision-readback.md)检查重投文件、标号、动作和版面。用户指定中望机械时，使用相应集成和真实机械命令，区分普通 DXF 引线和机械对象。仅离线检查时说明哪些内容还未实测。

## 扩展基础和方法来源

本技能由为[品胜 AI Lab 的 china-patent-figure-skill](https://github.com/PisenAILab/china-patent-figure-skill/tree/6ced175436a557f0e27c0f12eaff42844f76d7fc) 增写的 Route C 整理而来。沿用上游按计划出图和检查的思路。本版使用独立的剖切计划与检查报告，直接调用 Python 脚本，无需上游 A/B 流程、Web 应用或 MCP。[上游 MIT 声明](licenses/china-patent-figure-skill.txt)

剖切视向与隐藏线消除方法参考 [GB-Mechanical-Skills 的 section_hlr.py](https://github.com/TKSBG/GB-Mechanical-Skills/blob/899618424df491c5fe10168cbd5ecb1e3a3314c4/skills/mechanical-engineering-drawing/scripts/section_hlr.py)，原脚本出自 [DimSift v0.3.0](https://github.com/TKSBG/DimSift/blob/3e9daad4e6efdb0db93bc6715ec6431635be169f/skills/view-planning/scripts/section_hlr.py)，采用 [Apache-2.0](https://github.com/TKSBG/DimSift/blob/3e9daad4e6efdb0db93bc6715ec6431635be169f/LICENSE)。本技能未打包该脚本。
