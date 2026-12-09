/** 返回指定的小程序页面；没有有效来源或跳转失败时退回页面栈。 */
export function goBackFrom(from: string): void {
  const destination = (from || '').trim()
  const fallback = (): void => {
    uni.navigateBack({
      delta: 1,
      fail: () => uni.switchTab({ url: '/pages/index/index' })
    })
  }

  if (!destination.startsWith('/pages/')) {
    fallback()
    return
  }

  uni.redirectTo({ url: destination, fail: fallback })
}
