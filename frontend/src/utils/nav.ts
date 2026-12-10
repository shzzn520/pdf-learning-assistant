/**
 * 页面来源追踪与返回工具。
 *
 * 统计详情、辅导等二级页面通过 navigateWithSource 进入，把当前路由写入 from 参数；
 * 返回时优先回到来源页面（tabBar 用 switchTab，普通页用 navigateBack），
 * 避免所有「返回」按钮都统一跳回首页。
 */

/** tabBar 页面：这些页面必须用 switchTab 跳转，navigateTo 无效。 */
const TAB_PAGES = [
  'pages/index/index',
  'pages/review/index',
  'pages/mistakes/index',
  'pages/profile/index'
]

/** 登录页路由：守卫、请求层、登录页自身共用，避免多处硬编码拼错。 */
export const LOGIN_PAGE = '/pages/login/index'

interface PageInstance {
  route?: string
  /** 小程序端：页面 query 会被解析到这里 */
  options?: Record<string, string>
  /** H5 端：完整路径（含 query），比手工拼 query 更可靠 */
  $page?: { fullPath?: string }
}

function pages(): PageInstance[] {
  // #ifdef H5 || MP-WEIXIN
  if (typeof getCurrentPages === 'function') return getCurrentPages() as PageInstance[]
  // #endif
  return []
}

/** 当前页面路由（不含前导斜杠），取不到时返回空串。 */
export function currentRoute(): string {
  const list = pages()
  const last = list[list.length - 1]
  return (last && last.route) || ''
}

/**
 * 当前页面完整路径（含 query），用于登录失效后「回到原来那一页」。
 * 取不到时回退为空串，调用方按首页处理。
 */
export function currentPath(): string {
  const list = pages()
  const last = list[list.length - 1]
  if (!last) return ''
  if (last.$page && last.$page.fullPath) return last.$page.fullPath
  const route = last.route ? `/${last.route}` : ''
  const options = last.options || {}
  const query = Object.keys(options)
    .map((key) => `${encodeURIComponent(key)}=${encodeURIComponent(options[key])}`)
    .join('&')
  return route ? `${route}${query ? `?${query}` : ''}` : ''
}

/** 是否为 tabBar 页面：这些页面只能用 switchTab / reLaunch 进入。 */
export function isTabPage(route: string): boolean {
  return TAB_PAGES.indexOf(route.replace(/^\//, '').split('?')[0]) >= 0
}

/**
 * 携带来源页跳转二级页面。
 * @param url 目标地址，可自带 query，如 '/pages/stats/answers'
 * @param extra 额外 query 参数
 */
export function navigateWithSource(url: string, extra: Record<string, string> = {}): void {
  const params = [`from=${encodeURIComponent(currentRoute())}`]
  Object.keys(extra).forEach((key) => {
    params.push(`${encodeURIComponent(key)}=${encodeURIComponent(extra[key])}`)
  })
  const separator = url.indexOf('?') >= 0 ? '&' : '?'
  uni.navigateTo({ url: `${url}${separator}${params.join('&')}` })
}

/**
 * 返回来源页面。
 * @param from navigateWithSource 写入的来源路由（原始或 encodeURIComponent 均可）
 * @param fallbackSource 来源缺失时兜底切换的 tabBar 页
 */
export function goBackFrom(from?: string, fallbackSource = 'pages/index/index'): void {
  const list = pages()
  const source = from ? decodeURIComponent(from) : ''
  const current = currentRoute()

  if (source && source !== current) {
    if (TAB_PAGES.indexOf(source) >= 0) {
      uni.switchTab({ url: `/${source}` })
      return
    }
    // 普通页仍在页面栈中时，精确回退到该页，避免多退一层
    let targetIndex = -1
    for (let i = 0; i < list.length; i++) {
      if (list[i].route === source) {
        targetIndex = i
        break
      }
    }
    if (targetIndex >= 0 && list.length - 1 - targetIndex > 0) {
      uni.navigateBack({ delta: list.length - 1 - targetIndex })
      return
    }
  }

  // 来源不可用：有上级页面就正常回退，否则回兜底 tabBar 页
  if (list.length > 1) uni.navigateBack()
  else uni.switchTab({ url: `/${fallbackSource}` })
}
