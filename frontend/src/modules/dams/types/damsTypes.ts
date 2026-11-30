/** 数字资产 —— 判决台账 类型定义。
 *
 * 中文标签一律用后端下发的 `*_display`，这里只有配色（显示层的事）。
 */

export type MediaType = 'internal' | 'external' | 'old_pc' | 'cloud'
export type ScanMode = 'direct' | 'export' | 'manual'
export type Verdict = 'unjudged' | 'keep' | 'purge' | 'defer'
export type Importance = 'critical' | 'normal' | 'none'
export type ActionType =
  | 'scan' | 'decide' | 'purge' | 'restore' | 'copy' | 'archive' | 'reacquire' | 'vanished'

export interface DamsMedia {
  id: number
  name: string
  media_type: MediaType
  media_type_display: string
  identity: string
  capacity_gb: number | null
  free_gb: number | null
  scan_mode: ScanMode
  scan_mode_display: string
  can_write: boolean
  is_single_point: boolean
  is_primary: boolean
  is_available: boolean
  last_scanned_at: string | null
  note: string
  created_at: string
  updated_at: string
}

export interface DamsResource {
  id: number
  media: number
  media_name: string
  rel_path: string
  title_key: string
  kind: 'dir' | 'file'
  size_mb: number | null
  own_size_mb: number | null
  file_count: number | null
  last_modified_on: string | null
  importance: Importance
  importance_display: string
  verdict: Verdict
  verdict_display: string
  verdict_reason: string
  decided_on: string | null
  review_on: string | null
  first_seen: string
  last_scanned: string | null
}

export interface TreeRow {
  /** 盘节点为 null：它是后端合成的，库里没有这一条，不能拿来判决 */
  id: number | null
  name: string
  rel_path: string
  kind: 'dir' | 'file'
  size_mb: number | null
  own_size_mb: number | null
  file_count: number | null
  last_modified_on: string | null
  importance: Importance | null
  importance_display?: string
  verdict: Verdict
  /** 继承后的实际判决：自己有判决用它，否则取最近祖先。只在接口层算，不落库 */
  effective: Verdict
  verdict_reason: string
  decided_on: string | null
  review_on: string | null
  has_children: boolean
  judged_below: number
  /** 已不再出现：磁盘上没了、但台账行保留（判过是历史不删）。浏览列表标灰「已不在」 */
  vanished: boolean
  /**
   * 后端合成的节点（库里没有这一条，不能判决，只用来下钻）：
   * - `volume`：盘。清单里只有目录、没有「E:」这条记录
   * - `missing`：这一层目录自己从没进过台账（只扫过它下面的子目录，或老清单缺中间层）
   */
  virtual?: boolean
  virtual_kind?: 'volume' | 'missing'
}

/** 删除预览里的一条记录 */
export interface DeleteItem {
  id: number
  rel_path: string
  verdict: Verdict
  size_mb: number | null
}

/** 删台账记录的报告。`blocked` 非空时整批不删 —— 部分成功会留下残缺子树 */
export interface DeleteReport {
  dry_run: boolean
  roots: DeleteItem[]
  /** 会连带删掉的下级（前端用它劝「一共 N 条」，不能只报选中数） */
  descendants: DeleteItem[]
  /** 判过的：删不了。整批拒绝，而不是「能删的先删」 */
  blocked: DeleteItem[]
  deleted: number
}

export interface TreePayload {
  media_id: number
  media_name: string
  prefix: string
  breadcrumbs: Array<{ name: string; rel_path: string }>
  rows: TreeRow[]
  summary: {
    local_count: number
    local_unjudged: number
    local_size_mb: number
    media_unjudged_total: number
  }
}

