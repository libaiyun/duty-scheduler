<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { api } from '@/api/endpoints'
import type { RosterItem } from '@/api/types'

interface PersonOpt {
  id: number
  name: string
}

const props = defineProps<{
  visible: boolean
  shiftGroup: RosterItem[]   // the shift(s) that need substitute
  persons: PersonOpt[]       // all available persons in room
}>()

const emit = defineEmits<{
  (e: 'update:visible', v: boolean): void
  (e: 'submitted'): void
}>()

const router = useRouter()

const dialogVisible = computed({
  get: () => props.visible,
  set: (v: boolean) => emit('update:visible', v),
})

const subId = ref<number | null>(null)
const done = ref(false)
const conflicts = ref<Record<number, boolean>>({})
const subName = computed(() => props.persons.find((p) => p.id === subId.value)?.name ?? '对方')

async function loadAvailability() {
  conflicts.value = {}
  const ids = props.shiftGroup.map((it) => it.id)
  if (!ids.length) return
  try {
    const list = await api.substituteAvailability(ids)
    const m: Record<number, boolean> = {}
    for (const c of list) m[c.person_id] = c.conflict
    conflicts.value = m
  } catch { /* 可用性加载失败不阻塞，提交时仍由后端校验 */ }
}

watch(() => props.visible, (v) => {
  if (v) { subId.value = null; done.value = false; void loadAvailability() }
})

async function submit() {
  if (!subId.value) { ElMessage.warning('请选择代班人'); return }
  try {
    for (const it of props.shiftGroup) {
      await api.createSubstitute(subId.value, it.id)
    }
    emit('submitted')
    done.value = true
  } catch { /* axios interceptor handles errors */ }
}

function goChanges() {
  dialogVisible.value = false
  router.push('/changes')
}
</script>

<template>
  <el-dialog v-model="dialogVisible" width="460px" :close-on-click-modal="false">
    <template #header>{{ done ? '代班已提交' : '找人代班' }}</template>

    <div v-if="!done">
      <div style="font-size:12px;color:#606266;margin-bottom:10px">
        为以下班次找人代班：
        <ul style="margin:6px 0;padding-left:20px">
          <li v-for="it in shiftGroup" :key="it.id">
            {{ it.duty_date }} {{ it.shift_name }} · {{ it.person_name }}
          </li>
        </ul>
      </div>

      <div style="font-size:12px;color:#606266;margin:12px 0 6px">代班人（同机房活跃人员）：</div>
      <el-radio-group v-model="subId" style="display:flex;flex-wrap:wrap;gap:6px">
        <el-radio-button v-for="p in persons" :key="p.id" :value="p.id" size="small"
                         :disabled="conflicts[p.id]" :title="conflicts[p.id] ? '该时段已有值班/顶班/请假' : ''">
          {{ p.name }}{{ conflicts[p.id] ? '（有班）' : '' }}
        </el-radio-button>
      </el-radio-group>
      <div v-if="!persons.length" style="font-size:12px;color:#909399">暂无可用人员</div>
    </div>

    <div v-else class="done-pane">
      <div class="done-icon">✓</div>
      <div class="done-title">代班申请已提交</div>
      <div class="done-sub">等待 {{ subName }} 确认，已通知对方</div>
      <ul class="done-list">
        <li v-for="it in shiftGroup" :key="it.id">{{ it.duty_date }} {{ it.shift_name }} · 代班人 {{ subName }}</li>
      </ul>
      <div class="done-tip">可在「变更中心 → 我的申请」跟踪进度或撤销</div>
    </div>

    <template #footer>
      <template v-if="!done">
        <el-button @click="emit('update:visible', false)">取消</el-button>
        <el-button type="primary" :disabled="!subId" @click="submit">提交代班</el-button>
      </template>
      <template v-else>
        <el-button @click="goChanges">去变更中心</el-button>
        <el-button type="primary" @click="dialogVisible = false">完成</el-button>
      </template>
    </template>
  </el-dialog>
</template>

<style scoped>
.done-pane { text-align: center; padding: 8px 0 4px; }
.done-icon { width: 44px; height: 44px; margin: 0 auto 10px; border-radius: 50%; background: #f0f9eb; color: #67c23a; font-size: 26px; line-height: 44px; }
.done-title { font-size: 16px; font-weight: 600; color: #303133; }
.done-sub { font-size: 13px; color: #909399; margin-top: 6px; }
.done-list { list-style: none; padding: 0; margin: 14px 0 0; font-size: 13px; color: #606266; }
.done-list li { padding: 4px 0; }
.done-tip { font-size: 12px; color: #909399; margin-top: 14px; }
</style>
