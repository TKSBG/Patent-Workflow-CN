# 从两份 JSON 生成五书

本文命令从仓库根目录运行。独立安装技能时，使用相应技能目录下的脚本路径。先看[可运行的稿件](../../../examples/demo/draft.json)及[出图计划](../../../examples/demo/section-plan.json)。新案例放在仓库外独立目录，或用已忽略的 `cases/`。

## 文字稿

将 [draft.json 空表](../../../templates/draft.json) 另存后填写。每个字符串对应一段中文。脚本负责核对输入、排版和插图，技术判断和文字由作者或助手依据交底完成。

| 字段 | 要填的内容 |
| --- | --- |
| `title`、`abstract` | 名称及摘要正文。若关键是作用路径和操作，别只写整机用途。 |
| `abstract_figure` | 图号整数。先看总图能否表达要点，必要时选择能看清关键关系的图。 |
| `claims` | 按序排列的权项字符串，不加项首编号。脚本只检查“权利要求”后紧跟的首个阿拉伯数字是否指向在先项。多项引用、术语承接和保护范围要人工核对。 |
| `field`、`problem` | 技术领域和要解决的技术问题，各一个字符串。 |
| `background`、`solution`、`effects` | 背景、技术方案、有益效果，各为非空段落列表。 |
| `embodiments` | 具体实施方式段落列表。写成“如图2所示，插销{1202}穿过导套{1103}。”排版后去掉花括号。每个标记都要和图上登记的名称相邻。 |

## 图文对照约定

- 图名和零件名称以计划中的 `figures` 和 `parts` 为准。每个标记在图中至少出现一次，在实施方式至少带花括号写一次。裸数字不算已标记引用，便于与尺寸、年份区分。脚本检查名称后缀，不能识别“左右”的语义差别或没有按约定标出的错误。
- 每幅图在实施方式中至少明确写一次“图N”。图号范围要逐一展开，例如“图2、图3和图4”。检查按全篇覆盖，不代表某段话中提到的每个零件都画在该段所引用的那幅图里。
- 图号和附图页码各从 1 连续编排，可多图同页。四位号按 `module4` 推导上级，使用其他数字体系时省去该项，自行维护特殊隶属关系。算法流程图若有非实体节点，在文档副本中单独编排并复核，当前几何入口只处理 STEP 视图。

## 先核对文字

```sh
python skills/cn-patent-draft/scripts/compose.py examples/demo/draft.json examples/demo/section-plan.json --out build/text
```

只需 Python 标准库。输出 `draft.md`、`nums.csv` 和 `figs.csv`。按标记查出现图号和实施段落，按图号查页码、使用的标记和实施段落。图位为占位文字。此步不读取任何模型。

## 再排 Word

下面假设 `cases/a/` 已有本案技术文字、计划、STEP 和实例目录。出图依赖见 [patent-sections](../../patent-sections/SKILL.md)。安装根目录 requirements.txt 后执行。

```sh
python skills/patent-sections/scripts/pfk_section.py cases/a/section-plan.json --out build/a/plates --book-images --dpi 300
python skills/cn-patent-draft/scripts/compose.py cases/a/draft.json cases/a/section-plan.json --out build/a/books --plates build/a/plates
python skills/cn-patent-draft/scripts/audit_books.py build/a/books
```

排版器会比对计划、STEP、实例目录和每张 PNG 的摘要，拒绝部分图册、有异常或未开启引线检查的输出。图名、标记表、摘要附图与说明书附图使用同一计划。脚本不会比对手改后的 DXF。每轮传入新的输出目录。

通用样式使用 A4、上左 30 mm、下右 25 mm，正文宋体和 Times New Roman 14 磅、1.5 倍行距。权利要求书与说明书每五行显示行号。五节分别从 1 编页，摘要附图省去图号，说明书附图的图号独立可编辑。图像按同一比例排入，每页最多四图，纵向依次排列。源图册仍保留矢量 PDF 和可编辑 DXF。样式是工作偏好，复杂版式与可编辑公式须在复本中补足并对照检查。

## 导出 PDF 并检查

Windows 上安装了桌面版 Word 时可在 PowerShell 运行，仅用于自己生成且可信的六份文稿。脚本启动独立 Word 实例，只读打开文稿，若已有同名 PDF 会停止。也可使用同一软件手动导出六份同名 PDF。

```powershell
.\skills\cn-patent-draft\scripts\export_pdf.ps1 build/a/books
python skills/cn-patent-draft/scripts/audit_books.py build/a/books --pdf
```

若两边都使用过时的内容，核对仍可能通过。对照模型看图，检查是否存在同号异物、指错表面、图题与图分离、分页错位或字号过小。参阅[合订与分册核对说明](check-books.md)。
