import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { loginApi, registerApi, getMeApi } from '@/api/auth'
import router from '@/router'

export const useAuthStore = defineStore('auth', () => {
  const token = ref(localStorage.getItem('token') || '')
  let savedUser = null
  try { savedUser = JSON.parse(localStorage.getItem('user')) } catch { /* ignore */ }
  const user = ref(savedUser)

  const isLoggedIn = computed(() => !!token.value)
  const isAdmin = computed(() => user.value?.role === 'admin')

  async function login(username, password) {
    const res = await loginApi({ username, password })
    const data = res.data
    token.value = data.access_token
    user.value = data.user
    localStorage.setItem('token', data.access_token)
    localStorage.setItem('user', JSON.stringify(data.user))
    return data
  }

  async function register(username, password) {
    const res = await registerApi({ username, password })
    return res.data
  }

  async function fetchMe() {
    if (!token.value) return
    try {
      const res = await getMeApi()
      user.value = res.data
      localStorage.setItem('user', JSON.stringify(res.data))
    } catch {
      logout()
    }
  }

  function logout() {
    token.value = ''
    user.value = null
    localStorage.removeItem('token')
    localStorage.removeItem('user')
    router.push('/login')
  }

  function updateCash(cash) {
    if (user.value) {
      user.value.cash = cash
      localStorage.setItem('user', JSON.stringify(user.value))
    }
  }

  return { token, user, isLoggedIn, isAdmin, login, register, fetchMe, logout, updateCash }
})
