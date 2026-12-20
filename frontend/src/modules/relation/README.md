# Relation — 关系管理前端

> 文档对齐 v3.68.7 ｜ 最后核对 2026-11-30

| 文件/组件 | 职责 |
|-----------|------|
| `RelationView.vue` | 关系总览（联系人/读者群体双 TAB，4统计卡+3ECharts+待提醒+卡片网格+CRUD弹窗） |
| `RelationshipDetail.vue` | 关系详情（档案卡片+能量趋势/频率双图+互动时间线+CRUD弹窗） |
| `ReaderView.vue` | 读者群体主页（群体卡片列表+认知共振点+互动记录+筛选+CRUD） |
| `relationshipStore.ts` | 关系档案 Pinia 状态管理 |
| `readerStore.ts` | 读者群体 Pinia 状态管理 |
| `relationshipApi.ts` | API 调用封装（14函数） |
| `readerApi.ts` | 读者群体 API 调用封装（8函数） |
| `relationshipTypes.ts` | 关系档案类型定义 + QUALITY_CONFIG/STATUS_OPTIONS 等 |
| `readerTypes.ts` | 读者群体类型定义 + INTERACTION_TYPE_OPTIONS + ENERGY_COLORS |
| `conflictApi.ts` | 冲突事件 API 调用封装（CRUD + 统计） |
| `conflictTypes.ts` | 冲突事件类型定义（ConflictEvent / ConflictStats） |
| `components/reader/ReaderGroupCard.vue` | 读者群体卡片（含交互数和总能量） |
| `components/reader/InteractionForm.vue` | 新增读者互动表单（含能量滑块 + 互动日期） |
| `components/reader/ResonanceList.vue` | 认知共振点列表 |
| `components/reader/MonthlySummaryTab.vue` | **月度复盘**标签页（v3.64.93 改名）。「本月取关」自动算 = 上月总关注 + 本月新增 − 本月总关注，**缺上月记录或未填总关注 ⇒ `null` + 原因提示并拦保存**，不把上月粉丝整个算成取关。年度卡「最佳月份」由后端按新增关注评选、带年份；发文篇数 / 单篇最高阅读为新增字段。年份筛选与列表**同源**（切页签 / 保存后按上次条件重拉，不无参重拉） |
| `stores/conflictStore.ts` | 冲突事件 Pinia 状态管理（CRUD + 统计 + 事件列表） |
| `views/ConflictTrackerView.vue` | 冲突追踪（成长记录）主页，路由 `/relation/conflicts`；自 v3.63.8 起从「关系管理」页头进入，不占菜单项，页内保留「← 关系管理」回程（情绪等级标签/解决状态/关联人搜索/隐私脱敏/统计卡片+趋势图） |
