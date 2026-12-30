import axios from 'axios'
const service = axios.create({
  baseURL: 'http://127.0.0.1:8000/api',
  timeout: 15000
})

service.interceptors.request.use(config => {
  const token = localStorage.getItem('token')
  if(token) config.headers.Authorization = `Bearer ${token}`
  return config
})

service.interceptors.response.use(
  res => res.data,
  err => {
    console.log('=====422详情=====', err.response?.data)
    return Promise.reject(err)
  }
)
export default service
