# 改模后重出附图和核对机械序号

用于有引线、按整套平移工况出图的机械图册。以下命令在技能目录运行，Python 3.12 标准库即可执行审查脚本。生成 STEP 投影仍使用原有 `pfk_section.py` 的运行环境。

## 分清原始投影、图面和交付件

1. 先用 CAD 比对新旧装配的实例清单，登记改动、删去、增添及换位的实例。零件改名后保留新旧键。不要只找被标注的图，遮挡、剖切、局部放大和动作序列也可能受影响。先核实接触、支承和装拆顺序，删掉母件后悬空的附件应恢复支承、另选角度或改成有装回依据的分解图。
2. 按[剖视计划](local-sections.md)生成最新实例目录、核对每图实例和位姿，换用新目录完整渲染。保留 `audit_leaders: true`。交付复算不加 `--only` 或 `--cache`。新图集中的 `checks.json` 应与计划、实例目录和 STEP 的摘要一致。原计划若已锁定旧 STEP 摘要，先核对变更再更新。
3. 每图只承担一项清楚的表达任务。总图优先定位大模块，拆图重复指出所属模块。互补视角交代被遮挡的气缸、驱动端、导向与支承。购买件一般标整体及关键接口。三维局剖保留能定位的外形，完整剖视另讲内部配合；若只增加重复螺纹细节则合并。单页留白较大时优先把同一问题的互补图合页。明确可辨的剖视按项目要求省去额外符号，另页放大、多个相似细节须能反查母图。
4. 核对最终导出物。图号、页码、标号、附图说明、摘要候选图与动作时序一起更新。重开 CAD 复核，再审阅打印和缩小后的 PDF。脚本以报告和文件为依据，不操控 CAD，不独立重建实体，也不判断提交资格。

## 生成空表和执行检查

```bash
python scripts/pfk_revision_gate.py job/revision.json --init job/section-plan.json --checks job/plates/checks.json
python scripts/pfk_revision_gate.py job/revision.json --out job/review-01.json
python -B tests/test_revision_gate.py -v
```

第一条创建 `revision.json` 和同目录的 `coverage.json`。请用新文件夹，不会覆盖已有文件。生成空表只算准备完成。填妥后再执行第二条，退出码 0 表示所选范围通过，1 表示失败，2 表示命令或输出错误。第三条用合成数据回归，包括过期摘要、漏引、错指、剖切过界、同页重叠、动作不变、模板线型和假序号等反例。回归不需要真实图件。可在 `tests/test_revision_gate.py` 的 `fixture()`、`mock_readback()` 查看完整字段示例。

### revision.json

- `mode` 明确填 `geometry` 或 `zwcad-mechanical`。前者的报告显示 `native: not_requested`，不能证明已交付原生机械序号。用户指定中望机械版时，交付检查用后者。
- `plan`、`coverage`、`checks` 和可选的 `links`、`native` 相对清单定位。STEP 和实例目录相对计划定位。若渲染了独立书稿插图，核对全部 PNG 摘要。要求提供插图时设 `book_images: true`。仅旧版本地报告缺少 `partial`、`catalog_sha256`、`audit_leaders` 三字段时可显式设 `legacy_checks: true`，须另行核实缺失信息。
- `changed` 是变更实例键数组，初版可填空数组。每个 `views` 条目按固定图键记录新图号 `figure`，原消隐集合减少时补 `previous_ids`。脚本按新旧实例并集列出受影响图。未参与任何图的变更件须用 `outside` 逐项写明理由，如 `{"SYN-SCREW":"标准件，省略后支承仍可辨认"}`。核查的是声明的实例范围，无法发现源清单本身遗漏。
- 从正文和零件表先确定 `roles`，值为 `part`、`module` 或 `feature`。定义 `single_page_min_mm` 为本项目单图占高的复核阈值。低于此值时合页或在该视图补 `keep_page` 说明理由。不将此阈值当作统一制图规范。
- 局剖或剖面写清世界坐标允许切除范围 `allowed_box`，与 `remove_box` 同为六值。按目标件独立填写预期残余连通实体数量 `expected_cut`，例如 `{"SYN-HOUSING":1}`。对实际剖切后的实体逐件计数，填 `residual_solids`。不能用剖面线区域数量代替。脚本比对切前后体积、允许范围、新切面、实际成员和连通数量。切入非目标件或切掉整件须重新定位。
- 有剖切或独立局部图时，`index` 取 `obvious` 并写 `reason`，或取 `linked` 并提供 `links` 文件。示例为 `{"views":[{"key":"F01","sources":["Q"]},{"key":"F02","details":["Q"]}],"links":[{"parent":"F01","child":"F02","code":"Q"}]}`。独立核对图面的真实代号、来源与方向。若另运行本地母图审查，还需按该脚本要求填写取位、目的和类型。
- `sequences` 按动作顺序登记，如 `[{"keys":["F01","F02"],"fixed":"SYN-FRAME","moving":"SYN-SLIDE"}]`。在对应 `views` 条目中逐图填 `state`。每组视向、右向和倍率相同，基准静止，指定运动件相邻位移应有差异。多阶段分别指定活动件。非动作图册用空数组。本检查只核对平移对照，旋转工况须独立导出 CAD 姿态复核。

