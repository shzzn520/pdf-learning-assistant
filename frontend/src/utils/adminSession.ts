/**
 * 管理员会话：只在内存中保存 X-Admin-Key，供后台各页面共享。
 *
 * 设计约束
 * --------
 * * 不写 localStorage / Storage，刷新或关闭页面即失效，避免密钥落盘。
 * * 放在模块级变量而非页面参数，避免密钥进入路由 URL（会被历史记录与截图留存）。
 * * 详细的子页面（文档/题目详情）若发现密钥为空，应引导回全站后台重新验证。
 */

let adminKey = ''

/** 设置密钥（验证通过后调用）。 */
export function setAdminKey(value: string): void {
  adminKey = (value || '').trim()
}

/** 读取密钥；空串表示尚未验证或已退出。 */
export function getAdminKey(): string {
  return adminKey
}

/** 清空密钥（退出登录时调用）。 */
export function clearAdminKey(): void {
  adminKey = ''
}

/** 是否已持有密钥（子页面进入前的守卫）。 */
export function hasAdminKey(): boolean {
  return !!adminKey
}
