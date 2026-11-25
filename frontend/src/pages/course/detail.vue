<script setup>
import { ref } from 'vue'
import { onLoad } from '@dcloudio/uni-app'
import { courseApi, documentApi } from '../../api'

const courseId = ref(null)
const course = ref({ name: '', description: '', documents: [] })
const editing = ref(false)
const editName = ref('')
const editDesc = ref('')

onLoad((options) => {
  courseId.value = options.id
  load()
})

async function load() {
  try {
    course.value = await courseApi.detail(courseId.value)
  } catch (e) { /* 已提示 */ }
}

function startEdit() {
  editName.value = course.value.name
  editDesc.value = course.value.description || ''
  editing.value = true
}

async function saveEdit() {
  if (!editName.value.trim()) return
  try {
    await courseApi.update(courseId.value, { name: editName.value.trim(), description: editDesc.value })
    editing.value = false
    uni.showToast({ title: '已保存', icon: 'success' })
    load()
  } catch (e) { /* 已提示 */ }
}

// 共用上传流程：source 在小程序端为本地路径，H5 端为 File 对象
async function doUpload(source) {
  uni.showLoading({ title: '上传并解析中...' })
  try {
    const data = await documentApi.upload(courseId.value, source)
    uni.hideLoading()
    if (data.status === 'parsed') {
      uni.showToast({ title: '解析成功', icon: 'success' })
    } else if (data.status === 'failed') {
      uni.showToast({ title: '解析失败，请查看文档状态', icon: 'none' })
    }
    load()
  } catch (e) {
    uni.hideLoading()
  }
}

function choosePdf() {
  // #ifdef MP-WEIXIN
  uni.chooseMessageFile({
    count: 1,
    type: 'file',
    extension: ['pdf'],
    success: (res) => doUpload(res.tempFiles[0].path)
  })
  // #endif
  // #ifdef H5
  // H5 浏览器无 chooseMessageFile，用原生 file input
  fileInput.value && fileInput.value.click()
  // #endif
}

// #ifdef H5
const fileInput = ref(null)
function onFileChange(e) {
  const file = e.target.files && e.target.files[0]
  if (file) doUpload(file)
  e.target.value = '' // 允许重复选同一文件
}
// #endif

function goDocument(id) { uni.navigateTo({ url: `/pages/document/detail?id=${id}` }) }

function removeDocument(d) {
  uni.showModal({
    title: '确认删除',
    content: `删除「${d.filename}」将同时删除其知识点、题目和答题记录，且不可恢复。`,
    success: async (r) => {
      if (!r.confirm) return
      try {
        await documentApi.remove(d.id)
        uni.showToast({ title: '已删除', icon: 'success' })
        load()
      } catch (e) { /* 已提示 */ }
    }
  })
}

const statusText = { uploaded: '已上传', parsing: '解析中', parsed: '解析成功', failed: '解析失败' }
const statusClass = {
  uploaded: 'badge-neutral',
  parsing: 'badge-warning',
  parsed: 'badge-success',
  failed: 'badge-danger'
}
</script>

<template>
  <view class="page stack">
    <!-- #ifdef H5 -->
    <input ref="fileInput" type="file" accept="application/pdf,.pdf" style="display:none" @change="onFileChange" />
    <!-- #endif -->
    <!-- 课程头部 -->
    <view class="course-hero">
      <view class="course-cover">
        <wd-icon name="books" size="44rpx" color="#ffffff" />
      </view>
      <view class="flex-1">
        <view class="t-h2 ellipsis">{{ course.name }}</view>
        <view class="t-small course-desc">{{ course.description || '暂无简介' }}</view>
      </view>
      <view class="edit-btn" @tap="startEdit">
        <wd-icon name="edit" size="30rpx" color="#0f766e" />
      </view>
    </view>

    <!-- 编辑课程 -->
    <view v-if="editing" class="card">
      <view class="section-title" style="margin-bottom: 20rpx">修改课程</view>
      <wd-input v-model="editName" label="名称" placeholder="课程名称" clearable />
      <wd-input v-model="editDesc" label="简介" placeholder="课程简介（选填）" clearable />
      <view class="row" style="gap: 16rpx; margin-top: 28rpx">
        <button class="btn btn-primary flex-1" @tap="saveEdit">保存</button>
        <button class="btn btn-ghost flex-1" @tap="editing = false">取消</button>
      </view>
    </view>

    <!-- 文档列表 -->
    <view class="card-flat">
      <view class="section-head" style="padding-top: 20rpx">
        <text class="section-title">文档（{{ course.documents?.length || 0 }}）</text>
        <view class="upload-btn" @tap="choosePdf">
          <wd-icon name="cloud-upload" size="30rpx" color="#0f766e" />
          <text>上传 PDF</text>
        </view>
      </view>

      <view v-for="d in course.documents" :key="d.id" class="list-item">
        <view class="icon-box icon-box-muted" @tap="goDocument(d.id)">
          <wd-icon name="file-pdf" size="34rpx" color="#64748b" />
        </view>
        <view class="li-main" @tap="goDocument(d.id)">
          <view class="row" style="gap: 12rpx">
            <text class="t-title ellipsis flex-1">{{ d.filename }}</text>
            <text class="badge" :class="statusClass[d.status]">{{ statusText[d.status] || d.status }}</text>
          </view>
          <view class="t-caption t-muted" style="margin-top: 6rpx">
            {{ d.page_count || 0 }} 页 · {{ (d.file_size / 1024).toFixed(0) }} KB
          </view>
          <view v-if="d.status === 'failed'" class="t-caption t-danger" style="margin-top: 4rpx">
            {{ d.error_message }}
          </view>
        </view>
        <view class="del-btn" @tap="removeDocument(d)">
          <wd-icon name="delete" size="32rpx" color="#dc2626" />
        </view>
      </view>

      <view v-if="!course.documents?.length" class="empty">
        <wd-icon name="file-add" size="72rpx" color="#c3d2d1" />
        <text>还没有文档，点击右上角上传 PDF</text>
      </view>
    </view>
  </view>
</template>

<style scoped lang="scss">
.course-hero {
  display: flex;
  align-items: center;
  gap: 24rpx;
  background: $bg-card;
  border: 1rpx solid $border-light;
  border-radius: $radius-lg;
  padding: 28rpx;
  box-shadow: $shadow-card;
}
.course-cover {
  width: 96rpx;
  height: 96rpx;
  border-radius: $radius-md;
  background: linear-gradient(135deg, $primary 0%, $primary-strong 100%);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.course-desc { color: $text-muted; margin-top: 6rpx; }
.edit-btn {
  width: 64rpx;
  height: 64rpx;
  border-radius: $radius-pill;
  background: $primary-light;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.upload-btn {
  display: flex;
  align-items: center;
  gap: 6rpx;
  height: 64rpx;
  padding: 0 22rpx;
  border-radius: $radius-pill;
  background: $primary-light;
  color: $primary;
  font-size: $fs-small;
  font-weight: 600;
}
.del-btn {
  width: 64rpx;
  height: 64rpx;
  border-radius: $radius-pill;
  background: $danger-light;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  margin-left: 8rpx;
}
</style>
