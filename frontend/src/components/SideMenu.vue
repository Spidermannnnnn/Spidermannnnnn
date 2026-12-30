﻿﻿﻿﻿﻿﻿<template>
  <aside class="side-menu">
    <el-menu
      :default-active="route.path"
      router
      class="menu"
      :style="{
        '--el-menu-bg-color': themeStore.mode === 'dark' ? '#1e293b' : '#f7f8fa',
        '--el-menu-text-color': themeStore.mode === 'dark' ? '#cbd5e1' : '#333',
        '--el-menu-active-color': '#409eff'
      }"
    >
      <el-menu-item index="/dashboard">📊 数据看板</el-menu-item>
      <el-menu-item index="/asset">📁 素材管理</el-menu-item>
      <el-menu-item index="/canvas">🎬 短剧画布</el-menu-item>
      <el-menu-item index="/production">🧬 创作生产线</el-menu-item>
      <el-menu-item index="/workflow">🧩 模板与批量</el-menu-item>
      <el-menu-item index="/agent">🤖 Agent 编排</el-menu-item>
      <el-menu-item index="/open-api">🔑 开放平台</el-menu-item>
      <el-menu-item index="/webhook">🪝 Webhook 回调</el-menu-item>
      <el-menu-item index="/drama">🎭 剧目管理</el-menu-item>
      <el-menu-item index="/branch-editor">🔀 互动分支</el-menu-item>
      <el-menu-item index="/script">📜 剧本管理</el-menu-item>
      <el-menu-item index="/bgm">🎵 BGM素材</el-menu-item>
      <el-menu-item index="/render_task">🎞️ 渲染任务</el-menu-item>
      <el-menu-item index="/live">📺 直播管理</el-menu-item>
      <el-menu-item index="/billing">💳 计费与套餐</el-menu-item>
      <el-menu-item index="/recharge-order">🧾 充值订单</el-menu-item>
      <el-menu-item index="/redeem-code">🎫 兑换码</el-menu-item>
      <el-menu-item index="/wallet">💰 钱包管理</el-menu-item>
      <el-menu-item v-if="userStore.is_superuser" index="/user-manage">👥 用户管理</el-menu-item>
    </el-menu>
  </aside>
</template>

<script setup lang="ts">
import { useRoute } from 'vue-router'
import { useThemeStore } from '@/stores/theme'
import { useUserStore } from '@/stores/user'
const route = useRoute()
const themeStore = useThemeStore()
const userStore = useUserStore()
</script>

<style scoped>
.side-menu {
  height: 100%;
}
.menu {
  border-right: none;
}
</style>

