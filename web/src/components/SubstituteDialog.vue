<script setup lang="ts">
import { computed, ref, watch } from 'vue'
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

const dialogVisible = computed({
  get: () => props.visible,
  set: (v: boolean) => emit('update:visible', v),
})

const subId = ref<number | null>(null)

watch(() => props.visible, (v) => {
  if (v) { subId.value = null }
})

async function submit() {
  if (!subId.value) { ElMessage.warning('请选择代班人'); return }
  try {
    for (const it of props.shiftGroup) {
      await api.createSubstitute(subId.value, it.id)
    }
    ElMessage.success('代班申请已提交')
    emit('submitted')
  } catch { /* axios interceptor handles errors */ }
}
</script>

<template>
  <el-dialog v-model="dialogVisible" width="460px" :close-on-click-modal="false">
    <template #header>找人代班</template>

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
      <el-radio-button v-for="p in persons" :key="p.id" :value="p.id" size="small">
        {{ p.name }}
      </el-radio-button>
    </el-radio-group>
    <div v-if="!persons.length" style="font-size:12px;color:#909399">暂无可用人员</div>

    <template #footer>
      <el-button @click="emit('update:visible', false)">取消</el-button>
      <el-button type="primary" :disabled="!subId" @click="submit">提交代班</el-button>
    </template>
  </el-dialog>
</template>
