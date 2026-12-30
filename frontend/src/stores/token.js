import { defineStore } from 'pinia'
export const useTokenStore = defineStore('token', {
  state: () => ({
    token: ''
  }),
  actions: {
    setToken(val) {
      this.token = val
    },
    clearToken() {
      this.token = ''
    }
  }
})
