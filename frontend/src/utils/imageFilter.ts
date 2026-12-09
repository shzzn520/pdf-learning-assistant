/**
 * 图片上传前置过滤：拦截文件名中明显低俗色情或与学习无关的图片。
 * 真正的内容识别在后端视觉审核完成，前端这一层只做无需网络的快速拦截。
 */
export const IMAGE_BLOCK_MESSAGE = '请上传学习有关的图片或知识'

const BLOCKED_NAME = /色情|淫秽|裸照|裸体|成人|性爱|自拍|头像|表情包|壁纸|风景|宠物|性感|porn|nude|sex|xxx|selfie|meme/i

/** 文件名是否明显不符合学习资料规范。 */
export function isBlockedImageName(name: string): boolean {
  return BLOCKED_NAME.test(name || '')
}
