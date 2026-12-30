import { defineStore } from "pinia";
import { ref } from "vue";

export const useThemeStore = defineStore("theme", () => {
  const mode = ref<"light" | "dark">("light");
  const sideCollapse = ref(false);

  const toggleSideCollapse = () => {
    sideCollapse.value = !sideCollapse.value;
  };

  return { mode, sideCollapse, toggleSideCollapse };
});

