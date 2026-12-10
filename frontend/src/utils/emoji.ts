/**
 * 聊天表情面板数据。
 *
 * 只放「面板里需要点选」的表情，用户系统键盘自带的 emoji 仍可直接输入。
 * 每组用空格分隔的字符串保存，运行时 split，避免维护几百行的数组字面量。
 *
 * 注意：这里的字符都是纯 Unicode emoji 文本，不依赖任何图片或字体文件，
 * 前后端都不需要额外资源；后端只做长度与空值校验，不会过滤 emoji。
 */

/** 面板分组：key 用于切换，label 是 tab 文案 */
export interface EmojiGroup {
  key: string
  label: string
  /** 该组的 emoji 列表 */
  emojis: string[]
}

const RAW_GROUPS: Array<{ key: string; label: string; raw: string }> = [
  {
    key: 'smile',
    label: '表情',
    raw:
      '😀 😃 😄 😁 😆 😅 🤣 😂 🙂 🙃 😉 😊 😇 🥰 😍 🤩 😘 😗 😚 😙 🥲 😋 ' +
      '😛 😜 🤪 😝 🤑 🤗 🤭 🤫 🤔 🤐 🤨 😐 😑 😶 😏 😒 🙄 😬 🤥 😌 😔 ' +
      '😪 🤤 😴 😷 🤒 🤕 🤢 🤮 🤧 🥵 🥶 🥴 😵 🤯 🤠 🥳 🥸 😎 🤓 🧐 😕 😟 ' +
      '🙁 ☹️ 😮 😯 😲 😳 🥺 😦 😧 😨 😰 😥 😢 😭 😱 😖 😣 😞 😓 😩 😫 ' +
      '🥱 😤 😡 😠 🤬 😈 👿 💀 ☠️ 💩 🤡 👹 👺 👻 👽 🤖'
  },
  {
    key: 'gesture',
    label: '手势',
    raw:
      '👍 👎 👌 🤌 🤏 ✌️ 🤞 🤟 🤘 🤙 👈 👉 👆 👇 ☝️ ✋ 🤚 🖐️ 🖖 👋 ' +
      '🤝 👏 🙌 👐 🤲 🙏 ✍️ 💅 🤳 💪 🦾 🦵 🦶 👂 👃 🧠 🫀 👀 👁️ 👅 ' +
      '👄 💋 🫂 🫶 🫡 🫣 🫢 🤌'
  },
  {
    key: 'symbol',
    label: '符号',
    raw:
      '❤️ 🧡 💛 💚 💙 💜 🖤 🤍 🤎 💔 ❣️ 💕 💞 💓 💗 💖 💘 💝 💟 ' +
      '✨ ⭐ 🌟 💫 🔥 💥 💢 💦 💨 💬 💭 💤 ✅ ❌ ❓ ❗ ❕ ❔ ⭕ ' +
      '🚫 ⚠️ ♻️ 🔔 🔕 🎵 🎶 💯 🔅 🔆 ⚡ ☔ ❄️ ☃️ 🌈 ☀️ 🌙 ⭐'
  },
  {
    key: 'animal',
    label: '动物',
    raw:
      '🐶 🐱 🐭 🐹 🐰 🦊 🐻 🐼 🐨 🐯 🦁 🐮 🐷 🐸 🐵 🙈 🙉 🙊 🐔 🐧 ' +
      '🐦 🐤 🦆 🦅 🦉 🦇 🐺 🐗 🐴 🦄 🐝 🐛 🦋 🐌 🐞 🐜 🐢 🐍 🦎 ' +
      '🐙 🦑 🦐 🦀 🐡 🐠 🐟 🐬 🐳 🐋 🦈 🐊 🐘 🦍 🦧 🐪 🦒 🦘 🐃 ' +
      '🐂 🐄 🐎 🐖 🐏 🐑 🦙 🐐 🦌 🐕 🐩 🦮 🐈 🐓 🦃 🦚 🦜 🦢 🦩 🐇'
  },
  {
    key: 'nature',
    label: '自然',
    raw:
      '🌵 🎄 🌲 🌳 🌴 🌱 🌿 ☘️ 🍀 🍁 🍂 🍃 🌺 🌸 🌼 🌻 🌷 🌹 🥀 ' +
      '🌞 🌝 🌚 🌛 🌜 🌙 🌎 🪐 ☁️ 🌤️ ⛅ 🌧️ ⛈️ 🌨️ 🌩️ 🌪️ 🌫️ 🌬️ ' +
      '🌊 💧 💦 ☔ ❄️ ⛄ 🏔️ 🏕️ 🏖️ 🏝️ 🌋 🏞️ 🌅 🌄 🌠 🌌'
  },
  {
    key: 'food',
    label: '美食',
    raw:
      '🍎 🍐 🍊 🍋 🍌 🍉 🍇 🍓 🫐 🍈 🍒 🍑 🥭 🍍 🥥 🥝 🍅 🍆 🥑 🥦 ' +
      '🥬 🥒 🌶️ 🌽 🥕 🧄 🧅 🥔 🍠 🥐 🥯 🍞 🥖 🧀 🥚 🍳 🧈 🥞 🧇 🥓 ' +
      '🍔 🍟 🍕 🌭 🥪 🌮 🌯 🥙 🧆 🥘 🍝 🍜 🍲 🍛 🍣 🍱 🥟 🦪 🍚 ' +
      '🍘 🍥 🥮 🥢 🍡 🍧 🍨 🍦 🥧 🧁 🍰 🎂 🍮 🍭 🍬 🍫 🍿 🍩 🍪 🌰 ' +
      '🥜 🍯 🥛 🍼 ☕ 🍵 🧃 🥤 🧋 🍶 🍺 🍻 🥂 🍷 🥃 🍸 🍹 🧉'
  },
  {
    key: 'activity',
    label: '活动',
    raw:
      '⚽ 🏀 🏈 ⚾ 🎾 🏐 🏉 🎱 🏓 🏸 🥅 🏒 🏑 🥍 🏏 🪃 🥊 🥋 🎽 🛹 ' +
      '🛼 🛷 ⛸️ 🥌 🎿 ⛷️ 🏂 🏋️ 🤼 🤸 ⛹️ 🤺 🤾 🏌️ 🏇 🧘 🏄 🏊 🤽 🚣 ' +
      '🧗 🚴 🚵 🏆 🥇 🥈 🥉 🏅 🎖️ 🎗️ 🎫 🎪 🤹 🎭 🎨 🎬 🎤 🎧 🎼 🎹 ' +
      '🥁 🎷 🎺 🎸 🪕 🎻 🎲 🎯 🎳 🎮 🎰 🧩 🎉 🎊 🎈 🎁 🎀 🪅 🪆'
  },
  {
    key: 'study',
    label: '学习',
    raw:
      '📚 📖 📝 ✏️ 🖊️ 🖋️ 💼 🎒 📱 💻 ⌨️ 🖥️ 🖨️ 🕹️ 💾 💿 📷 📹 ☎️ ' +
      '📞 📺 📻 🔍 🔎 💡 🔦 🏮 🧭 ⏰ ⏳ 📅 📌 📎 🔑 🔒 🔓 🛠️ ⚙️ 🧲 ' +
      '🧪 🧬 🔬 🔭 📐 📏 🧮 🗂️ 📁 📂 📊 📈 📉 📋 🗒️ 🖍️ 🧷 🧮 🎓 🧠 ✅ ' +
      '💯 🔥 ⏱️ 🏅 🏆 🙌 👍'
  }
]

