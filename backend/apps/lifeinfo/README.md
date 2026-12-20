# LifeInfo — 生活资料库

> 文档对齐 v3.68.7 ｜ 最后核对 2026-11-30

设计稿：`docs/2026-11-26-生活资料库-设计v1.0.md`。

**一条 = 一个信息点**：缴电费账号、某个人的手机号、一个有效地址这类「要时能瞬间查到」的个人信息。
它是**资料**，不是档案（评价）、账本（流水）、关系（事件）——没有统计、没有状态机、没有图表。

## Models

| Model | Table | 用途 |
|---|---|---|
| `LifeInfoItem` | `lifeinfo_item` | 一条资料（`item_id` / `title` / `kind` / `value` / `note` / `tags`） |

### 三条建模纪律

1. 🔴 **不存密码 / 验证码 / 密钥**：凭据需要加密与访问审计，性质不同。模型里刻意没有 password 字段，
   页面与 API 也不出现，从根上挡住混进来。
2. 🔴 **不加唯一约束**：`title` 是用户能改的字段，拿它当去重键违反「幂等键不建在可改字段上」；
   两个「张三」各有号码是合法的。
3. `kind` 五值（`account`/`contact`/`address`/`document`/`other`）是**同轴同质**的分类
   （都是「这段信息是什么」）。缴费账号 / 网站账号这类二级细分写进 `title`——0 条数据时猜枚举就是猜。

## 口径单一真源

`constants.py` 是 `kind` 取值的唯一存放处，前端不写第二份 label：
`GET /api/lifeinfo/meta/` 下发 `kind_options`，由 `KIND_CHOICES` 派生。

## API Endpoints

前缀 `/api/lifeinfo/`（路由名是空前缀，列表 = `/api/lifeinfo/`）

| 方法 | 端点 | 用途 |
|---|---|---|
| GET/POST | `/` | 列表 / 创建。筛选：`?kind=&search=` |
| GET/PUT/PATCH/DELETE | `/<item_id>/` | 详情 / 更新 / 删除 |
| GET | `/meta/` | 下发 `kind_options` |

🔴 **列表不分页**（`pagination_class = None`）⇒ 返回**裸数组**。若将来加分页，消费侧必须同步改，
否则按数组取用会得「假 0」。

🔴 **参数错返 400**：`?kind=accout`（拼错）若只是过滤不到东西，页面会显示「还没记过」（假 0）。
`?search=` 命中 title / value / tags / note 四字段，覆盖「记得姓什么」「记得是电费」两类模糊回忆。

## 脱敏：规则只在前端一份

后端出参**发原文**（`value` 不在这里掩码）——脱敏是展示层的事，规则全在 `shared/utils/privacy.ts`。
后端若也掩，就会出现第二套 Python 规则，与前端漂移。

顶栏全局搜索的 lifeinfo 分支是唯一例外：`content` **刻意发空串**、只发 `title`，
由前端 `SearchBar` 对 lifeinfo 组 title 走 `maskText()`（见 `apps/core/views.py::GlobalSearchView`）。
Python 侧不新造掩码规则。

## 全局搜索接入

`core/views.py::GlobalSearchView` 第 5 分支：`module='lifeinfo'`、`module_name='🗂 生活资料'`。
前端点结果带 `?focus=<item_id>` 直达详情（其它模块只跳页面）。

⚠️ 该分支用裸 `except` + `logger.warning`（沿用现有四个模块的写法）。没接上时其它分支仍正常返回，
页面看起来像「搜不到就是没这条」⇒ **测试里专门有一条钉子**断言 `groups` 含 `module='lifeinfo'`
（`tests/test_lifeinfo.py::TestGlobalSearch::test_search_branch_wired`）。

## 边界

- `user_id` 字段存在但只是预留（单用户系统，视图不读写、不做隔离）。
- 不进 `summary` / `selfrun` / `wealth` 任何统计口径——这个模块没有可统计的量。
- 侧栏「工具箱」组入口，默认不归档（藏进归档抽屉会重演「找不到」）。
- 路由 `/lifeinfo` 是独立顶级路由，不塞进 `/toolkit` 的 children。
