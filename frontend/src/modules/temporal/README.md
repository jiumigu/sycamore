# Temporal — 时间感知前端

> 文档对齐 v3.69.11 ｜ 最后核对 2026-12-22

## 入口（v3.63.7 起）

侧边栏「时间感知」只留三项：**日记流 / 今日（原日程视图）/ 任务清单**。任务清单是主页面；
时间统计报表、映射编辑器、睡眠趋势**降为任务清单 / 日记流页头按钮**（路由保留，不占菜单项 —— 见 §130）。

| 页面 | 路由 | 职责 |
|------|------|------|
| `views/TemporalView.vue` | `/temporal/daily` | 日记流主页（含年度热力图，**今天那格红框**，v3.68.3） |
| `views/OneLinerReviewView.vue` | `/temporal/oneday/one-liners` | 一句话回顾（从日记流页头按钮进；**不进侧栏**） |
| `views/ScheduleView.vue` | `/temporal/schedule` | **今日督促台**（页签名「今日」；另一页签「日历」= 原日程视图）。v3.68.4 |
| `views/TaskListView.vue` | `/temporal/tasks` | **主页面**：任务清单 + 页头入口（贡献图 / 手工新增 / 实时计时 / 映射编辑器 / 来源批次 / 时间统计报表 / **睡眠趋势**） |
| `views/TimeStatsView.vue` | `/temporal` | 时间统计报表（从任务清单按钮进；页头「← 任务清单」） |
| `views/SleepTrendView.vue` | `/temporal/sleep` | 睡眠趋势（逐日折线；任务清单页头「😴 睡眠趋势」进；**不进侧栏**） |

## 「一句话记录今天」与一句话回顾（v3.64.95）

日记流的新增/编辑表单里，第二个字段是 **「一句话记录今天」**，它写的就是模型上的
`remark`（原来叫「备注」）。**没有新增字段** —— 存量那些本来记的就是这件事。

页头「💬 一句话回顾」进 `/temporal/oneday/one-liners`，把每天那一句按年分段倒序列出，
可切年份、可按句中的字搜。点任意一条弹出**当天详情**（v3.69.10）：上面是那一句，
下面是**当天写的全部内容**（`GET /temporal/oneday/journal/?date=` 按需取，已清洗字数宏占位）；
弹窗底部「在日记流看这一天」才跳 `/temporal/daily?date=YYYY-MM-DD`（日记流把列表收到那天）。

🔴 结论条上的「X 天日记里 Y 天写下了这一句」是**覆盖率**，不是「只有 Y 天发生过事」：
这句话是零散记下来的，别拿它当完整历史。
🔴 前端只截断日期字符串（`slice(5)`）、`weekday` 直出后端，不做日期换算、不拼日记文件路径。
🔴 全文是**点开才取**的：`one_liners` 列表不带正文；切换得很快时只认最后一次点的日期
（`dayItem.oid` 对不上就丢弃响应），免得慢请求盖掉后点的内容。

## 页头「🕰 去年今日」（v3.69.9）

点日记流页头按钮 → 调 `GET /temporal/oneday/last_year_today/` → 复用 `DailyDetailDialog`
列出**去年同月同日**的日记条目（主题 / 类型 / 总字数 / 标签 / 一句话）。

- 🔴 目标日期由**后端**按本地「今天」算好并随响应下发（`date` 字段，含 `2-29` 落到去年 `2-28`
  的规则）；前端不传日期、不推算 —— 与「weekday 直出后端」同一把尺子。
- 🔴 请求成功（哪怕 `items: []`）才开弹窗：空列表时弹窗内说「去年的今天（日期）没有记录」；
  请求失败只弹错误提示、**不**开弹窗（「取不到」别伪装成「没有写」）。
- 弹窗类型列经 `OTYPE_OPTIONS` 翻成中文标签（热图点格的同一弹窗一起生效）。
- 与热图点格共用 `detailVisible / detailTitle / detailEmptyText / detailItems` 一套状态；
  热图点格仍走原 `GET /temporal/oneday/daily_detail/?date=`。
- 🔴 **弹窗下方也展示当天写的全部内容**（v3.69.11，与「一句话回顾」弹窗同一接口
  `GET /temporal/oneday/journal/?date=`）：由 `DailyDetailDialog` 的 `#extra` 插槽承载，
  只在条目表非空时出现；取正文失败单独报错、没写正文说「这一天还没写正文」；
  空记录（`items: []`）时只显示「去年的今天没有记录」，不出现全文区。
- 全文按弹窗当前日期取，`detailDate` 对不上就丢响应（快速连点格子不串台）；
  其它模块复用 `DailyDetailDialog` 不传 `#extra` 时行为不变。

## 日历页签的数据口径（原日程视图）

两个来源：`/inbox/items/calendar/`（收件箱待办）+ `/goals/milestones/`（里程碑）。

