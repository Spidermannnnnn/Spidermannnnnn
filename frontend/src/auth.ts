import axios from 'axios'

const service = axios.create({
  baseURL: '/api',
  timeout: 10000
})

export async function login(username: string, password: string) {
  const body = new URLSearchParams()
  body.append('grant_type', 'password')
  body.append('username', username)
  body.append('password', password)
  const res = await service.post('/auth/login', body, {
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' }
  })
  return res.data
}
