# DAMS — 数字资产 · 判决台账

> 文档对齐 v3.68.7 ｜ 最后核对 2026-11-30
> 前身是 2026-10 的「文件资源索引」，全表只有 1 条记录 ⇒ 已改判（见文末「为什么重做」）

## 定位

管的是**判决**，不是文件：哪个目录该留、该清、还是想不起来（待定）。
判决单位是**目录**——人只能对「一批」下判断，不能对五万个文件下判断。

三条不可动摇的分离：

| 分离 | 做法 |
|---|---|
| 判决 / 动作 | 「我认为该清」写 `verdict`，「我把它清了」写 `dams_action`。不合并成一个布尔 |
| 自己判的 / 继承的 | 库里只存自己判的；`effective` 在接口层沿 `rel_path` 上溯算，**不落库** |
| 能扫 / 能删 | `scan_mode`（怎么拿到数据）+ `can_write`（能否在本机删）两轴 |

## Models

| Model | Table | 用途 |
|---|---|---|
| `DamsMedia` | `dams_media` | 介质：旧电脑 / 移动硬盘 / 本机内置 / 网盘 |
| `DamsResource` | `dams_resource` | 资源（判决单位）：一个目录一条，键 = `(media, rel_path)` |
| `DamsAction` | `dams_action` | 动作流水：只追加，接口无 PUT/PATCH/DELETE；带发生时快照 `file_count` / `size_mb` |
| `DamsImportBatch` | `dams_import_batch` | 导入对账：每导一次一行，记本次新增/消失/变化的条数、文件数、MB |

旧表 `dams_file_resource` / `dams_access_log` 已于 v3.66.1 **整表退役**
（代码 / 库 / 元数据三处一起清，见文末「为什么重做」与迁移 `0004_retire_legacy_tables`）。

## 口径（改代码前先读这一节）

