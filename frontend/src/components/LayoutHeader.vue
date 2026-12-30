<template>
  <div class="layout-header">
    <div class="header-left">
      <el-button icon="Menu" circle @click="toggleCollapse" />
      <span class="title">AI短剧SaaS后台</span>
    </div>
    <div class="header-right">
      <el-dropdown @command="handleCommand">
        <span class="user-info">
          <el-icon><User /></el-icon>
          {{ userStore.username || "管理员" }}
          <el-tag v-if="userStore.is_superuser" size="small" type="danger" style="margin-left: 6px">超管</el-tag>
        </span>
        <template #dropdown>
          <el-dropdown-menu>
            <el-dropdown-item command="logout">退出登录</el-dropdown-item>
          </el-dropdown-menu>
        </template>
      </el-dropdown>
    </div>
  </div>
</template>

<script setup lang="ts">
import { useRouter } from "vue-router";
import { User, Menu } from "@element-plus/icons-vue";
import { useUserStore } from "@/stores/user";
import { useThemeStore } from "@/stores/theme";

const router = useRouter();
const userStore = useUserStore();
const themeStore = useThemeStore();

const toggleCollapse = () => {
  themeStore.toggleSideCollapse();
};

const handleCommand = (cmd: string) => {
  if (cmd === "logout") {
    userStore.logout();
    router.push("/login");
  }
};
</script>

<style scoped>
.layout-header {
  height: 60px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 0 16px;
  border-bottom: 1px solid var(--el-border-color);
}
.header-left {
  display: flex;
  gap: 12px;
  align-items: center;
}
.title {
  font-size: 16px;
  font-weight: 500;
}
.header-right {
  display: flex;
  align-items: center;
}
.user-info {
  cursor: pointer;
  display: flex;
  align-items: center;
  gap: 4px;
}
</style>

