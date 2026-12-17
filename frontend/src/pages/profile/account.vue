<!-- 账号设置：自助更换头像与修改密码。 -->
<script setup lang="ts">
import { ref, computed } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import { authApi } from '../../api'
import { useUserStore } from '../../stores/user'
import FadeIn from '../../components/animate/FadeIn.vue'

const user = useUserStore()

/** 每次进入都以服务端资料为准，避免本地缓存显示旧头像。 */
onShow(() => {
  if (!user.isLogin) return
  authApi.me().then((fresh) => {
    if (fresh && fresh.user) {
      user.setAvatar(fresh.user.avatar_url || '')
      user.setNickname(fresh.user.nickname || '')
      // 草稿仅在用户未编辑时同步，避免覆盖正在输入的内容
      if (!nicknameDraft.value) nicknameDraft.value = fresh.user.nickname || ''
    }
  }).catch(() => { /* 失败时沿用缓存 */ })
})

const uploading = ref(false)
const changing = ref(false)
const renaming = ref(false)
const nicknameDraft = ref('')
const oldPassword = ref('')
const newPassword = ref('')
const confirmPassword = ref('')

/** 改密按钮禁用条件：三项都填且两次新密码一致。 */
const canSubmit = computed(() =>
  !!oldPassword.value && newPassword.value.length >= 6 && newPassword.value === confirmPassword.value
)

/** 共用的上传流程：拿到 File（H5）或临时路径（小程序）后交给统一请求层。 */
async function doUpload(filePath: string, nativeFile?: File): Promise<void> {
  if (uploading.value) return
  uploading.value = true
  try {
    const result = await authApi.uploadAvatar(filePath, nativeFile)
    user.setAvatar(result.avatar_url)
    uni.showToast({ title: '头像已更新', icon: 'success' })
  } catch (e) {
    /* 上传走的是 upload() 而非 request()，请求层不会自动弹提示，这里必须把失败原因告诉用户 */
    const message = (e && (e as Error).message) || '头像上传失败，请重试'
    uni.showToast({ title: message, icon: 'none', duration: 2500 })
  } finally {
    uploading.value = false
  }
}

/**
 * 小程序端上传前先压缩：真机/开发者工具的 chooseImage 的 compressed 选项并不可靠，
 * 原图（尤其照片、截图）经常超过 2MB 被后端 413 拒绝；压缩失败则回退原图。
 */
function compressBeforeUpload(path: string): Promise<string> {
  return new Promise((resolve) => {
    // #ifndef H5
    uni.compressImage({
      src: path,
      quality: 80,
      success: (res) => resolve(res.tempFilePath || path),
      fail: () => resolve(path)
    })
    // #endif
    // #ifdef H5
    resolve(path)
    // #endif
  })
}

function chooseAvatar(): void {
  // #ifdef H5
  // H5 走原生 input：uni.chooseImage 返回 blob URL，会丢失文件名与扩展名
  const input = document.createElement('input')
  input.type = 'file'
  input.accept = 'image/jpeg,image/png,image/gif,image/webp'
  input.onchange = () => {
    const file = input.files && input.files[0]
    if (file) void doUpload('', file)
  }
  input.click()
  // #endif
  // #ifndef H5
  uni.chooseImage({
    count: 1,
    sizeType: ['compressed'],
    sourceType: ['album', 'camera'],
    success: (res) => {
      const path = res.tempFilePaths && res.tempFilePaths[0]
      if (!path) return
      void compressBeforeUpload(path).then((ready) => doUpload(ready))
    }
  })
  // #endif
}

/** 修改昵称：昵称是本地账号的登录标识，改后旧昵称不能登录。 */
async function updateNickname(): Promise<void> {
  const next = (nicknameDraft.value || '').trim()
  if (!next || next.length > 32 || renaming.value) return
  if (next === user.nickname) {
    uni.showToast({ title: '昵称未变化', icon: 'none' })
    return
  }
  renaming.value = true
  try {
    const result = await authApi.updateNickname(next)
    if (result && result.user) {
      user.setNickname(result.user.nickname)
      nicknameDraft.value = result.user.nickname
    }
    uni.showToast({ title: '昵称已更新', icon: 'success' })
  } catch (e) {
    /* 请求层已统一提示（含重名 409） */
  } finally {
    renaming.value = false
  }
}

async function changePassword(): Promise<void> {
  if (!canSubmit.value || changing.value) return
  if (newPassword.value !== confirmPassword.value) {
    uni.showToast({ title: '两次输入的新密码不一致', icon: 'none' })
    return
  }
  changing.value = true
  try {
    await authApi.changePassword(oldPassword.value, newPassword.value)
    oldPassword.value = ''
    newPassword.value = ''
    confirmPassword.value = ''
    uni.showToast({ title: '密码已修改', icon: 'success' })
  } catch (e) {
    /* 请求层已提示 */
  } finally {
    changing.value = false
  }
}
</script>

