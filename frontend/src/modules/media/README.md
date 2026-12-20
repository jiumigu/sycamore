# Media — 影视观看前端

> 文档对齐 v3.69.2 ｜ 最后核对 2026-12-16

| 文件/组件 | 职责 |
|-----------|------|
| `views/MediaView.vue` | 主页面（四格 + 筛选 + 列表 + 新增/编辑弹窗 + 只读详情弹窗 + 分页） |
| `views/MediaCreatorsView.vue` | 主创榜（`/watch/creators`，不进侧栏） |
| `views/MediaStatsView.vue` | 统计（`/watch/stats`，不进侧栏） |
| `stores/mediaStore.ts` | 列表 / 统计 / 主创名单（补全源） |
| `api/mediaApi.ts` | 接口封装（前缀 `/api/media/`） |
| `types/mediaTypes.ts` | 类型 + `FORM_*` / `STATUS_*` / `RATING_TEXTS` / `progressText` / `emptyMediaForm` |

## 🔴 页面路径是 `/watch`，不是 `/media`

Django 的 `MEDIA_URL = '/media/'`（上传文件），而 `vite.config.ts` 把 `/media`
整段代理给后端。写成 `/media` 时页面会被代理吃掉，浏览器拿到 Django 的 404，
**界面上表现为「打开就 Page not found」**，从报错里完全看不出是路径撞了。

API 前缀仍是 `/api/media/` —— `/api` 与 `/media` 是两条不同的代理规则。
改路径前先看 `router/index.ts` 与 `menuConfig.ts` 里的注释。

## 三张表与一个显示函数（`mediaTypes.ts` 是唯一副本）

```
FORM_OPTIONS / FORM_LABELS          电影 / 剧集（只有两个值，结构轴）
STATUS_OPTIONS / STATUS_LABELS      想看 / 在看 / 看完 / 弃剧
STATUS_TAG_TYPE                     key → el-tag type（灰 / 蓝 / 绿 / 红）
progressText(item)                  「进度」列的唯一实现
```

- 🔴 枚举不是接口下发，是后端常量的**副本**：改后端必须同步改这里，
  不一致时的表现是「下拉里少一项」或「选了之后 400」，都不容易一眼看出原因
- 🔴 `status` 的文案一律走 `STATUS_LABELS` / 列表行的 `status_display`，
  模板里不写中文常量
- 🔴 表格插槽里的 `row` 是 `any`，`FORM_LABELS[row.form]` 过不了类型检查 ——
  用 `formLabel()` / `statusLabel()` 这两个薄封装，别在模板里各写一个三元

## 「进度」列的 `null` 与 `0`

`progressText` 给值的两种情况：**「剧集 + 在看」给「追到第几集」**，**「看完」给「完成」信号**（其余 `—`）：

| 数据 | 显示 | 意思 |
|---|---|---|
| `seen=5, total=12`（在看） | `5/12` | 追到第 5 集 |
| `seen=0, total=12`（在看） | `0/12` | 点开了，一集没看完 |
| `seen=null, total=12`（在看） | `—/12` | 没填 |
| `finished` 剧集 `total=12` | `12/12` | 追完全部 |
| `finished` 电影 / 剧集没记集数 | `看完` | 完成 |
| 想看 / 弃剧 | `—` | 没有「进度」这回事 |

🔴 用 `?? 0` 或 `Number(v)` 把 `null` 变 `0`，上面第 2、3 行就合并成了一行。
🔴 「看完」的剧集进度用 `total` 填两侧、**不读 `episodes_seen`** —— 切「看完」时
   它已不随表单提交，库里留的可能是追剧中途的旧值，读它会把 `12/12` 错成 `8/12`。

## 只读详情弹窗

- 点**片名**打开（片名做成链接样式：主题色 + 悬停下划线）。列表接口已把全部字段
  都发了，直接用行数据渲染，**不再请求 `/media/{id}/`**。
- 一句话点评（`note`）只在详情里**全文铺开**（`white-space: pre-wrap`，不设高度上限），
  列表里不放它 —— 长文会把行高撑爆。编辑弹窗里仍是 `rows=2` 的小框，编辑只改、不读。
- 详情底部「编辑」= 关详情、开编辑弹窗（复用 `openEdit`），方便看完直接改。

## 弹窗的三条规矩

1. **离开「看完 / 弃剧」要二次确认**：`closed_on` 会被后端置空（显式抹数据），
   所以提交前用 `ElMessageBox.confirm` 写明「结束日期会清空」。后端只保证
   这条不变量成立，不会替用户问。
2. **形态改成「电影」时不提交集数**：`episodes_total` / `episodes_seen` 整个不出现在
   payload 里（`PATCH` 会保留库里的旧值）。设计稿口径 5：改形态不清空，只是不显示。
3. **`el-rate` 的 0 要映射回 `null`**：`ratingValue` 是 number（控件只吃 number），
   提交时 `ratingValue || null`。后端没有 0 分，送 0 会 400。

## 主创榜

- 门槛与排序都在后端（`MediaService.creator_ranking`）；页面按
  `summary.qualified_count` **切片**分两组，不重算「≥2 部有评分」
- `creators`（榜，只含已看）与 `names`（补全，含全部状态）是**两个用途**，
  别把 `names` 当榜用，也别把榜当补全源
- 平均分 `null` 显示 `—`，不是 0 分
