# DAMS — 数字资产前端

> 文档对齐 v3.68.7 ｜ 最后核对 2026-11-30
> 页面路径 `/dams`（侧栏「财富管理」组），旧 `/dams/dashboard` 已合并

## 结构

| 文件 | 职责 |
|---|---|
| `views/DamsView.vue` | 主页面：页头查重 + 四个 tab（概览 / 待判决 / 浏览 / 备份）+ 判决弹窗装配 |
| `components/RiskCards.vue` | 第一屏四卡：极重要没备份/过期 / 单点介质 / 待定过期 / 盲区 |
| `components/MediaPanel.vue` | 介质卡（容量 / 已登记 / 盲区 / 逐盘 chips / 取数方式 / 可写）+ 新增编辑弹窗（含「主介质」开关）+ 两个入口按钮 |
| `components/BackupPanel.vue` | 备份跟踪：小结 + 红色警报（极重要没备份/过期）+ 淡提示（一般）+ 已达标折叠 + 「标记已备份」按钮 |
| `components/ScanGuideDialog.vue` | 「怎么扫」：下载脚本本体（blob）+ 按取数方式给步骤与可复制命令（`{root}` 前端替换，默认选中当前系统） |
| `components/ImportDialog.vue` | 「导入清单」：选文件 → `dry_run` 预览（顶部标出「来自 E: 盘」，消失格分「本次不再出现」与「另有 N 条仍然不在」，另有「目录内变少」一格；**未判的消失目录单列「将自动删除台账 N 条」橙框**，判过 / 有历史的单列「保留并标『已不在』N 条」，v3.68.7）→ 确认写库 |
| `components/ManualResourceDialog.vue` | 「手工新增」：导不出清单的介质兜底登记 |
| `components/PendingQueue.vue` | 待判决队列：扁平视图、按大小降序、分页、快捷判决 |
| `components/BrowseTree.vue` | 树视图：面包屑逐层下钻、直接/递归大小、继承标记、**「重要」下拉列**（独立写入口）、盘节点 / 缺本层节点（`virtual`，不给「判」「删」）、手工新增入口、删除台账记录（行内 + 勾选批量，先 `dry_run` 看影响范围） |
| `components/ActionLog.vue` | 动作流水（每条带发生时的文件数 / 大小 / 腾出） |
| `components/ImportLedger.vue` | 导入对账：最近一次的四格（新增 / 不再出现 / 目录内变少 / 净变化）+ 每次导入一行，展开先看**目录内变化**（上次→本次）再看不再出现的路径；行尾「删除」撤掉一条错导入（确认框写明连带几条动作流水，后端会给 `action_count`） |
| `components/DecideDialog.vue` | 判决弹窗：归一化名 + 三选一 + 理由 + 复查日 + 409 拦截面板 |
| `composables/useDams.ts` | `DecideTarget` 类型 + `formatMb` / `formatGb` / `formatFiles` / `formatSignedFiles` + `copyText`（各自唯一实现） |
| `types/damsTypes.ts` | 类型 + `VERDICT_TAG_TYPE` / `VERDICT_LABELS` / `IMPORTANCE_LABELS` / `IMPORTANCE_OPTIONS` / 下拉选项 |
| `api/damsApi.ts` | 接口封装 |

## 几条前端判据

- **`effective` 与 `verdict` 都要显示**：`verdict` 是自己判的，`effective` 是继承来的。
  继承时标签旁标「继承」，否则用户以为是自己判的。
- **判决只能走 `decide` 接口**：`/resources/` 是 `ReadOnlyModelViewSet`，没有 PATCH ——
  规则（`defer` 必填复查日、`purge` 拦 `keep` 后代、`title_key` 必填）只在后端一处。
- **409 不是错误提示，是分支**：`code=kept_descendants` 时弹窗内展开红色面板，
  列被拦子项，给三个出口（整块留 / 连它一起清 / 先挪走）。
- **`null` ≠ `0`**：`blind_mb === null` 显示 `—（没填容量）`，不显示 `0 MB`。
  文件数同理：`formatFiles(null)` → `—`（清单没带这个数），0 才显示 0。
- **「不再出现」不许写成「已删除」**：`vanished` 可能是改名、移到别的盘或系统外删除。
  文案、配色、腾出合计三处都按「不等于已清理」处理 —— 真清理才有 `freed_mb`。
  时间只截字符串（`slice(0,16)`），不过 `new Date()`：后端下发的是本地时间。
- **台账行会被自动删，但磁盘动作不归前端判**（v3.68.7）：导入预览里未判的消失目录走
  `preview.auto_deleted`（前置橙框「将自动删除台账 N 条」），判过 / 有历史走 `preview.vanished_kept`
  （「保留并标『已不在』」）。两块的条数与路径全部来自后端 diff，**前端不自己判哪条该删**。
- **快捷判决也要归一化名**：用路径最后一段预填，不弹空框。
- **体积格式化只一份**：`formatMb`，别在组件里再写两个 `if (mb > 1024)`。
- **枚举选完必须有落点**：`scan_mode` 曾是个三选一，选完界面上没有任何对应动作 ——
  选了「导出清单」不知道去哪导入、选了「手工填写」根本没有表。**看不出来就是不存在**。
  现在三个值各有一个按钮，且下拉下方有一句「选完去哪」。
- **编辑弹窗必须回显每个可编辑字段**：`note` 曾没进 `MediaStat`，`reset()` 写死空串，
  于是「点开编辑 → 保存」就把备注清空了。静默丢数比报错更难发现 —— 它不报。
- **复制要有兜底**：`navigator.clipboard` 只在安全上下文可用，`http://192.168.x.x:5173`
  里它是 `undefined`。`copyText` 落 `execCommand`，否则「点一下没反应」。
- **盘节点不是资源**：`rel_path` 带盘前缀后，顶层 `E:` / `D:` 是后端合成的
  （`virtual=true`、`id=null`）。对它不给「判」按钮 —— 人能判「E盘里的影视」，
  判不了「E盘」；给个 id 就会有人去 PATCH 一条不存在的行。
  同理不给「删」：没有行可删。`virtual_kind='missing'` 是同一回事的另一种成因
  （这一层目录从没进过台账），标签写「缺本层」，别和盘混成一个「盘」字。
- **删记录 ≠ 清磁盘 ≠ 判决**：行内「删」/ 勾选批量删的是台账记录，弹窗必须写明
  「磁盘上的文件不动，下次导入清单会重新加回来」。先 `dry_run` 拿影响范围（含多少下级、
  哪几条判过删不了），判过的一律整批拒绝，别做成「能删的先删一半」。
- **`over_capacity` 要说出来**：三块盘合进一块介质、容量只填了其中一块时，
  盲区被 `max(...,0)` 压成 0，看起来像「刚好装满」。卡片上加一行橙字说明超了多少。

## 与后端的一致性

- 中文标签一律用后端下发（`media_type_display` / `scan_mode_display` / `action_display`）——
  v3.66.2 补上 `MediaStat` 缺的那两个，此前卡片是用本地枚举表渲染的
- 只有**下拉选项**在前端写了一份（`MEDIA_TYPE_OPTIONS` / `SCAN_MODE_OPTIONS` / `ACTION_OPTIONS`），
  因为列表展示用 `*_display`、下拉需要一个数组；后端加枚举时这里要跟着加
- **命令不拼装**：`/scan-guide/` 下发带 `{root}` 的模板，前端只做字符串替换；
  参数（`--out` / 脚本路径）后端一处说了算
- 判决四问（「如果它没了，我会做什么」）由 `/overview/` 下发，前端不写死