<template>
  <view class="page stack">
    <!-- 头像 -->
    <FadeIn>
      <view class="section-head"><text class="section-title">我的头像</text></view>
      <view class="card avatar-card">
        <image v-if="user.avatarSrc" class="avatar-preview" :src="user.avatarSrc" mode="aspectFill" />
        <view v-else class="avatar-preview avatar-fallback">{{ user.initial }}</view>
        <view class="avatar-meta">
          <view class="avatar-name">{{ user.nickname || '同学' }}</view>
          <view class="avatar-sub">支持 JPG / PNG / GIF / WebP，最大 5MB</view>
        </view>
        <view class="btn btn-outline btn-sm" @tap="chooseAvatar">{{ uploading ? '上传中…' : '更换头像' }}</view>
      </view>
    </FadeIn>

    <!-- 修改昵称 -->
    <FadeIn :trigger="1" :delay="80">
      <view class="section-head"><text class="section-title">修改昵称</text></view>
      <view class="card form-card">
        <view class="field">
          <text class="field-label">当前昵称</text>
          <text class="field-static">{{ user.nickname || '同学' }}</text>
        </view>
        <view class="field">
          <text class="field-label">新昵称</text>
          <input v-model="nicknameDraft" class="field-input" type="text" maxlength="32"
                 placeholder="1-32 个字符" placeholder-class="ph" />
        </view>
        <view class="form-warn">昵称同时是登录账号。修改后，旧昵称将无法登录，请用新昵称登录。</view>
        <button class="btn btn-primary btn-block" :disabled="!nicknameDraft || renaming || nicknameDraft === user.nickname" @tap="updateNickname">
          {{ renaming ? '提交中…' : '确认修改' }}
        </button>
      </view>
    </FadeIn>

    <!-- 修改密码 -->
    <FadeIn :trigger="2" :delay="120">
      <view class="section-head"><text class="section-title">修改密码</text></view>
      <view class="card form-card">
        <view class="field">
          <text class="field-label">当前密码</text>
          <input v-model="oldPassword" class="field-input" type="text" :password="true"
                 placeholder="请输入当前密码" placeholder-class="ph" />
        </view>
        <view class="field">
          <text class="field-label">新密码</text>
          <input v-model="newPassword" class="field-input" type="text" :password="true"
                 placeholder="至少 6 位" placeholder-class="ph" />
        </view>
        <view class="field">
          <text class="field-label">确认新密码</text>
          <input v-model="confirmPassword" class="field-input" type="text" :password="true"
                 placeholder="再输入一次新密码" placeholder-class="ph" />
        </view>
        <view v-if="newPassword && newPassword !== confirmPassword" class="form-hint">
          两次输入的新密码不一致
        </view>
        <button class="btn btn-primary btn-block" :disabled="!canSubmit || changing" @tap="changePassword">
          {{ changing ? '提交中…' : '确认修改' }}
        </button>
        <view class="form-note">修改成功后当前登录保持有效；下次登录须使用新密码。</view>
      </view>
    </FadeIn>
  </view>
</template>

<style scoped lang="scss">
.avatar-card {
  display: flex; align-items: center; gap: 20rpx; padding: 28rpx;
}
.avatar-preview {
  width: 112rpx; height: 112rpx; border-radius: $radius-pill; flex-shrink: 0;
  background: $primary-light;
}
.avatar-fallback {
  display: flex; align-items: center; justify-content: center;
  background: linear-gradient(135deg, $primary, $primary-strong);
  color: $text-inverse; font-size: $fs-h1; font-weight: 700;
}
.avatar-meta { flex: 1; min-width: 0; }
.avatar-name { font-size: 30rpx; font-weight: 700; color: $text-main; }
.avatar-sub { margin-top: 8rpx; font-size: 22rpx; color: $text-muted; }

.form-card { padding: 12rpx 28rpx 28rpx; }
/* 横向布局：uni-input 在 H5 的高度由框架内部样式控制，纵向堆叠会挤压标签，
   改为「标签固定宽 + 输入框占余宽」，布局稳定且与端无关 */
.field {
  display: flex; align-items: center; gap: 20rpx;
  min-height: 96rpx; padding: 12rpx 0; border-bottom: 1rpx solid $border-light;
}
.field-label {
  flex-shrink: 0; width: 168rpx; font-size: 25rpx;
  color: $text-secondary;
}
.field-input {
  flex: 1; min-width: 0; font-size: 28rpx; color: $text-main;
}
.ph { color: $text-faint; }
.field-static { flex: 1; min-width: 0; font-size: 28rpx; color: $text-secondary; }
.form-warn {
  margin-top: 16rpx; padding: 16rpx 20rpx;
  border-radius: 12rpx; background: $warning-light;
  font-size: 22rpx; color: #92400e; line-height: 1.6;
}
.form-hint { margin-top: 16rpx; font-size: 22rpx; color: $danger; }
.form-note { margin-top: 18rpx; font-size: 21rpx; color: $text-muted; line-height: 1.6; }
</style>