| 项 | 判据 | 为什么 |
|---|---|---|
| `rel_path` 而非绝对路径 | 相对介质根，`/` 分隔 | 换机后 `/Users/syca/...` 是死字符串；`/Volumes/无标题` 一改名全失效 |
| 层级 | 由 `rel_path` 切分推出，**不存 `parent`** | 同一事实两处存，改名时必有一处不同步 |
| 盲区 | `capacity` − **覆盖集**（`services.cover_paths()`：没有已登记祖先的那些路径）的 `size_mb` 之和 | 全表求和会把同一批空间算两三遍；只认「盘下第一段」又会把「只扫了某个子目录」算成 0 |
| 盲区拿不到容量 | `null` + `reason='no_capacity'` | `0` 会被读成「这块盘是空的」 |
| 重要程度 | 三档 `critical`（极重要）/ `normal`（一般）/ `none`（无所谓），手动标，与判决正交 | 判决回答「留不留」，重要程度回答「值不值得备份」；判「留」的也可能「无所谓备份」 |
| 备份风险 | 主介质里 `critical` 且（无跨介质副本 或 副本日期 < 正本日期） | 手动复制没有方向，用户指定主介质后方向才成立；只认日期硬信号，size_mb 差不判定；「有副本」只看跨介质存在性，不看日期 |
| `defer` | 必填 `review_on`，到期进「待定已过期」 | 没有复查日的待定 = 永远留着 |
| `title_key` | 所有判决必填，入库前去空白 + 转小写 | 不给可搜的键，`purge` 记录等于不存在 |
| 判 `purge` 时后代有 `keep` | **409 拦截**，列出被拦子项 | 不做这条，「清整个目录」会连判过要留的一起删 —— 清理后悔的全部来源 |
| 父 `keep`、子 `purge` | 允许 | 最常见操作：留这一大块，清里面一部分 |
| 清单里消失 | **未判**且无人工动作、子树无判过项、且清单自洽（父消失时子也消失）⇒ **自动删台账行**（连带子树 + 系统动作，记 `auto_deleted`）；其余 ⇒ 记 `vanished` + 浏览页标「已不在」，**不改判决** | 磁盘已删、台账未判 = 纯垃圾，留着只污染浏览列表（2026-11-30 用户反馈「删掉的目录还躺在浏览页里」）；判过是历史，删了就查不到「我判过什么」 |
| 台账记录删除 | 只删「未判 + 无人工动作」的行，连带整棵子树；判过的一律不删 | 判决是历史，删了就查不到当时为什么留；而**记录本身**可能一开始就是错的（导错清单、旧脚本产物），没有删除口就永久污染台账 |
| 删除 vs `purge` | 清完东西记事用 `purge`（不删行）；记录本身错了才删行 | 混成一个动作：要么丢掉留痕，要么错误记录永远删不掉 |
| `vanished` 不挡删除 | 只拦人工动作（`decide`/`purge`/`restore`/`copy`/`archive`/`reacquire`） | 导错清单再导正确清单时，旧路径会被自动记 `vanished`；若它挡删除，错误记录就永远删不掉了 |
| 手工登记 | `last_scanned` **留空**，`first_seen` 记今天 | 它不是扫出来的；填成今天就等于宣称「今天扫过它」，而新鲜度全靠这个字段 |
| 导入预览 | `dry_run=true` 一个字都不写库 | 「先看一眼」若改了数据，人就不敢点第二下 |
| 手工登记的相对路径 | 拦 `/` `~` 与盘符 | 存绝对路径换机就是死字符串；多一个前导斜杠还会在树根切出一个空节点 |
| 平均分 / 完成率 | 本模块没有这两个量 | 影视模块的口径不要搬过来 |
| 导入的 diff 范围 | `services.import_scope()` = 盘 + `root_subpath` | 只按盘划范围，重扫子目录会把盘上其余部分整批标成「清单里不再出现」 |
| 已登记量口径 | `services.cover_paths()`：取「没有已登记祖先」的路径求和 | 用 `'/' not in rel_path` 会把带盘前缀的全排除；只认盘下第一段则会漏掉「只扫过 `D:\照片`」——两种都会让已登记恒为 0、盲区 = 整盘容量，还看着挺合理 |
| 虚拟节点 | 后端合成、`id=null`、不可判决；`virtual_kind` 分 `volume` / `missing` | 盘：人能判「E盘里的影视」，判不了「E盘」；缺本层：这层目录从没进过台账（只扫了它下面的子目录），想判得先扫它自己 |
| 导入对账 | 每导一次清单落一条 `DamsImportBatch`：`added/removed` 各存**条数 + 文件数 + MB**；`net/shrunk/grown` 也是后端算好落库 | 「这次新增了几个文件」原本没有任何载体（新增路径只落 `resources`）；条数也顶不了文件数 —— 一条目录可能是 5000 个文件 |
| 三条成因互斥可加 | `net_files = added − removed + grown − shrunk`，三者都由 `covering_rows` 去重，`shrunk/grown` 还要扣掉落在其下的整条新增/消失 | 只算 `added − removed` 时，「目录还在、里面删了一半文件」恒等于 0（2026-11-24 页面上那个假 0）；不扣连带则同一批文件在「不再出现」和「目录内变少」各记一次 |
| 目录内变化明细 | `changed_rows` 在导入当场落快照（`before/after`，最多 200 条） | 资源行会被下次重扫覆盖，事后再没有第二个来源能还原「这次到底变了多少」 |
| 文件数求和 | `services.covering_rows()`：只对「没有祖先也在这批里」的条目求和 | 扫子目录时清单里同时有 `照片` 和 `照片/2024`，全加一遍会虚高几倍 |
| 新增的文件数 | 减去「这条路径里导入前已登记的下级」（`_known_inside`） | 先扫子目录、后扫整盘时，父目录成了「新增」却含着一堆在册子目录；不扣掉就是「凭空多了 5000 个文件」 |
| 文件数缺值 | `null` + 前端 `—`，不写 0 | 0 会被读成「这次一个文件都没变」，而实际是「清单没带这个数」 |
| `vanished` 的文件数 | 存**动作发生时的快照**（`DamsAction.file_count` / `size_mb`），不读资源行 | 路径重新出现后资源行会被重扫覆盖，历史流水跟着变 = 同一条记录昨天说 30 个、今天说 3 个 |
| 「不再出现」≠「已删除」 | 不计入腾出（`freed_mb` 仍为 `null`），文案明写「改名/移走/系统外删除都会这样」 | 把改名也算成删除，月腾出会虚增；而人看到「已删除 47 个文件」会以为是自己清的 |
| 同一段消失只记一次 | 资源行不会因为消失而删除，所以「仍不在」每次导入都会重新落进 `removed`。判据：`last_scanned`（最后一次被清单扫到）≤ 上次 `vanished` 的发生日 ⇒ 自上次记完没再出现过 ⇒ 不重记、不计入 `removed_*` | 不去重就是一条路径消失一次、流水里出现 N 次（实测同一天导两次，17 个路径各记两条），对账数字也跟着重复 |

### 消失的目录：未判的自动退役（v3.68.7，改这里前必读）

导入时对「本次清单里不再出现」的路径（含上次已记过的）分两路，判据在 `services.py` 的 `auto_delete` / `keep_mark`：

