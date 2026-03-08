import axios from 'axios'

const request = axios.create({
  baseURL: '/api',
  timeout: 30000,
})

// Request interceptor: attach JWT token
request.interceptors.request.use((config) => {
  const token = localStorage.getItem('panda_token')
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

// Response interceptor: handle 401
request.interceptors.response.use(
  (res) => res,
  (err) => {
    if (err.response && err.response.status === 401) {
      localStorage.removeItem('panda_token')
      window.location.href = '/login'
    }
    return Promise.reject(err)
  }
)

export default request
