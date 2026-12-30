﻿﻿﻿﻿﻿<template>
  <div class="layout-wrap">
    <el-container style="height: 100vh;">
      <el-aside width="220px">
        <SideMenu />
      </el-aside>
      <el-container>
        <el-header height="60px">
          <LayoutHeader />
        </el-header>
        <el-main>
          <router-view />
          <div class="layout-footer">
            <router-link to="/terms">用户协议</router-link>
            <router-link to="/privacy">隐私政策</router-link>
            <router-link to="/minor">未成年人保护</router-link>
            <router-link to="/report">举报与投诉</router-link>
            <span class="icp">ICP备案号：待填写</span>
          </div>
        </el-main>
      </el-container>
    </el-container>
  </div>
</template>

<script setup>
import SideMenu from '@/components/SideMenu.vue'
import LayoutHeader from '@/components/LayoutHeader.vue'
</script>

<style scoped>
.layout-wrap {
  width: 100%;
  height: 100vh;
}
.layout-footer {
  margin-top: 24px;
  padding: 12px 0;
  display: flex;
  flex-wrap: wrap;
  gap: 14px;
  font-size: 12px;
  color: #909399;
  border-top: 1px solid #ebeef5;
}
.layout-footer a {
  color: #606266;
  text-decoration: none;
}
.layout-footer .icp {
  color: #c0c4cc;
}
</style>