- **自动删台账行**（`auto_deleted`）：该行 `verdict='unjudged'`、无人工动作（`HUMAN_ACTIONS`）、
  子树里没有判过 / 有动作 / 仍在清单的后代。磁盘已删、台账没判 = 纯垃圾，连带子树 + 系统动作一起删。
- **保留 + 标「已不在」**（`vanished_kept`）：判过、有人类动作、子树藏着上面那些、或**清单不自洽**。

🔴 四条不自动删的红线：
1. **判过就留** —— 判决是历史，删了查不到「我判过什么」。
2. **子树有判过的也不删** —— 删父会连带删判过的子。
3. **父消失、子还在清单 ⇒ 清单不自洽**，删父会连带删还在的子，保守保留。
4. **空 label 老清单（`scope=''`）** 的 diff 范围不明确（别的盘也会被算成「不再出现」），只标记、不自动删 ——
   否则老清单一导入就把带盘前缀的目录删光。

⚠️ 路径重新出现时：被自动删掉的会作为**新增**重新登记；被保留的则复用原行（判决仍在）。

## 接口

前缀 `/api/dams/`

| 方法 | 端点 | 用途 |
|---|---|---|
| GET | `/overview/` | 四张风险卡 + 介质/盲区（逐盘 `volumes`）+ 腾出合计 + 判据四问 |
| GET | `/scan-guide/?mode=` | 某种取数方式的「下一步」：步骤 + 命令模板（`{root}` 由前端替换） |
| GET | `/scan-script/` | 下载扫描脚本本体（8 KB 单文件，`attachment` 下发） |
| GET | `/check/?q=` | 查重：命中已判 `purge` 的记录（`title_key` / `rel_path` 双向模糊） |
| GET/POST | `/media/` | 介质列表（不分页）/ 新增 |
| PATCH/DELETE | `/media/<pk>/` | 编辑 / 删除（有资源挂着会被 `PROTECT` 拦住） |
| POST | `/media/<pk>/import/` | 导入清单，body `{manifest, dry_run}`；`dry_run=true` 只算差异不写库。返回 `added/updated/removed/removed_repeat` + `auto_deleted` / `vanished_kept`（v3.68.7）+ `stats` |
| GET | `/resources/` | 资源列表（`?media=&verdict=unjudged\|pending\|keep\|purge\|defer&search=`，按大小降序，分页） |
| GET | `/resources/tree/?media=&prefix=` | 某一层直接子节点 + 面包屑 + 本层汇总；顶层会合成盘节点（`virtual=true`、`id=null`） |
| POST | `/resources/manual/` | 手工登记一条，body `{media, rel_path, kind, size_mb, own_size_mb, file_count, title_key}` |
| POST | `/resources/<pk>/decide/` | 判决，body `{verdict, reason, review_on, title_key, force}` |
| POST | `/resources/<pk>/purge/` | 记一笔「真的删了」，行不删 |
| POST | `/resources/<pk>/importance/` | 改重要程度，body `{importance}`；与判决正交，独立写入口 |
| POST | `/resources/<pk>/mark-backed-up/` | 手动标记「刚备份过」，写一条 `copy` 动作（`acted_on`=今天） |
| GET | `/backup/` | 备份跟踪：主介质里该盯备份的内容，四态（未备份 / 新鲜 / 过期 / 不跟踪）+ 小结 |
| POST | `/resources/delete/` | 删**台账记录**（不动磁盘），body `{ids: [], dry_run}`；`dry_run=true` 只报影响范围 |
| GET/POST | `/actions/` | 动作流水（`?action=&media=`），只追加；每条带发生时快照 `file_count` / `size_mb` |
| GET | `/import-batches/` | 导入对账（`?media=`），每导一次清单一行，分页 |
| GET | `/import-batches/<pk>/` | 单个批次 + `items`（这次不再出现的路径，按大小降序，`limit` 200）+ `changed`（这次目录内变化的路径与 before/after） |
| DELETE | `/import-batches/<pk>/` | 撤掉一条导入记录，**连带删掉它写下的 `vanished` 动作**（人工动作不动、资源台账不动）；返回 `{deleted, actions, detached_actions}`。PATCH 仍 405 —— 改数字会让汇总与明细对不上，撤并是一条连根拔 |

`decide` 的两个失败形态：`400`（规则违规：缺 `title_key` / `defer` 缺复查日 / 未知判决）、
`409`（`code=kept_descendants`，带 `blocked[]` 供前端给三个出口）。
`/resources/delete/` 的 `409` 是 `code=has_judged`：**整批拒绝**，不做「能删的先删」——
部分成功会留下残缺子树，人还以为删干净了。`dry_run` 遇 `blocked` 仍返回 `200`，
它要把「哪些删不了」摆出来给人看。
`/resources/manual/` 的重复路径也是 `409`（`DamsError` 统一 400，唯一约束冲突单列一类，
不靠数据库报错兜底 —— 那是 500）。

