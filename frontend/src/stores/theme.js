import { defineStore } from 'pinia'
export const useThemeStore = defineStore('theme', {
  state: () => ({
    mode: localStorage.getItem('theme-mode') || 'dark'
  }),
  actions: {
    toggleMode() {
      this.mode = this.mode === 'dark' ? 'light' : 'dark'
      localStorage.setItem('theme-mode', this.mode)
      this.apply()
    },
    apply() {
      const html = document.documentElement
      if (this.mode === 'dark') {
        html.classList.add('dark')
      } else {
        html.classList.remove('dark')
      }
    }
  }
})