🔴 里程碑请求带 `exclude_abandoned_goals=1`（2026-10-26）：**已放弃目标 + 还没完成的里程碑不进日历**。
理由：放弃目标时里程碑**不级联删**（项目铁律），一批 `pending` 会一直排在日历上，
日历看着还有几十件事要做 —— 一件也不会做了。
**已完成的留着**，翻历史日程时「那天做过什么」还得在。
过滤由后端解释（`goals/views.py::MilestoneViewSet`），前端只传开关、不自己筛。

## 今日督促台（`/temporal/schedule` 的「今日」页签，v3.68.4）

`ScheduleView` 有两个页签：**今日**（默认，`activeTab = 'today'`）+ **日历**（原日程视图，月 / 清单两视图）。

- 「今日」渲染 `views/components/TodayDashboard.vue`，数据来自 **`GET /goals/today/`**
  （后端 `goals/services/today_dashboard.py`）—— 战果 / 欠债 / 今天该做 / 即将到期 / 告警一次取齐。
- 「今天该做」含**已逾期未做**的里程碑与收件箱待办；**不含 Action**（Action 是已发生记录，不是待打卡待办）。
- ⚠️ 它接替了原 selfrun「今天」页签（v3.68.1 下线）：读 goals / inbox，与阶段、KPI 无关。
- 页面上原「连续打卡 / 僵尸行为」统计已移除。

## 睡眠趋势（`/temporal/sleep`，v3.64.94）

逐日睡眠折线，数据 `GET /tasks/sleep-series/?days=`（默认 30，7～365）。上下限（8～9.5h）与判定词
全部来自后端 `constants.DAILY_GUARD_LINES`，**前端 0 个阈值数字**；没记录那天 `hours=null`，
**不画成 0**。入口在任务清单页头「😴 睡眠趋势」，低频页不占侧栏。

## 日记热力图：今天那格红框（v3.68.3）

`ContributionGraph` 支持 `mark-today`：日记流年度热力图传入该开关，今天对应格子加红框
（`d.date === todayStr`），当天没记录也能一眼定位今天。它只改**描边**、不改填充色（颜色仍表示字数）。

## Components

| 文件 | 职责 |
|------|------|
| `components/MappingEditor.vue` | 任务名 → L2 类型的分类台账（返回目标 `/temporal/tasks`）。含 **「成长计时」开关列**（v3.64.11）：勾上 ⇒ 该任务名计入每周状态的成长小时数，这是**唯一依据**，改 L2 不会连带改它。v3.64.55 起每行还有「操作」列：**改名 / 合并 / 删除**（见下） |
| `components/TimerPanel.vue` | 实时计时抽屉（开始 / 停止 / 丢弃） |
| `components/TimerTaskPicker.vue` | 计时任务选择（复用「最近常用」候选） |
| `components/Weekly168Chart.vue` | 168h 周结构图 |
| `components/SunburstChart.vue` | 三层同心结构图 |
| `components/LogseqViewer.vue` | Logseq 日记预览（后端已清洗字数宏占位；只剩占位的新日记显示「这一天还没有正文」） |
| `components/contrib/` | 贡献图相关子组件 |
| `views/components/TodayDashboard.vue` | **今日督促台**（v3.68.4）：战果 / 欠债 / 今天该做 / 即将到期 / 告警；数据 `GET /goals/today/`，只读 |
| `views/components/CalendarMonthView.vue` · `CalendarListView.vue` | 日历页签的月视图 / 清单视图 |

## Shared（顶栏计时器）

- `shared/components/TimerWidget.vue`：顶栏常驻计时壳
- `shared/components/TimerStopDialog.vue`：停止确认**唯一实现**（超长确认由后端 409 驱动，前端不写 4h 常量）
- `shared/composables/useTimer.ts`：模块级单例；已流逝 = 后端值 + 本地增量，窗口 focus / visibilitychange 对一次后端
- `shared/api/timerApi.ts`：running / start / stop / discard

## Store / API / Types

- `stores/temporalStore.ts`：Pinia 状态管理
- `api/temporalApi.ts`：任务 / 日记 / 统计 / 常用任务名 / 重叠检查 / 来源总览封装
- `types/temporalTypes.ts`：类型定义

## 注意

- **任务清单是主页**：它不再有「← 返回」；报表、映射编辑器与贡献图都从它的页头按钮进（贡献图带 `?from=tasks`，返回落回任务清单）。
- **时段重叠只提示不阻断**：保存前调 `check_overlap`，命中弹确认；查询失败只 warning，不挡保存（§129）。
- **「复制」按钮**（v3.69.3）：操作列「编辑」旁。复制 = 带着这行的任务名 / 描述 / 起止时间 / 备注
  开**「新增」表单**（`editingId = null`，保存走 `createTask`、**原记录不动**）。
  用途 = 拆分一条长记录（睡眠里拆出刷短视频）：复制「睡眠 22:30→次日 08:00」→ 改任务名 + 改结束时间为 23:00
  → 存新记录，再把原记录编辑成 23:00 开始，两条在 23:00 衔接、不重叠。
  保存前仍走 `confirmOverlap`，改完时间后照样有「时段重叠」检查兜底；填表逻辑 `fillFormFromRow`
  是「编辑 / 复制」共用的唯一一份，别各写一份。
