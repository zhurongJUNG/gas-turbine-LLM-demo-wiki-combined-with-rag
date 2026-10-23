<script setup lang="ts">
// 通用占位页 — 功能建设中的二级菜单使用（运行监督 / 异动根因分析 / 健康评估）
defineProps<{
  title: string
  description: string
}>()
</script>

<template>
  <div class="placeholder-page">
    <el-card shadow="never" class="placeholder-card">
      <el-empty :description="description">
        <template #image>
          <div class="placeholder-icon">🚧</div>
        </template>
        <h3 class="placeholder-title">{{ title }}</h3>
        <el-tag type="info" effect="plain">功能建设中</el-tag>
      </el-empty>
    </el-card>
  </div>
</template>

<style scoped>
.placeholder-page {
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
}

.placeholder-card {
  width: 100%;
  max-width: 560px;
  border-radius: 8px;
}

.placeholder-icon {
  font-size: 56px;
  line-height: 100px;
}

.placeholder-title {
  margin: 8px 0 12px;
  font-size: 18px;
  color: #303133;
}
</style>
