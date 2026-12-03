/**
 * 自动探测本机局域网 IPv4 并写入 .env.local，然后以该地址构建微信小程序产物。
 *
 * 解决的问题：DHCP 自动分配的 IP 会随网络环境变化（换 WiFi / 手机热点），
 * 手工改 .env.local 容易忘、容易写错。本脚本每次构建前实时探测，保证地址最新。
 *
 * 用法：npm run build:lan
 * 优先级：有默认路由的接口 > WLAN > 以太网，排除回环/虚拟网卡（VMware 等）。
 */
import { execSync, spawnSync } from 'node:child_process'
import { readFileSync, writeFileSync, existsSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import path from 'node:path'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')

/** 通过 PowerShell 取「有默认路由的活动 IPv4」，这是最可靠的真实出口地址。 */
function detectActiveLanIp() {
  const out = execSync(
    'powershell -NoProfile -Command ' +
      '"(Get-NetRoute -DestinationPrefix \'0.0.0.0/0\' | ' +
      'Sort-Object RouteMetric | Select-Object -First 1).InterfaceIndex | ' +
      'ForEach-Object { (Get-NetIPAddress -InterfaceIndex $_ -AddressFamily IPv4).IPAddress }"',
    { encoding: 'utf8' }
  ).trim()
  return out.split(/\r?\n/).map(s => s.trim()).find(s => /^\d+\.\d+\.\d+\.\d+$/.test(s)) || ''
}

const ip = detectActiveLanIp()
if (!ip) {
  console.error('未探测到局域网 IPv4，请检查网络连接是否启用。')
  process.exit(1)
}

// 写入 .env.local（已被 .gitignore 忽略），保留文件中可能存在的其他配置项
const envFile = path.join(root, '.env.local')
let lines = []
if (existsSync(envFile)) {
  lines = readFileSync(envFile, 'utf8').split(/\r?\n/).filter(l => l && !l.startsWith('VITE_API_BASE='))
}
lines.push(`VITE_API_BASE=http://${ip}:8000/api/v1`)
writeFileSync(envFile, lines.join('\n') + '\n')
console.log(`[build:lan] 探测到局域网 IP ${ip}，已写入 .env.local`)

// 串行执行正式构建
const res = spawnSync('npm', ['run', 'build:mp-weixin'], { stdio: 'inherit', shell: true })
process.exit(res.status ?? 1)