- 🔴 **CSV 导入是两步**（v3.64.32）：`previewCsv()` 只读预演 → 展示分类清单 → 勾掉不要的 →
  `importCsv(file, skipRows)` 落库。四条铁律：
  ① 勾掉的 `row_no` **原样回传**，前端不得按数组下标重算（解析失败的行占掉一个行号，差一行就跳错记录）；
  ② 换文件必须清空 `preview` 与 `skippedRows`（否则拿旧行号跳新文件）；
  ③ 只列 `review` / `likely_dup` —— `contained`（大段里的细分）与 `edge`（跨整点摩擦）只计数，
     文案说「没列出来」与清单必须同源，否则用户以为「上班时段里记代码」也要裁决；
  ④ **不说「将新增 N 条」**：预演不判更新还是新增，编个数就是假精确。
- **导入入口在「时间统计」页**（不在任务清单）：这轮没搬，属于已知的交互问题 —— 导入是录入动作却藏在报表页。
- 🔴 **来源词全部来自后端**（v3.64.33）：表格「来源」列显示 `source_label`，来源下拉的选项来自
  `/tasks/sources/` 的 `kinds[]` —— 前端**不写**「CSV 导入 / 未标注」这类映射，否则改词要改两处，
  不一致时页面不报错、只说出两种来源名。

## 改名 / 合并 / 删除任务名（v3.64.55）

台账每行「操作」列：**改名/合并** 与 **删除**。

- 🔴 **是不是合并由后端判**（新名已存在 = 合并）。弹窗的影响预览调 `renameTaskName(..., dry_run: 1)`，
  **不许**拿 `items` 自己判断目标名是否存在 —— 列表一旦被筛选过就会判错，
  用户点确定前看到「改名」、做完却是「合并」。
- 输入停顿 300ms 才请求；响应回来时若输入框已经变了，这份预览直接丢弃
  （否则会拿旧结论去确认新名字）。
- 🔴 **有记录的行「删除」是禁用的**，原因写在 tooltip 里。禁用按钮收不到 hover，
  所以在 `.el-button.is-disabled` 上补了 `pointer-events: none` 让事件落到外层 span ——
  少了这一行，说明永远弹不出来，只剩一个灰按钮。
- 表格里「操作」列 `fixed="right"`：它必须在任何横向滚动位置都点得到。
  （能滚的是 `.el-scrollbar__wrap`，不是 `.el-table__body-wrapper`。）
- 幽灵行提示（有字典、没记录的名字）用 `allRows`（最近一次**无筛选**的返回），
  不另发请求 —— 两份「全库」各自取一次，早晚前后不一致。
  - `unlabeled`（灰，早期没留标记）与 `other`（橙，有批次号但没认出来）**分开显示**，别合成「来源不明」。
  - 「来源批次」弹窗的数字必须走接口：任务列表是分页的，前端自己数只会数出当前页。
  - 批次钻取（「看这 N 条」）会**清掉日期范围**并挂一枚可清除的「只看批次 xxx」标签；
    换来源时同一枚标签自动清空 —— 否则「来源=CSV + 批次=worklog」组合出空交集，只看到「暂无数据」。
- **常用任务名**：只在新增态显示，标签与手输共用 `editForm.task_name`；取消选中恢复选前手输值。
- **手工新增弹窗末尾那行灰字**（v3.64.34）：「保存后来源记为『手工录入』」，`v-if="!editingId"`。
  写它的理由是**录入时就说清，而不是事后翻来源列猜**；编辑态不出现 —— 改备注不换来源。
- `WeeklyTrackingView.vue` 已于 v3.60.34 移除；后端 `/weekly-tracking/` 按设计稿保留，**别接回前端**。
- **成长计时开关是受控的**（`:model-value` + `:key` 带 `rev`）：请求失败时 prop 没变，
  但 el-switch 内部可能已翻过去 ⇒ 失败分支必须 `rev += 1` 并重新 `load()`，
  否则界面显示的状态和库里不一致（看着像「点了没保存」，其实存的是另一个值）。
- 🔴 **L1 归因下拉绑 `default_attribution`，不绑 `effective_attribution`**（v3.64.28）。
  绑定后者会把兜底值（「成长」）渲染成已选中的项 ⇒ 没配的行看起来跟配好的一模一样，
  用户从账本「去归好」点进来只能得出「明明都配好了」，而且无处可改。
  没配的行显示 placeholder「未配 · 现按成长」+ `.is-attr-unset` 琥珀描边。
- **三个 chip 互斥**（某个归因 / 未归类 / 未配归因）：统一走 `clearChipFilters()`。
  从前只清 `attribution`，「未归类 + 未配归因」能同时为真 ⇒ 组合出空列表，看着像「没有这类任务」。
- **支持 `?unset_attr_only=1`**：阶段账本的「去归好」带着它跳过来，落地即筛出待配的行。
  新增「去修一下」类链接时沿用这个做法 —— 裸跳转让用户自己在几十行里找。
