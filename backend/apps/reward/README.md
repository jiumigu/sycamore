# Reward — 奖励池

> 文档对齐 v3.68.7 ｜ 最后核对 2026-11-30

## Models
| Model | Table | 用途 |
|-------|-------|------|
| RewardPool | reward_pool | 单例奖励池 |
| RewardTransaction | reward_transaction | 奖励流水 |
| GiftList | reward_gift_list | 礼物清单 |

## 交易类型 (TRANSACTION_TYPES)

| 类型 | 用途 |
|------|------|
| milestone_complete | 里程碑完成 |
| milestone_update | 里程碑修改 |
| milestone_delete | 里程碑删除 |
| sugar_create | 小确幸新增 |
| sugar_update | 小确幸修改（快乐程度变化） |
| sugar_delete | 小确幸删除 |
| gift_exchange | 礼物兑换 |
| gift_exchange_revert | 撤销兑换（**冲销笔**，金额为正但**不是收入**，见下） |
| withdraw | 提取 |
| inbox_complete | 收件箱完成 |
| goal_complete | 目标完成 |

## 核心逻辑（services.py）
- 奖励池是单例模式，但**四个数字全部由流水聚合派生**（v3.63.16）：`income = Sum(amount>0)`、`expense = Sum(amount<0)`、`balance = income + expense`、`withdrawn = -expense`。池表的 `total_earned` / `total_withdrawn` **不再参与展示**；只读 `get_pool()` 不 `get_or_create`。
- 删除流水按**方向**回退：正数只减 earned、负数只减 withdrawn。旧公式 `earned - tx.amount` 会把负数流水当成加，删一笔大额兑换就虚增一万。
- `stats/sources` 只统计 `amount>0`，四源之和必须严格等于累计获得。
- `add/adjust/deduct` 三入口统一走 `_to_decimal()`（`Decimal(str(v))`）。
- 金额出参用 `core.fields.AmountNumberField`（出参 number / 入参 Decimal），礼物价格两个字段显式声明、`actual_reward` 允许 `null`。
- 所有奖励变动自动调用 `_check_gift_availability()`；`exchange_gift()` 校验 waiting + 余额充足后扣池记流水。
- `GiftListSerializer` 用 `_pool()` 实例缓存，避免每条礼物重复聚合（21→4 条 SQL）。

## 撤销兑换（v3.65.1，冲销不删流水）

`RewardPoolService.revert_gift_exchange(gift_id, *, note='')` —— **追加一笔冲销流水**（`gift_exchange_revert`），
不删原兑换记录，账本逐笔可查。

- 退款金额取**最近一笔 `gift_exchange` 流水**，不取 `gift.actual_reward` 字段（两者可能被单独改过而不一致）。
- 冲销笔金额为正，但**不是新收入**：`get_pool()` / `get_stats_by_source()` 都把它剔除出「累计获得」，单列 `refund`；
  余额按 `income + expense` 派生，退回即余额回升。若计入收入，会出现「累计获得」虚增、且四源之和对不上（v3.65.1 修的 bug）。
- 礼物状态回到 `redeemed` 之前的样子，`actual_reward` / `redeemed_at` 清空，再按当前余额走 `_check_gift_availability()`
  在 `pending` / `waiting` 自动归位。同一礼物可「兑换→撤销→再兑换」，每次冲最近那笔。
- ⚠️ **当前只有服务层实现（`services.py` + 测试 `test_gift_revert.py`），没有 HTTP 端点、前端也没有撤销入口** ——
  接 UI 时新增 `POST /gifts/<pk>/revert/` 调这个函数即可，别在视图里重写冲销逻辑。

## 礼物状态流
`pending(余额不足) ↔ waiting(可兑换) → redeemed/cancelled(终态)`（撤销 = `redeemed` 退回 `pending`/`waiting`）

## API Endpoints

前缀 `/api/reward/`

| 方法 | 端点 | 用途 |
|------|------|------|
| GET | /pool/ | 奖励池概览 |
| GET | /transactions/ | 流水列表（分页+筛选） |
| DELETE | /transactions/&lt;id&gt;/ | 删除流水 |
| GET | /stats/sources/ | 奖励来源统计 |
| GET/POST | /gifts/ | 礼物列表/新建 |
| GET | /gifts/stats/ | 礼物统计 |
| GET/PUT/DELETE | /gifts/<id>/ | 礼物详情/更新/删除 |
| POST | /gifts/<id>/redeem/ | 兑换礼物 |
| POST | /gifts/<id>/cancel/ | 取消礼物 |
