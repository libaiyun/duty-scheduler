<script setup lang="ts">
import { ElMessage } from 'element-plus'
import { ref } from 'vue'

import http from '@/api/client'
import { api } from '@/api/endpoints'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const code = ref('')
const expiresAt = ref('')
const pwd = ref({ old_password: '', new_password: '' })
const changing = ref(false)

async function genCode(): Promise<void> {
  const data = await api.bindCode()
  code.value = data.code
  expiresAt.value = new Date(data.expires_at).toLocaleTimeString()
  ElMessage.success('绑定码已生成，5 分钟内有效')
}

async function changePassword(): Promise<void> {
  if (pwd.value.new_password.length < 6) {
    ElMessage.warning('新密码至少 6 位')
    return
  }
  changing.value = true
  try {
    await http.post('/auth/change-password', pwd.value)
    ElMessage.success('密码已修改')
    pwd.value = { old_password: '', new_password: '' }
  } finally {
    changing.value = false
  }
}
</script>

<template>
  <div class="page">
    <el-card header="账号信息" style="max-width: 520px">
      <el-descriptions :column="1" border>
        <el-descriptions-item label="账号">{{ auth.user?.username }}</el-descriptions-item>
        <el-descriptions-item label="角色">{{ auth.user?.role }}</el-descriptions-item>
        <el-descriptions-item label="机房 ID">{{ auth.user?.roomId ?? '全站' }}</el-descriptions-item>
      </el-descriptions>
    </el-card>

    <el-card header="修改密码" style="max-width: 520px; margin-top: 12px">
      <el-form label-width="90px">
        <el-form-item label="原密码">
          <el-input v-model="pwd.old_password" type="password" show-password />
        </el-form-item>
        <el-form-item label="新密码">
          <el-input v-model="pwd.new_password" type="password" show-password />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" :loading="changing" @click="changePassword">保存</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <el-card header="绑定微信小程序" style="max-width: 520px; margin-top: 12px">
      <p class="hint">生成 6 位绑定码后，在小程序「我的 → 绑定」中输入即可免密登录。</p>
      <el-button type="primary" @click="genCode">生成绑定码</el-button>
      <div v-if="code" class="code">
        <span class="digits">{{ code }}</span>
        <span class="hint">有效期至 {{ expiresAt }}</span>
      </div>
    </el-card>
  </div>
</template>

<style scoped>
.hint { color: #909399; font-size: 13px; }
.code { margin-top: 12px; display: flex; align-items: center; gap: 12px; }
.digits { font-size: 28px; letter-spacing: 6px; font-weight: 700; color: #409eff; }
</style>
