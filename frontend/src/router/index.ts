﻿﻿﻿﻿﻿import { createRouter, createWebHistory } from "vue-router";
import { useUserStore } from "@/stores/user";

const routes = [
  { path: "/login", component: () => import("@/views/Login.vue"), meta: { public: true } },
  { path: "/p0", component: () => import("@/views/P0Console.vue"), meta: { public: true } },
  { path: "/register", component: () => import("@/views/Register.vue"), meta: { public: true } },
  { path: "/terms", component: () => import("@/views/LegalPage.vue"), meta: { public: true, legalType: "terms" } },
  { path: "/privacy", component: () => import("@/views/LegalPage.vue"), meta: { public: true, legalType: "privacy" } },
  { path: "/minor", component: () => import("@/views/LegalPage.vue"), meta: { public: true, legalType: "minor" } },
  { path: "/report", component: () => import("@/views/LegalPage.vue"), meta: { public: true, legalType: "report" } },
  {
    path: "/",
    component: () => import("@/layout/MainLayout.vue"),
    redirect: "/dashboard",
    children: [
      { path: "/dashboard", component: () => import("@/views/Dashboard.vue") },
      { path: "/asset", component: () => import("@/views/Asset.vue") },
      { path: "/canvas", component: () => import("@/views/Canvas.vue") },
      { path: "/drama", component: () => import("@/views/Drama.vue"), meta: { title: "剧目管理" } },
      { path: "/bgm", component: () => import("@/views/BGM.vue") },
      { path: "/avatar", component: () => import("@/views/Avatar.vue") },
      { path: "/script", component: () => import("@/views/Script.vue") },
      { path: "/asr", component: () => import("@/views/Asr.vue") },
      { path: "/render_task", component: () => import("@/views/RenderTask.vue") },
      { path: "/branch-editor", component: () => import("@/views/BranchEditor.vue"), meta: { title: "互动分支编辑器" } },
      { path: "/production", component: () => import("@/views/Production.vue"), meta: { title: "创作生产线" } },
      { path: "/workflow", component: () => import("@/views/Workflow.vue"), meta: { title: "模板与批量出片" } },
      { path: "/agent", component: () => import("@/views/Agent.vue"), meta: { title: "Agent 一键编排" } },
      { path: "/webhook", component: () => import("@/views/Webhook.vue"), meta: { title: "Webhook 回调" } },
      { path: "/open-api", component: () => import("@/views/OpenApi.vue"), meta: { title: "开放平台" } },
      { path: "/live", component: () => import("@/views/Live.vue") },
      { path: "/tenant", component: () => import("@/views/Tenant.vue") },
      { path: "/recharge-order", component: () => import("@/views/RechargeOrder.vue") },
      { path: "/redeem-code", component: () => import("@/views/RedeemCode.vue") },
      { path: "/wallet", component: () => import("@/views/Wallet.vue") },
      { path: "/billing", component: () => import("@/views/Billing/index.vue"), meta: { title: "计费与套餐" } },
      { path: "/user-manage", component: () => import("@/views/UserManage.vue"), meta: { title: "用户管理", admin: true } },
    ],
  },
];

const router = createRouter({
  history: createWebHistory(),
  routes,
});

router.beforeEach((to, from, next) => {
  const userStore = useUserStore();
  if (to.meta.public) {
    next();
  } else if (!userStore.token) {
    next("/login");
  } else if (to.meta.admin && !userStore.is_superuser) {
    next("/dashboard");
  } else {
    next();
  }
});
export default router;