/** 面板分组（不含「最近使用」，最近使用由页面按本地存储动态插入） */
export const EMOJI_GROUPS: EmojiGroup[] = RAW_GROUPS.map((g) => ({
  key: g.key,
  label: g.label,
  emojis: g.raw.split(' ').filter(Boolean)
}))

/** 最近使用的表情最多保留个数 */
export const RECENT_EMOJI_MAX = 16
/** 最近使用表情的本地存储键 */
export const RECENT_EMOJI_KEY = 'chat_recent_emojis'

/**
 * 把字符串切成「字素簇」：一个 emoji（含肤色、ZWJ 组合、变体选择符）算一个单位。
 * 优先用 Intl.Segmenter；小程序 JS 引擎不支持时退回 Array.from（组合表情会被拆开但不会报错）。
 */
export function splitGraphemes(text: string): string[] {
  const Seg = (Intl as unknown as { Segmenter?: new (locale: string, opts: { granularity: string }) => { segment: (s: string) => Iterable<{ segment: string }> } }).Segmenter
  if (Seg) {
    try {
      return Array.from(new Seg('zh', { granularity: 'grapheme' }).segment(text)).map((s) => s.segment)
    } catch (e) {
      /* 退回下面的兜底实现 */
    }
  }
  return Array.from(text)
}

/**
 * 是否「纯表情」文本：只含 emoji / 变体选择符 / 零宽连接符 / 空白。
 *
 * 用 new RegExp 动态构造而不是正则字面量：部分小程序 JS 引擎不认 \p{...} 写法，
 * 写成字面量会在解析阶段直接抛语法错误、把整个页面带崩；动态构造失败时降级为
 * 「码点区间」近似判断，最差只是不放大显示，不影响发送。
 */
function buildEmojiOnlyRe(): RegExp {
  try {
    return new RegExp(
      '^(?:\\p{Extended_Pictographic}|\\p{Emoji_Modifier}|\\p{Regional_Indicator}|[\\uFE0F\\u200D\\u20E3\\s])+$',
      'u'
    )
  } catch (e) {
    // 降级：常见 emoji 码点区间（表情、手势、符号、动物、食物、物件）+ 组合符
    return /^(?:[\u2190-\u21FF\u2300-\u27BF\u2B00-\u2BFF\u{1F000}-\u{1FAFF}\uFE0F\u200D\u20E3\s])+$/u
  }
}

const EMOJI_ONLY_RE = buildEmojiOnlyRe()

/**
 * 是否整条消息只有少量表情（用于放大展示，微信/抖音同类做法）。
 * 超过 3 个就按普通文本气泡显示，避免一长串大表情刷屏。
 */
export function isBigEmoji(text: string | null | undefined): boolean {
  const t = (text || '').trim()
  if (!t) return false
  if (t.length > 40) return false
  if (!EMOJI_ONLY_RE.test(t)) return false
  return splitGraphemes(t).length <= 3
}
