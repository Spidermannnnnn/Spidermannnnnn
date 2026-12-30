<template>
  <div class="main-layout">
    <LayoutHeader />
    <div class="layout-body">
      <SideMenu />
      <main class="main-content">
        <router-view />
      </main>
    </div>
  </div>
</template>
<script setup>
import LayoutHeader from './LayoutHeader.vue'
import SideMenu from './SideMenu.vue'
</script>
<style scoped>
.main-layout {
  height: 100vh;
  display: flex;
  flex-direction: column;
}
.layout-body {
  display: flex;
  flex: 1;
  overflow: hidden;
}
.main-content {
  flex:1;
  overflow:auto;
  background: var(--bg-page);
}
</style>

