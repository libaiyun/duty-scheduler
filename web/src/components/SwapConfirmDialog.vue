<script setup lang="ts">
import { computed } from 'vue'
import type { RosterItem } from '@/api/types'

const props = defineProps<{
  visible: boolean
  pairs: { a: RosterItem; b: RosterItem }[]
}>()

const emit = defineEmits<{
  (e: 'update:visible', v: boolean): void
  (e: 'confirm'): void
}>()

const dialogVisible = computed({
  get: () => props.visible,
  set: (v: boolean) => emit('update:visible', v),
})

function close() { emit('update:visible', false) }
</script>

<template>
  <el-dialog v-model="dialogVisible" width="460px" :close-on-click-modal="false">
    <template #header>
      发起换班 · {{ pairs.length }} 对{{ pairs.length > 1 ? '（批量）' : '' }}
    </template>
    <div v-if="pairs.length > 1" style="font-size:12px;color:#909399;margin-bottom:8px">
      系统按选择顺序配对，请确认以下 {{ pairs.length }} 条换班：
    </div>
    <div v-for="(p, i) in pairs" :key="i"
         style="display:flex;align-items:center;gap:6px;font-size:12px;margin-bottom:6px">
      <span style="flex:1;background:#ecf5ff;border:1px solid #b3d8ff;border-left:3px solid #409eff;border-radius:3px;padding:6px 8px;color:#409eff;text-align:center">
        <b>{{ p.a.duty_date }}</b> {{ p.a.shift_name }}<br>
        <span style="color:#606266;font-weight:400">{{ p.a.person_name }}</span>
      </span>
      <span style="color:#c0c4cc;font-size:16px">↔</span>
      <span style="flex:1;background:#f0f9eb;border:1px solid #c2e7b0;border-left:3px solid #67c23a;border-radius:3px;padding:6px 8px;color:#67c23a;text-align:center">
        <b>{{ p.b.duty_date }}</b> {{ p.b.shift_name }}<br>
        <span style="color:#606266;font-weight:400">{{ p.b.person_name }}</span>
      </span>
    </div>
    <el-alert v-if="pairs.length > 1" type="info" :closable="false" show-icon style="margin-top:8px">
      一次性申请 {{ pairs.length }} 对，等待对方确认全部后生效
    </el-alert>
    <template #footer>
      <el-button @click="close">取消</el-button>
      <el-button type="primary" @click="emit('confirm')">确认发起</el-button>
    </template>
  </el-dialog>
</template>
