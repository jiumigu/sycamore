/** 影视观看 —— 类型与枚举的唯一副本。
 *
 *  🔴 下面三张表（`FORM_*` / `STATUS_*`）是后端 `MediaItem` 常量的**副本**：
 *     枚举不是接口下发，改后端必须同步改这里。不一致时的表现是「下拉里少一项」
 *     或「选了之后 400」，两种都不容易一眼看出原因。
 */

export type MediaForm = 'movie' | 'series'
export type MediaStatus = 'to_watch' | 'watching' | 'finished' | 'dropped'

export interface MediaItem {
  media_id: number
  title: string
  creator: string
  form: MediaForm
  form_display: string
  status: MediaStatus
  status_display: string
  /** 1–5；`null` = 还没评（**不是 0 分**） */
  rating: number | null
  episodes_total: number | null
  episodes_seen: number | null
  started_on: string | null
  closed_on: string | null
  tags: string
  note: string
  created_at: string | null
  updated_at: string
}

export interface MediaListParams {
  page?: number
  page_size?: number
  status?: MediaStatus
  form?: MediaForm
  creator?: string
  /** 筛 `closed_on` 的年份，不是创建年 */
  year?: string | number
  search?: string
  ordering?: string
}

export interface MediaStats {
  total_count: number
  to_watch_count: number
  watching_count: number
  finished_count: number
  dropped_count: number
  finished_this_year: number
  rated_count: number
  /** `null` = 一条都没评，显示 `—`，不是 0.0 */
  avg_rating: number | null
  /** 百分比，1 位小数；分母为 0 时是 `null` */
  completion_rate: number | null
  unattributed_count: number
  /** 年份下拉的选项：有结束日的那些年（由数据给，不写死范围） */
  closed_years: number[]
  form_stats: Array<{ form: MediaForm; form_display: string; count: number }>
  monthly_finished: Array<{ month: string; count: number }>
}

/** 主创榜里的一条作品（点开榜上某个人时列出来的那几部） */
export interface MediaCreatorItem {
  media_id: number
  title: string
  form: MediaForm
  status: MediaStatus
  rating: number | null
  closed_on: string | null
  creator: string
}

export interface MediaCreatorRow {
  name: string
  read_count: number
  finished_count: number
  dropped_count: number
  rated_count: number
  /** `null` = 这几部都没评分 ⇒ 显示 `—` */
  avg_rating: number | null
  best_rating: number | null
  items: MediaCreatorItem[]
}

/** `GET /api/media/creators/`
 *
 *  `creators` 已按「进榜在前 → 平均分降序 → 有评分部数降序 → 名字」排好，**前端不许再排**。
 *  `names` 是**另一个用途**：录入弹窗的名字补全，含全部状态（不只是榜上那些）。 */
export interface MediaCreatorsPayload {
  min_rated: number
  unattributed_label: string
  summary: {
    creator_count: number
    qualified_count: number
    single_count: number
    unattributed_read_count: number
  }
  names: string[]
  creators: MediaCreatorRow[]
}

// ── 枚举与文案 ────────────────────────────────────────────────

export const FORM_OPTIONS: MediaForm[] = ['movie', 'series']

export const FORM_LABELS: Record<MediaForm, string> = {
  movie: '电影',
  series: '剧集',
}

export const STATUS_OPTIONS: MediaStatus[] = ['to_watch', 'watching', 'finished', 'dropped']

export const STATUS_LABELS: Record<MediaStatus, string> = {
  to_watch: '想看',
  watching: '在看',
  finished: '看完',
  dropped: '弃剧',
}

/** 状态 → el-tag 颜色。**一个元素只承载一个量**：颜色答「还能不能推进」，
 *  文字答「在哪个阶段」。想看灰（还没开始）、在看蓝（正在推）、看完绿、
 *  弃剧红（是终止，不是暂停 —— 所以没有橙色「搁置」）。 */
export const STATUS_TAG_TYPE: Record<
  MediaStatus, 'info' | 'primary' | 'success' | 'danger'
> = {
  to_watch: 'info',
  watching: 'primary',
  finished: 'success',
  dropped: 'danger',
}

/** 「已看」= 看完 + 弃剧。与后端 `MediaItem.STATUS_CLOSED` 同一个口径。 */
export const CLOSED_STATUS: MediaStatus[] = ['finished', 'dropped']

/** 评分文案：`null` 是「未评」，不是 0 分。
 *  1–4 用形容词，5 单独给「神作」—— 和书籍的「人生必读」是两个量纲，不要互相借词。 */
export const RATING_TEXTS = ['不推荐', '一般', '推荐', '很推荐', '神作']

export function ratingText(value: number | null | undefined): string {
  if (value === null || value === undefined) return '—'
  return RATING_TEXTS[value - 1] ?? '—'
}

/** 「进度」列：**只有「剧集 + 在看」有「追到第几集」**，其余一格 `—`。
 *
 *  🔴 `null` 与 `0` 分开：`—/12` 是「没填」，`0/12` 是「点开了但一集没看完」。
 *  拼成字符串会把这两个变成同一个东西，所以这里必须显式判 `null`。
 *  🔴 形态是 `movie` 时即使库里还留着集数（改形态不清空）也不显示 ——
 *  这就是 `form` 参与判断的原因。
 *  🔴 看完（finished）要给个「完成」信号，别再空着：剧集有总集数 → `12/12`
 *  （用 total 填两侧，不碰 `episodes_seen`——切「看完」时它已不随表单提交、
 *  留在库里的可能是追剧中途的旧值）；电影或没记集数 → 「看完」。 */
export function progressText(item: Pick<MediaItem, 'form' | 'status' | 'episodes_seen' | 'episodes_total'>): string {
  if (item.status === 'finished') {
    if (item.form === 'series' && item.episodes_total !== null && item.episodes_total !== undefined) {
      return `${item.episodes_total}/${item.episodes_total}`
    }
    return '看完'
  }
  if (item.form !== 'series' || item.status !== 'watching') return '—'
  const seen = item.episodes_seen === null || item.episodes_seen === undefined
    ? '—' : String(item.episodes_seen)
  const total = item.episodes_total === null || item.episodes_total === undefined
    ? '—' : String(item.episodes_total)
  return `${seen}/${total}`
}

/** 弹窗表单的初值 —— 新建时用它，编辑时逐字段覆盖。 */
export function emptyMediaForm() {
  return {
    title: '',
    creator: '',
    form: 'movie' as MediaForm,
    status: 'to_watch' as MediaStatus,
    rating: null as number | null,
    episodes_total: null as number | null,
    episodes_seen: null as number | null,
    note: '',
    started_on: '' as string,
    closed_on: '' as string,
    tags: '',
  }
}

export type MediaFormState = ReturnType<typeof emptyMediaForm>
