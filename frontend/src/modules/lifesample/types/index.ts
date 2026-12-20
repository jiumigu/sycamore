export type SampleType = 'acquaintance' | 'online' | 'historical' | 'celebrity' | 'fictional'

export type SampleStatus = 'collected' | 'verified' | 'reviewed'

export type SampleRelevance = 'high' | 'reference' | 'knowledge'

export const SampleTypeLabels: Record<SampleType, string> = {
  acquaintance: '熟人',
  online: '网友',
  historical: '历史人物',
  celebrity: '知名人士',
  fictional: '虚构人物',
}

export const SampleTypeIcons: Record<SampleType, string> = {
  acquaintance: '👤',
  online: '🌐',
  historical: '📜',
  celebrity: '🧑',
  fictional: '🎭',
}

export const StatusConfig: Record<SampleStatus, { label: string; icon: string; color: string }> = {
  collected: { label: '已收集', icon: '📥', color: '#909399' },
  verified: { label: '已核实', icon: '🔍', color: '#409EFF' },
  reviewed: { label: '已审阅', icon: '✅', color: '#67C23A' },
}

export const RelevanceConfig: Record<SampleRelevance, { label: string; icon: string; color: string }> = {
  high: { label: '高度借鉴', icon: '🔥', color: '#E6A23C' },
  reference: { label: '参考', icon: '📖', color: '#409EFF' },
  knowledge: { label: '了解', icon: '👀', color: '#909399' },
}

export interface LifeSample {
  id: number
  name: string
  alias: string
  sample_type: SampleType
  tags: string[]
  summary: string
  obsidian_path: string
  obsidian_full_path: string
  my_note: string
  related_goals: number[]
  related_diary: number[]
  status: SampleStatus
  status_label: string
  verified_at: string | null
  reviewed_at: string | null
  relevance: SampleRelevance
  relevance_label: string
  relevance_reason: string
  created_at: string
  updated_at: string
}

export interface LifeSampleForm {
  name: string
  alias: string
  sample_type: SampleType
  tags: string[]
  summary: string
  obsidian_path: string
  my_note: string
  status: SampleStatus
  relevance: SampleRelevance
  relevance_reason: string
}

export interface ObsidianConfig {
  id: number
  enabled: boolean
  vault_path: string
  samples_folder: string
  updated_at: string
}

export interface ScanResult {
  name: string
  alias: string
  era: string
  region: string
  birth_year: number | null
  death_year: number | null
  type: string
  tags: string[]
  summary: string
  path: string
  filename: string
  modified_at: string
  exists: boolean
}

export interface SyncMigration {
  name: string
  old_path: string
  new_path: string
}

export interface SyncResult {
  success: boolean
  message: string
  created: string[]
  updated: string[]
  migrated?: SyncMigration[]
  skipped: string[]
  total: number
}

export interface Stats {
  total: number
  synced: number
  pending: number
  obsidian_files: number
  status: Record<SampleStatus, number>
  relevance: Record<SampleRelevance, number>
}

// ─── 人生借鉴闭环（v3.68.11）───

export type IssueCategory = '' | 'livelihood' | 'self' | 'relation' | 'interest'

export type IssueStatus = 'active' | 'paused' | 'resolved'

export type LessonSource = 'film' | 'book' | 'reality' | 'podcast' | 'other'

export const IssueCategoryLabels: Record<Exclude<IssueCategory, ''>, string> = {
  livelihood: '谋生',
  self: '自我',
  relation: '关系',
  interest: '兴趣',
}

export const IssueStatusConfig: Record<IssueStatus, { label: string; color: string }> = {
  active: { label: '活跃', color: '#409EFF' },
  paused: { label: '已搁置', color: '#909399' },
  resolved: { label: '已解决', color: '#67C23A' },
}

export const LessonSourceLabels: Record<LessonSource, string> = {
  film: '影视',
  book: '书',
  reality: '现实',
  podcast: '播客',
  other: '其他',
}

export interface LifeIssue {
  id: number
  title: string
  category: IssueCategory
  category_label: string
  status: IssueStatus
  status_label: string
  note: string
  lesson_count: number
  created_at: string
  updated_at: string
}

export interface LifeLesson {
  id: number
  issue: number
  issue_title: string
  sample: number | null
  sample_name: string | null
  person_name: string
  source: LessonSource
  source_label: string
  quote: string
  dilemma: string
  response: string
  my_move: string
  outcome: string
  reviewed_at: string | null
  created_at: string
  updated_at: string
}

export interface LifeIssueForm {
  title: string
  category: IssueCategory
  status: IssueStatus
  note: string
}

export interface LifeLessonForm {
  issue: number
  sample: number | null
  person_name: string
  source: LessonSource
  quote: string
  dilemma: string
  response: string
  my_move: string
  outcome: string
}
