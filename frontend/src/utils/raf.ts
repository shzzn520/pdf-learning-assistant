/**
 * 帧调度适配层。
 *
 * 小程序逻辑层（AppService / JSCore）**没有** requestAnimationFrame，
 * 只有 H5 与 Canvas 2D 上下文里才有。直接在组件里调用会在真机与
 * 模拟器上报 `requestAnimationFrame is not a function`（v4 动效曾踩此坑）。
 *
 * 这里做一层兼容：有 rAF 就用原生（H5 走浏览器合成线程，最平滑）；
 * 没有则退化为 setTimeout(16ms)，约等于 60fps 的近似帧率。
 * typeof 判断对未声明的全局变量是安全的，不会抛 ReferenceError。
 */

type FrameCallback = (time: number) => void

const hasRaf = typeof requestAnimationFrame === 'function'
const hasCaf = typeof cancelAnimationFrame === 'function'

/**
 * 小程序端单帧间隔（ms）。
 * 数字滚动 2.4s 时若按 16ms 跑约 150 次 setData，多卡同时滚动会挤占逻辑层；
 * 数字变化本来就是离散的，30fps（33ms）在视觉上已足够平滑，且 setData 次数减半。
 */
const FALLBACK_INTERVAL = 33

export function raf(cb: FrameCallback): number {
  if (hasRaf) return requestAnimationFrame(cb)
  return setTimeout(() => cb(Date.now()), FALLBACK_INTERVAL) as unknown as number
}

export function caf(id: number | null | undefined): void {
  if (id == null) return
  if (hasCaf) cancelAnimationFrame(id)
  else clearTimeout(id as unknown as ReturnType<typeof setTimeout>)
}
