/** 数字资产 —— 组件共用的类型与格式化。
 *
 * 体积格式化只这一份：三个页面各写一套，迟早出现「同一块盘在概览是 1.2 TB、
 * 在树视图是 1200 GB」。
 */

import type { Verdict } from '../types/damsTypes'

/** 判决弹窗需要的最小字段。树行和扁平列表都能喂进来，不用两套弹窗 */
export interface DecideTarget {
  id: number
  rel_path: string
  size_mb: number | null
  verdict: Verdict
  title_key?: string
  review_on?: string | null
  verdict_reason?: string
  media_name?: string
}

/** `null` 是「不知道」，显示 `—`；`0` 是真的 0。不合并 */
export function formatMb(mb: number | null | undefined): string {
  if (mb === null || mb === undefined) return '—'
  if (mb >= 1024 * 1024) return `${(mb / 1024 / 1024).toFixed(2)} TB`
  if (mb >= 1024) return `${(mb / 1024).toFixed(1)} GB`
  return `${mb.toFixed(0)} MB`
}

export function formatGb(gb: number | null | undefined): string {
  if (gb === null || gb === undefined) return '—'
  if (gb >= 1024) return `${(gb / 1024).toFixed(1)} TB`
  return `${gb.toFixed(0)} GB`
}

/** 文件数 —— 唯一实现。
 *  🔴 `null` 是「清单没带文件数、算不出」，显示 `—`；0 就显示 0（确实没有）。
 *     写成 `value || 0` 会把「不知道」说成「一个文件都没变」。 */
export function formatFiles(value: number | null | undefined): string {
  if (value === null || value === undefined) return '—'
  return value.toLocaleString('zh-CN')
}

/** 净变化：带符号，0 不带号（`+0` 会被读成「增加了 0」，像有变化） */
export function formatSignedFiles(value: number | null | undefined): string {
  if (value === null || value === undefined) return '—'
  if (value === 0) return '0'
  const abs = Math.abs(value).toLocaleString('zh-CN')
  return value > 0 ? `+${abs}` : `−${abs}`
}

/** 复制到剪贴板 —— 唯一实现。
 *
 * 🔴 必须带兜底：`navigator.clipboard` 只在**安全上下文**（https 或 localhost）可用。
 *    本项目经常用 `http://192.168.1.x:5173` 在局域网里打开，那里 clipboard 是 undefined，
 *    只走现代 API 会「点一下没反应」。
 */
export async function copyText(text: string): Promise<boolean> {
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text)
      return true
    }
  } catch {
    // 落到下面的兜底，不往上抛
  }
  try {
    const el = document.createElement('textarea')
    el.value = text
    el.style.position = 'fixed'
    el.style.top = '-1000px'
    el.style.opacity = '0'
    document.body.appendChild(el)
    el.select()
    const ok = document.execCommand('copy')
    document.body.removeChild(el)
    return ok
  } catch {
    return false
  }
}
