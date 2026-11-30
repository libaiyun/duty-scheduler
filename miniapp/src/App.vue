<script setup lang="ts">
import { onLaunch } from '@dcloudio/uni-app'

import { session } from '@/stores/session'

onLaunch(() => {
  session.hydrate()
})
</script>

<style>
page {
  background: #f5f7fa;
  font-size: 14px;
  color: #303133;
}
.card {
  background: #fff;
  border-radius: 10px;
  padding: 12px;
  margin: 10px;
}
.row {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.muted {
  color: #909399;
  font-size: 12px;
}
button.primary {
  background: #409eff;
  color: #fff;
}
</style>
