/** 生活资料库 —— 类型。

 *  🔴 `kind` 的取值与 label **不在这里写死**：后端 `constants.KIND_CHOICES`
 *     是唯一真源，经 `/api/lifeinfo/meta/` 下发 `kind_options`（下拉里有、模型不认的老坑）。
 *     这里的联合类型只是 TS 编译期的形状约束，不是第二份 label。
 */

export type LifeInfoKind = 'account' | 'contact' | 'address' | 'document' | 'other'

export interface LifeInfoItem {
  item_id: number
  title: string
  kind: LifeInfoKind
  kind_display: string
  /** 内容正文 —— 展示态必须经 usePrivacyMask().maskFreeText() 脱敏后渲染 */
  value: string
  note: string
  tags: string
  created_at: string
  updated_at: string
}

export interface LifeInfoListParams {
  kind?: LifeInfoKind
  search?: string
}

export interface KindOption {
  value: LifeInfoKind
  label: string
}

export interface LifeInfoMeta {
  kind_options: KindOption[]
}

/** 表单初值 —— 新建时用它，编辑时逐字段覆盖。 */
export function emptyLifeInfoForm() {
  return {
    title: '',
    kind: 'other' as LifeInfoKind,
    value: '',
    note: '',
    tags: '',
  }
}

export type LifeInfoFormState = ReturnType<typeof emptyLifeInfoForm>
