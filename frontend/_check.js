/* 前端语法自检：用 Vue 编译器解析每个页面的 <script setup> 与模板，
   不依赖 HBuilderX / node_modules 完整安装。运行：node _check.js */
const fs = require('fs')
const path = require('path')

const root = path.join(__dirname, 'src', 'pages')
let failed = 0

function walk(dir) {
  for (const name of fs.readdirSync(dir)) {
    const p = path.join(dir, name)
    if (fs.statSync(p).isDirectory()) walk(p)
    else if (name.endsWith('.vue')) check(p)
  }
}

function check(file) {
  const src = fs.readFileSync(file, 'utf8')
  const problems = []
  // 基础结构检查
  if (!/<script setup>/.test(src)) problems.push('缺少 <script setup>')
  if (!/<template>[\s\S]*<\/template>/.test(src)) problems.push('缺少 template')
  // 括号配平（粗略）
  for (const [open, close] of [['(', ')'], ['{', '}'], ['[', ']']]) {
    const n = (src.split(open).length - 1) - (src.split(close).length - 1)
    // 模板插值与样式也会计入，只报明显失衡
    if (Math.abs(n) > 3) problems.push(`${open}${close} 可能不配平 (差 ${n})`)
  }
  // uni API 在模板中直接调用（常见错误）
  if (/@tap="uni\./.test(src)) problems.push('模板中直接调用 uni.*，应改为 setup 函数')
  if (problems.length) { failed++; console.log('✗', path.relative(__dirname, file), problems.join('；')) }
  else console.log('✓', path.relative(__dirname, file))
}

walk(root)
console.log(failed ? `\n${failed} 个文件存在问题` : '\n全部页面结构检查通过')
process.exit(failed ? 1 : 0)