export interface MediaStat {
  id: number
  name: string
  media_type: MediaType
  /** 中文标签由后端下发，前端不再用本地枚举表渲染列表 */
  media_type_display: string
  capacity_mb: number | null
  registered_mb: number
  /** null = 没有容量数据，**不是 0**（0 会被读成「这块盘是空的」） */
  blind_mb: number | null
  blind_reason: string | null
  /** 登记量 > 容量：多半是容量只填了其中一块盘（一台机器多盘时最常见） */
  over_capacity: boolean
  /** 超出多少 MB；不在超容量状态时为 null */
  over_mb: number | null
  scan_mode: ScanMode
  scan_mode_display: string
  can_write: boolean
  is_single_point: boolean
  is_primary: boolean
  is_available: boolean
  last_scanned_at: string | null
  /** 编辑弹窗必须回显它 —— 不回显就会在保存时把备注清空 */
  note: string
  resource_count: number
  /** 登记资源对应的实际文件数（cover 集求和，父含子去重）；null = 没登记过文件数，不是 0 */
  file_count: number | null
  /** 逐盘汇总：一块介质（旧电脑）上有几块盘，各登记了多少 */
  volumes: VolumeRollup[]
}

export interface VolumeRollup {
  /** 盘标签（`E:`）；空串表示没有盘前缀的记录（老清单 / 手工登记） */
  label: string
  count: number
  unjudged: number
  /** 盘下直接子项大小之和，不含父子重复 */
  top_size_mb: number
  last_scanned: string | null
}

/** 「怎么扫」的引导：文案与命令模板全部由后端给，前端只替换 `{root}` */
export interface ScanGuideVariant {
  platform: 'posix' | 'windows'
  label: string
  template: string
  placeholder: string
}

export interface ScanGuide {
  mode: ScanMode
  title: string
  hint: string
  /** manual 模式拿不到清单 ⇒ false，此时 variants 为空 */
  supported: boolean
  steps: string[]
  variants: ScanGuideVariant[]
}

/** 导入报告（`dry_run` 时同样返回，只是没写库） */
/** 一次导入的对账数字。条数 ≠ 文件数：一条目录可能是几千个文件。
 *  `null` 是「算不出」（清单没带文件数），不是 0。净变化也由后端给。 */
export interface ImportStats {
  entry_count: number
  added_items: number
  added_files: number | null
  added_mb: number | null
  removed_items: number
  removed_files: number | null
  removed_mb: number | null
  changed_items: number
  unchanged_items: number
  /** 净变化文件数 = 新增 − 不再出现 + 目录内变多 − 目录内变少（后端算，前端不加） */
  net_files: number | null
  net_mb: number | null
  /** 目录还在、里面文件变少的部分（已扣掉整条消失/新增的子路径，不与另两栏重复） */
  shrunk_files: number | null
  shrunk_mb: number | null
  grown_files: number | null
  grown_mb: number | null
}

/** 一条「导入批次」= 一次导入留下的对账结果 */
export interface DamsImportBatchRow extends ImportStats {
  id: number
  media: number
  media_name: string
  /** 清单自称来自哪个盘（`E:`）；旧脚本产物为空串 */
  root_label: string
  prefix: string
  scope: string
  scanned_at: string | null
  imported_at: string
  /** 这条批次写下的「已不在」动作条数。删除时会连带删掉这么多，确认框要写出来 */
  action_count: number
}

export interface BatchItem {
  rel_path: string
  file_count: number | null
  size_mb: number | null
}

/** 目录还在、里面数变了的一条。数值是**导入那一刻的快照**，不随后续重扫变 */
export interface ChangedItem {
  rel_path: string
  before_files: number | null
  after_files: number | null
  /** 已扣掉「落在这条路径下面的整条新增/消失」，是真正的「就地增删」 */
  delta_files: number | null
  before_mb: number | null
  after_mb: number | null
  delta_mb: number | null
}

export interface DamsImportBatchDetail extends DamsImportBatchRow {
  items: { total: number; limit: number; rows: BatchItem[] }
  changed: { total: number; limit: number; rows: ChangedItem[] }
}

