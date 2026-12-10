/**
 * 全站后台「视图上下文」：记住管理员当前所在的域 / 实体 / 筛选 / 页码。
 *
 * 用途
 * ----
 * * 从文档、题目详情返回列表时，能回到原来的那个 Tab、关键词与页码，
 *   而不是每次都弹回默认的「用户」列表；
 * * H5 刷新或小程序冷启动进入后台时，恢复上一次的工作位置。
 *
 * 与 adminSession 相同的约束：只放内存，不写 Storage，避免后台上下文落盘。
 */

export interface AdminViewState {
  domain: string
  entity: string
  keyword: string
  today: boolean
  correct: string
  /** 互动审核：时间范围 today / 7d / 30d */
  range: string
  /** 互动审核：消息审核状态 normal / flagged / hidden */
  status: string
  userId: string
  conversationId: string
  page: number
}

let viewState: AdminViewState | null = null

export function saveAdminViewState(next: AdminViewState): void {
  viewState = { ...next }
}

export function loadAdminViewState(): AdminViewState | null {
  return viewState ? { ...viewState } : null
}

export function clearAdminViewState(): void {
  viewState = null
}