### coverage.json

从源清单填 `required` 和各图的 `expected`，不能从已绘引线反推。每图填 `purpose`、`kind` 和 `marks`。图类可取 `assembly`、`section`、`cutaway`、`principle`、`motion` 或 `other`。一幅图内同号只登记一次，多处放大重复引出应分图审查。无标号的流程图等另行复核。

- 每个标记都填 `ref`、`role`、`tip`、`expected_body` 与 `hit_body`。实体用 `dot`，实测纸面点心到可见边界的净距 `clear` 以及所在连通可见面积 `area`。对照射线首碰结果，同深度多件命中须改点。仅露一条边时换视角，不能拿邻近的大面积补数。另核对点外径和线宽有足够余量。
- 模块用 `arrow`，`clear` 是箭尖到轮廓外侧净距。沿箭向记录第一处实际指向的模块或区域键。多个箭头难区分时缩短引线、靠近目标，或先用模板双点划线框出功能区域。特征可取点或箭，填写实际边界键。特征和模块依赖外部实测结果，脚本仅比对所填目标。力箭头和运动箭头不纳入机械序号。
- 支持模块箭头的计划在对应图写 `"group_arrows":[7100]`。首碰核验的是代表实体，纸面实际端点看 `anchors_mm`。报告含 `tip_types` 时逐图核对标号、代表实体、计划箭头与渲染端型。几何模式还要求覆盖表端型与投影一致。若仅在中望机械中改了序号端型，选择机械模式，按最终结果填写覆盖表，并逐号核对重开回读。旧报告没有端型信息时，脚本无法核实普通投影的箭头形状。
- 本检查要求各视图的应标项全部存在，不能靠别图已有同号通过。另有本地覆盖审查脚本时可继续核对点半径、线宽和跨图覆盖。

## 中望机械版回读

由中望 MCP 调用机械版的序号二级命令，在当前机械模板的标注层生成原生序号。中心线和区域框使用模板辅助线层，线型随层，整条多段线连续生成线型。不要分割成小短线或用普通文字、引线和填充拼成序号。保存副本，关闭并重开，记录对象和命令日志，从同一 DWG 导出文本 DXF。保留原文档状态。

在 `revision.json` 填 `native` 文件名和按实际计划逐条列出的 `line_roles`，如 `["axis","zone"]`。每个标号在覆盖表和回读记录分别提供 `target_mm` 和 `knee_mm` 的二维实测坐标，统一换算为纸面毫米及同一图页原点。零件点若因排版移动，重新生成首碰报告。下面仅展示回读格式，省略的摘要和数据须从文件和机械对象读取。

```json
{
  "dwg":"release.dwg","dxf":"reopened.dxf","encoding":"utf-8-sig",
  "dwg_sha256":"...","dxf_sha256":"...","reopened":true,"layout_count":1,
  "command":"Zwm_BalloonInsert","tolerance_mm":0.01,
  "template":{"balloon":"7标注层","axis":["3中心线层","CENTER2"],"zone":["9双点划线层","PHANTOM4"]},
  "balloons":[{"key":"F01","ref":7101,"handle":"F1","text":"7101","tip":"dot","target_mm":[42,36],"knee_mm":[19,29]}],
  "lines":[{"handle":"F2","role":"axis"},{"handle":"F3","role":"zone"}]
}
```

模板名称和检查公差按实际项目填写。此模式面向单个多布局 DWG，解析文本 DXF 的 TABLES 与 ENTITIES。按句柄核对 ZWMBALLOON、序号图层、辅助线及其随层线型。专用辅助线上所有图元都要登记。文字、端型、折点、布局数与重开状态来自机械 API 或代理几何解读记录。脚本不解码 DWG 二进制或图元的代理图形，不能代替真实的命令日志、回读和逐页目检。与原普通 DXF 的一比一回读脚本适用范围不同。