export interface ImportReport {
  media: string
  /** 清单自称来自哪个盘（`E:` / `Seagate`）；老清单没有则为空串 */
  root_label: string
  /** `rel_path` 会加的前缀（`E:/`）；空串表示不加前缀 */
  prefix: string
  /** 这份清单覆盖的范围（`E:/003-成果库/`）：差异只在这一段里比 */
  scope: string
  scanned_at: string | null
  entry_count: number
  added: string[]
  updated: string[]
  unchanged: number
  removed: string[]
  /** 仍然不在、但上次已经记过的条数（不计入 `stats.removed_*`，也不用重记动作） */
  removed_repeat: number
  /** 这次会自动从台账删掉的消失目录（未判 + 子树干净）。预览里摆给人看，确认才真删 */
  auto_deleted: string[]
  /** 保留并标「已不在」的（判过 / 有动作 / 子树有判过 / 清单不自洽） */
  vanished_kept: string[]
  resurfaced: string[]
  similar: Array<{ rel_path: string; title_key: string }>
  /** 本次对账：条数 / 文件数 / MB，全部由后端算好 */
  stats: ImportStats
  /** 批次 id；`dry_run` 为 null（预览不落库） */
  batch: number | null
  dry_run: boolean
}

export interface ManualResourcePayload {
  media: number
  rel_path: string
  kind?: 'dir' | 'file'
  size_mb?: number | null
  own_size_mb?: number | null
  file_count?: number | null
  title_key?: string
}

export interface VerdictQuestion {
  answer: string
  verdict: Verdict
  hint?: string
}

export interface OverviewPayload {
  cards: {
    /** 备份风险 = 极重要且（未备份 或 过期）；一般的只进备份 tab，不上首页 */
    backup_at_risk: { count: number; size_mb: number }
    on_single_point: { count: number; size_mb: number }
    defer_overdue: {
      count: number
      items: Array<{ id: number; rel_path: string; review_on: string | null; days_over: number | null }>
    }
    blind_spot: { mb: number | null; reason: string | null; complete: boolean }
  }
  pending: { unjudged: number; defer: number; keep: number; purge: number }
  freed: { month_mb: number; total_mb: number }
  media: MediaStat[]
  verdict_questions: VerdictQuestion[]
}

export interface DamsActionRow {
  id: number
  resource: number
  rel_path: string
  media_name: string
  /** 系统推断的动作（已不在）挂在哪次导入上；人做的动作与升级前的旧行为 null */
  batch: number | null
  action: ActionType
  action_display: string
  acted_on: string
  freed_mb: number | null
  /** 动作发生时的快照，不随后续重扫变化 */
  file_count: number | null
  size_mb: number | null
  note: string
  created_at: string
}

export interface CheckHit {
  id: number
  media_name: string
  rel_path: string
  title_key: string
  size_mb: number | null
  verdict_reason: string
  decided_on: string | null
  purged_on: string | null
  matched_by: 'title_key' | 'rel_path'
}

export interface DecidePayload {
  verdict: Exclude<Verdict, 'unjudged'>
  reason?: string
  review_on?: string | null
  title_key?: string
  force?: boolean
}

export interface KeptDescendant {
  id: number
  rel_path: string
  title_key: string
  size_mb: number | null
}

/** 判决徽标配色：只这一份，别在组件里再写一套 */
export const VERDICT_TAG_TYPE: Record<Verdict, 'info' | 'success' | 'danger' | 'warning'> = {
  unjudged: 'info',
  keep: 'success',
  purge: 'danger',
  defer: 'warning',
}

/** 判决徽标文字：未判与待定要能分开看，否则「待定」会被当成「没管」 */
export const VERDICT_LABELS: Record<Verdict, string> = {
  unjudged: '未判',
  keep: '留',
  purge: '清',
  defer: '待定',
}

