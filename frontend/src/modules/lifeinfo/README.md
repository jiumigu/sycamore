# 生活资料库（前端）

> 文档对齐 v3.68.7 ｜ 最后核对 2026-11-30

设计稿：`docs/2026-11-26-生活资料库-设计v1.0.md`。

一条 = 一个信息点（账号 / 联系方式 / 地址）。页面 `/lifeinfo`，侧栏「工具箱」组。

## 文件

| 文件 | 用途 |
|---|---|
| `types/lifeinfoTypes.ts` | 类型与表单初值。⚠️ `kind` 的 label **不在这里写死**——后端 meta 下发 |
| `api/lifeinfoApi.ts` | 增删改查 + `meta/`。列表返回**裸数组**（不写 `{count,results}`） |
| `stores/lifeinfoStore.ts` | 独立 store；`loadError` 区分「没取到」与「真的没有」 |
| `views/LifeInfoView.vue` | 搜索 / 筛选 / 卡片 / 详情（瞬时眼睛）/ 录入编辑弹窗 |

## 脱敏（规则只在 `shared/utils/privacy.ts` 一份）

- 列表卡片与详情：`title` → `maskText()`（首字 + `***`）；`value` / `note` → `maskFreeText()`（整段 `***`）；`tags` → `maskTags()`
- 录入 / 编辑弹窗**不掩**：输入态隐藏等于盲填
- 详情弹窗的「显示这一条」按钮：隐私模式下唯一的看明文出口，状态只在组件内、关弹窗即复原（不写 store / localStorage）
- 顶栏搜索结果里 lifeinfo 组的 title 由 `shared/components/SearchBar.vue` 走 `maskText()`——
  那条数据从 `/core/search/` 单独取，不经过本页组件

## 定位

顶栏全局搜索点 lifeinfo 结果 → `/lifeinfo?focus=<item_id>` → 页面 `onMounted` **先 await 列表**再 `find()` 打开详情。
（列表没到位就 find 恒为空数组——档案馆踩过同款坑。）

## 口径

- `kind` 的五个选项由 `GET /api/lifeinfo/meta/` 下发，前端不写第二份 label
- 页面搜索框与顶栏搜索是两个入口，共用同一套后端 `?search=` 口径，不是两套实现
- 本地搜索框 300ms 防抖（与顶栏一致）
- 不分页：几十条一次给全，小基数加分页是负资产
