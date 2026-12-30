<template>
  <aside class="sidebar">
    <div class="logo">AI短剧SaaS</div>
    <nav class="menu">
      <router-link to="/dashboard" class="menu-item">
        <span>📊</span> 数据看板
      </router-link>
      <router-link to="/canvas" class="menu-item">
        <span>⚙️</span> 工作流画布
      </router-link>
      <router-link to="/live" class="menu-item">
        <span>📺</span> 直播中台
      </router-link>
      <router-link to="/asset" class="menu-item">
        <span>📁</span> 素材库
      </router-link>
      <router-link to="/script" class="menu-item">
        <span>📜</span> 脚本管理
      </router-link>
      <router-link to="/avatar" class="menu-item">
        <span>👤</span> 数字人
      </router-link>
      <router-link to="/task" class="menu-item">
        <span>📋</span> 任务队列
      </router-link>
      <router-link to="/billing" class="menu-item">
        <span>💰</span> 计费账单
      </router-link>
    </nav>
  </aside>
</template>
<script setup>
</script>
<style scoped>
.sidebar {
  width: 200px;
  background: #111827;
  height: 100vh;
  position: fixed;
  left: 0;
  top: 0;
  padding: 16px;
  box-sizing: border-box;
}
.logo {
  color: #fff;
  font-size: 18px;
  font-weight: bold;
  margin-bottom:24px;
}
.menu-item {
  display:block;
  color:#cbd5e1;
  padding:10px 8px;
  border-radius:6px;
  margin-bottom:4px;
  text-decoration:none;
}
.menu-item:hover, .menu-item.router-link-active {
  background:#1e293b;
  color:#fff;
}
</style>