## 三条路怎么走

`scan_mode` 不是标签，是一句「接下来去哪」的指令。三个值各有页面入口：

| 取数方式 | 页面入口 | 落库路径 |
|---|---|---|
| 直接扫描 | 介质卡「怎么扫」→ 下载脚本 + 本机命令 | 本机跑 `dams_scan.py` → 卡片「导入清单」 |
| 导出清单 | 介质卡「怎么扫」→ 下载脚本 + 那台机器的命令 | 别处跑脚本 → 拷回 manifest.json → 「导入清单」 |
| 手工填写 | 「浏览」页「手工新增」 | `POST /resources/manual/`，落 `unjudged` |

🔴 三条路的差别只在**数据从哪来**。落库之后完全一样：都是 `unjudged`，都进待判决，
判据、拦截规则、查重口径一字不差。给其中一条单独开一套规则 = 两把尺子。

🔴 **命令模板从不写 `scripts/dams_scan.py`**：要扫的机器上常常没有这个仓库
（旧电脑只装了 Python）。2026-11-22 真机两次踩到 `can't open file ... No such file`。
所以页面提供 `/scan-script/` 直接下载，命令一律 `cd` 到下载目录再跑；
Windows 的 `cd` 必须带 `/d`，否则从 `E:\` 切不到 `C:`、cd 静默失败留在原地。

`/media/<pk>/import/` 与 `manage.py dams_import_manifest` 是**同一个** service
（`services.import_manifest`），schema 校验也只在 `services.validate_manifest` 一处。

## 一块介质上的多块盘（C: / D: / E:）

判据：**盘不是介质**。`DamsMedia` 表达的是「故障域」——旧电脑坏了，C/D/E 一起没，
它们不是三份独立备份，所以合成一块介质才对（拆成三个介质会让「只有一份」把同一台机器的
两块盘算成两份）。

但判决必须落到盘上：`E:\影视` 和 `D:\影视` 是两坨不同的东西。

| 做法 | 细节 |
|---|---|
| 盘标签 | 扫描器把盘符写进 `root_label`（`E:`），**不看目录名** —— 扫 `E:\003-成果库` 得到的也是 `E:` |
| 路径 | 扫描器把「扫描根相对盘根」写进 `root_subpath`，`rel_path` 因此**始终相对盘根**：扫 `E:\003-成果库` 得到 `003-成果库/ONEDAY`，导入后是 `E:/003-成果库/ONEDAY` |
| diff 范围 | 盘 + 扫描根子路径（`E:/003-成果库/`），不只是盘。先扫整盘、后重扫某个子目录时，盘上其余部分不会被判成「清单里不再出现」 |
| 浏览树任一层的缺失节点 | 由 `rel_path` 推层级，本层**没有自己记录**的目录合成一个虚拟节点（`virtual=true`、`id=null`、`virtual_kind`）。顶层是盘（清单里没有「E:」这条），更深层是「只扫了子目录」时的扫描根（`D:/照片` 自己没进台账） |
| 容量 | 填三块盘的**合计**。填成单盘会在卡片上提示「登记量已超容量 X GB」—— 盲区被压成 0 时看着像「刚好装满」 |
| 输出文件名 | 脚本不传 `--out` 时按「盘 + 扫描根子路径」命名（`manifest-E.json` / `manifest-D-照片.json`），同盘连扫几个子目录不会互相覆盖 |

🔴 判「顶层项」不能用 `'/' not in rel_path`：盘前缀本身就是斜杠，那样
`E:/影视` 也会被判成非顶层 ⇒ 已登记量恒为 0 ⇒ 盲区 = 整盘容量，页面上还挺「合理」。

🔴 判「盘下第一段」也不够：可能**一次都没扫过整盘**，只扫了 `D:\照片`，
最浅的路径是 `D:/照片/2024` —— 一条都不算，同样得到已登记 0。
唯一实现是 `services.cover_paths()`（取没有已登记祖先的那些路径求和）。

扫子目录时脚本会把这个目录自己也写进清单（`rel_path = root_subpath`），
所以新清单导入后 `D:/照片` 有真实记录、能判；已有数据缺这一条时，
树会合成 `virtual_kind='missing'` 的节点，只能下钻、判不了 —— 重扫一次即可补上。

## 两条命令（终端入口，与页面等价）

| 命令 | 在哪跑 | 作用 |
|---|---|---|
| `python dams_scan.py <盘根>` | 任意机器（单文件、跨平台、**只读**） | 遍历目录出清单，输出自动命名 `manifest-E.json`；脚本从页面 `/scan-script/` 下载 |
| `python manage.py dams_import_manifest manifest-E.json --media <id或名称>` | 跑 Sycamore 的机器 | 导入 + 与上快照 diff（`--dry-run` 只算不写） |

第一条命令只在**有仓库的机器**上才长得像 `python scripts/dams_scan.py`；
页面下发的是「先 `cd` 到下载目录，再 `python dams_scan.py`」两行 ——
旧电脑上根本没有 `scripts/` 这一层。`--out` 别写死：写死成 `manifest.json`
第二块盘就把第一块盘覆盖了。

页面「导入清单」调的是同一个 service，所以两条命令不是第二套逻辑 ——
只是「不想开浏览器」时的等价入口。命令模板由 `/scan-guide/` 下发，
前端只替换 `{root}`，不自己拼参数（拼了就是第二把尺子）。

导入报告字段：`added` / `updated` / `unchanged` / `removed` / `resurfaced` / `similar`，
外加 `root_label` / `prefix`（这份清单来自哪个盘、路径会被加什么前缀）。

- `resurfaced`：这次在、但那条记过清理 ⇒ **「你清过，它又在了」**。资源行永不删除，
  所以「删了又下回来」和「根本没删干净」都从这里出 —— 系统不假装知道是哪种。
- `similar`：新路径名与某条清过的 `title_key` 互相包含 ⇒ 弱提示，目录名不可靠，不是断言。

## 扫描脚本的口径

- **只出目录**，不出单文件（文件级哈希去重明确不做）；默认 `--max-depth 3`
- 根目录直接散落的文件单列一条 `rel_path='.'` —— 不补这条，它们永远不进台账，盲区会少算
- 同时给 `size_mb`（递归）与 `own_size_mb`（直接）：只有递归值，父目录看起来等于子目录之和
- 跳过 `$RECYCLE.BIN` / `System Volume Information` / `Windows` / `node_modules` 等，**名单在脚本里**
- 跳过符号链接与 Windows junction（会成环，也会把别处容量算进来）
- 只 `os.scandir` + `stat`：不打开文件、不算哈希、不改 mtime、不往被扫目录写任何东西

## 边界

- **不哈希去重**：几十 GB 要读全量内容，收益远低于成本
- **不自动分类**：分类靠目录语义，扩展名不可靠；自动分类的错还得人来纠
- **不搬文件**：台账不承担迁移
- **不做访问计数 / 注意力分区**：旧版失败的根本原因（恒空字段）
- **不定时扫描**：项目无 Celery，扫描靠「要清理时跑一次」；不扫就没有新增

## 为什么重做（失败原因留档）

旧模型 12 个字段里 5 个（`access_count` / `last_accessed_at` / `folder_depth` /
`parent_folder` / `is_duplicate`）**只有扫描器能填**，而扫描器从未实现 ⇒ `attention_map`
依赖 `access_count` ⇒ 全部落 `gray` ⇒ 概览是一整片灰。**数字都在，全是同一个值。**

判据：一个字段，如果「人给不出」且「系统算不出」，它不是「暂时空着」，而是**恒空**，不该存在。

## 退役执行记录（v3.66.1）

| 项 | 做法 |
|---|---|
| 代码 | 删两个模型类 + `constants.FILE_CATEGORY_*` / `ATTENTION_ZONE_*`；`admin` 无旧注册、`serializers`/`views`/`services` 零引用 |
| 库 | 迁移 `0004_retire_legacy_tables`：`DROP dams_access_log` → `DROP dams_file_resource`（顺序不能反，有外键） |
| 元数据 | `core/db_comments.py` 删掉该表 6 条列注释覆盖（否则 `test_db_comments` 的死条目断言会红） |
| 唯一阻挡点 | `core/notification_service.check_dams()` 曾直接 import 旧表数 `is_organized=False` ⇒ 改为 `dams.services.unjudged_count()`，与概览 KPI 同源 |
| 数据 | 全表 1 条：`test.txt` / `/tmp/test.txt`（2026-05-08 造的测试残留），无业务价值，随表一起消失 |

**执行状态**：2026-11-22 11:36 已应用（删表前先导出快照到 `db_backups/dams_legacy_20261122.json`）。
库内现只剩 `dams_media` / `dams_resource` / `dams_action` 三张。

⚠️ 反向迁移只建回**空表结构**，数据不回来 —— DROP 的固有性质。