/** 介质类型 / 取数方式的下拉选项。
 *  ⚠️ 与后端 `dams/constants.py` 的 `MEDIA_TYPE_CHOICES` / `SCAN_MODE_CHOICES` 一一对应；
 *  后端加类型时这里也要加（列表展示用后端下发的 `*_display`，只有下拉需要这份）。
 *
 *  `hint` 是**给填表的人看的一句话**：三个词本身不解释「选完要去哪」，选错了也不会有报错。 */
export const MEDIA_TYPE_OPTIONS: Array<{ value: MediaType; label: string }> = [
  { value: 'internal', label: '本机内置' },
  { value: 'external', label: '移动硬盘' },
  { value: 'old_pc', label: '旧电脑' },
  { value: 'cloud', label: '网盘' },
]

export const SCAN_MODE_OPTIONS: Array<{ value: ScanMode; label: string; hint: string }> = [
  {
    value: 'direct',
    label: '直接扫描',
    hint: '本机就能看到这块盘（内置盘、正插着的外接盘）：在「怎么扫」里拿命令，在本机直接跑。',
  },
  {
    value: 'export',
    label: '导出清单',
    hint: '本机看不到（旧电脑、另一台机器）：在那台机器扫出 manifest.json，拷回来点「导入清单」。',
  },
  {
    value: 'manual',
    label: '手工填写',
    hint: '连清单都导不出（云盘、手机）：去「浏览」页点「手工新增」，一条条加。',
  },
]

/** 动作类型的筛选下拉与配色（与后端 `DamsAction.ACTION_CHOICES` 对应） */
export const ACTION_OPTIONS: Array<{ value: ActionType; label: string }> = [
  { value: 'decide', label: '判决' },
  { value: 'purge', label: '清理' },
  { value: 'reacquire', label: '改判回留' },
  { value: 'vanished', label: '已不在' },
  { value: 'copy', label: '复制' },
  { value: 'archive', label: '归档' },
  { value: 'restore', label: '恢复' },
  { value: 'scan', label: '扫描' },
]

export const ACTION_TAG_TYPE: Record<ActionType, 'info' | 'success' | 'danger' | 'warning' | 'primary'> = {
  scan: 'info',
  decide: 'primary',
  purge: 'danger',
  restore: 'success',
  copy: 'info',
  archive: 'info',
  reacquire: 'warning',
  vanished: 'info',
}

/** 重要程度：与判决正交 —— 判决回答「留不留」，重要程度回答「值不值得备份」。
 *  ⚠️ 与后端 `dams/constants.py` 的 `IMPORTANCE_CHOICES` 一一对应。 */
export const IMPORTANCE_LABELS: Record<Importance, string> = {
  critical: '极重要',
  normal: '一般',
  none: '无所谓',
}

export const IMPORTANCE_TAG_TYPE: Record<Importance, 'danger' | 'warning' | 'info'> = {
  critical: 'danger',
  normal: 'warning',
  none: 'info',
}

export const IMPORTANCE_OPTIONS: Array<{ value: Importance; label: string }> = [
  { value: 'critical', label: '极重要' },
  { value: 'normal', label: '一般' },
  { value: 'none', label: '无所谓' },
]

/** 备份跟踪里的一条。state：unbacked 未备份 / fresh 新鲜 / stale 过期 */
export interface BackupEntry {
  id: number
  rel_path: string
  title_key: string
  media_id: number
  media_name: string
  importance: Importance
  importance_display: string
  size_mb: number | null
  last_modified_on: string | null
  last_backup_on: string | null
  state: 'unbacked' | 'fresh' | 'stale'
  /** 落后天数，只有 stale 有 */
  days_stale: number | null
  /** 副本所在的介质名（跨介质同名副本） */
  copy_media: string[]
}

export interface BackupPayload {
  primary_media: Array<{ id: number; name: string }>
  summary: {
    critical_unbacked: number
    critical_stale: number
    normal_unbacked: number
    normal_stale: number
  }
  alerts: BackupEntry[]
  warnings: BackupEntry[]
  ok: BackupEntry[]
}
