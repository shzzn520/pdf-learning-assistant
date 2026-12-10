/**
 * 登录守卫：tabBar 页首屏判断登录态，未登录直接回登录页并带上回跳地址。
 *
 * 为什么只放在 tabBar 页：
 * 二级页面（详情 / 练习 / 统计等）已经有 request.ts 的 401 统一兜底，
 * 在 30 个页面里重复写 restore + isLogin 只会产生 30 份可能写错的副本。
 * tabBar 页是冷启动和切 tab 时的第一屏，值得显式挡一下，
 * 否则会先渲染一屏「0 次练习」的空数据再跳走。
 */
import { useUserStore } from '../stores/user'
import { currentPath, LOGIN_PAGE } from './nav'

/** 跳转进行中标记：onLoad 与数据加载可能同时判定未登录，只跳一次 */
let redirecting = false

/**
 * 校验登录态。
 * @returns true 表示已登录可以继续渲染；false 时已经发起跳转，调用方应立即 return。
 */
export function ensureLogin(): boolean {
  const user = useUserStore()
  user.restore()
  if (user.isLogin) return true

  if (redirecting) return false
  redirecting = true

  const path = currentPath()
  const suffix = path && path.indexOf(LOGIN_PAGE) !== 0
    ? `?redirect=${encodeURIComponent(path)}`
    : ''

  // 延到下一个事件循环再跳：在 onLoad 里直接 reLaunch，部分小程序基础库会报
  // 「页面尚未完成初始化」，表单页表现为白屏。延迟一帧既避开该限制，
  // 也不会让用户看到内容（数据加载已被本函数拦下）。
  setTimeout(() => {
    redirecting = false
    uni.reLaunch({ url: `${LOGIN_PAGE}${suffix}` })
  }, 0)

  return false
}
