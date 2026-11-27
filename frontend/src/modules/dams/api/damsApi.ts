import request from '@/shared/utils/request'
import type {
  BackupPayload,
  DecidePayload,
  DamsMedia,
  DeleteReport,
  Importance,
  ImportReport,
  ManualResourcePayload,
  OverviewPayload,
  ScanGuide,
  ScanMode,
  TreePayload,
} from '../types/damsTypes'

// ─── 概览 ───
export function getOverview() {
  return request({ url: '/dams/overview/', method: 'get' })
}

// ─── 备份跟踪 ───
export function getBackup() {
  return request<BackupPayload>({ url: '/dams/backup/', method: 'get' })
}

/** 标记「刚备份过」—— 写一条 copy 动作，acted_on = 今天 */
export function markBackedUp(id: number, note?: string) {
  return request({ url: `/dams/resources/${id}/mark-backed-up/`, method: 'post', data: { note } })
}

/** 改重要程度 —— 与判决正交，独立写入口 */
export function setImportance(id: number, importance: Importance) {
  return request({ url: `/dams/resources/${id}/importance/`, method: 'post', data: { importance } })
}

// ─── 介质 ───
export function getMediaList() {
  return request({ url: '/dams/media/', method: 'get' })
}

export function createMedia(data: Partial<DamsMedia>) {
  return request({ url: '/dams/media/', method: 'post', data })
}

export function updateMedia(id: number, data: Partial<DamsMedia>) {
  return request({ url: `/dams/media/${id}/`, method: 'patch', data })
}

export function deleteMedia(id: number) {
  return request({ url: `/dams/media/${id}/`, method: 'delete' })
}

/** 取数方式的「下一步」：文案 + 命令模板（后端下发，前端只替换 `{root}`） */
export function getScanGuide(mode: ScanMode) {
  return request<ScanGuide>({ url: '/dams/scan-guide/', method: 'get', params: { mode } })
}

/** 下载扫描脚本本体。
 *
 *  🔴 要扫的机器上常常没有这个仓库（旧电脑只装了 Python），只给命令等于断头路。
 *  用 blob 而不是 `<a href>`：拿得到失败原因，不会在弹窗里打开一段 JSON。
 */
export function downloadScanScript() {
  return request<Blob>({
    url: '/dams/scan-script/',
    method: 'get',
    responseType: 'blob',
  })
}

/** 导一份扫描清单。`dryRun` 时只算差异、不写库 */
export function importManifest(mediaId: number, manifest: unknown, dryRun: boolean) {
  return request<ImportReport>({
    url: `/dams/media/${mediaId}/import/`,
    method: 'post',
    data: { manifest, dry_run: dryRun },
  })
}

// ─── 资源 ───
export interface ResourceQuery {
  media?: number
  verdict?: string
  search?: string
  page?: number
  page_size?: number
}

export function getResourceList(params: ResourceQuery) {
  return request({ url: '/dams/resources/', method: 'get', params })
}

/** 某一层目录。`prefix` 为空即介质根层；层级由后端按 rel_path 推，不存 parent */
export function getTree(media: number, prefix = '') {
  return request({ url: '/dams/resources/tree/', method: 'get', params: { media, prefix } })
}

export function decideResource(id: number, payload: DecidePayload) {
  return request({ url: `/dams/resources/${id}/decide/`, method: 'post', data: payload })
}

/** 手工登记一条 —— 「连清单都导不出来」的介质用这个兜底 */
export function createManualResource(payload: ManualResourcePayload) {
  return request({ url: '/dams/resources/manual/', method: 'post', data: payload })
}

export function purgeResource(id: number, payload?: { freed_mb?: number; note?: string }) {
  return request({ url: `/dams/resources/${id}/purge/`, method: 'post', data: payload ?? {} })
}

/** 删台账记录（不动磁盘文件，也不是判决）。`dryRun` 只报告会删哪些、哪些删不了 */
export function deleteResources(ids: number[], dryRun = false) {
  return request<DeleteReport>({
    url: '/dams/resources/delete/',
    method: 'post',
    data: { ids, dry_run: dryRun },
  })
}

// ─── 动作流水 ───
export function getActionList(params: { action?: string; media?: number; page?: number; page_size?: number }) {
  return request({ url: '/dams/actions/', method: 'get', params })
}

// ─── 导入对账（每次导入一条）───
export function getImportBatches(params: { media?: number; page?: number; page_size?: number }) {
  return request({ url: '/dams/import-batches/', method: 'get', params })
}

/** 单个批次的明细：只含「这次不再出现」的路径（新增的看台账树） */
export function getImportBatchDetail(id: number) {
  return request({ url: `/dams/import-batches/${id}/`, method: 'get' })
}

/**
 * 删掉一条导入记录（导错的那次整条撤掉）。
 *
 * 🔴 后端会**连带删掉这次导入写下的「已不在」动作流水**，返回实删条数。
 *    调用方必须先把 `action_count` 写进确认框 —— 「删一条记录」和
 *    「连带删掉几千条流水」不是一件事，不能只问一句「确定删除吗」。
 * ⚠️ 连带后果：那些动作是去重锚点，删掉之后下一条清单里仍然不存在的路径
 *    会被重新记一遍，并计入那一次的「不再出现」。这是基线重建，不是回归。
 */
export function deleteImportBatch(id: number) {
  return request<{ deleted: number; actions: number; detached_actions: number }>({
    url: `/dams/import-batches/${id}/`,
    method: 'delete',
  })
}

// ─── 查重 ───
export function checkDuplicate(keyword: string) {
  return request({ url: '/dams/check/', method: 'get', params: { q: keyword } })
}

/** 供组件推断类型用（不用它的值，只用它的形状做类型标注） */
export type { ImportReport, ScanGuide, TreePayload, OverviewPayload }
