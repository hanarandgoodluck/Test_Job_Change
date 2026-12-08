import axios from 'axios'
import { message } from 'antd'

/**
 * 统一响应结构：{ code, message, data }
 * code !== 0 一律当成失败，直接弹提示并抛错，页面里只处理成功分支。
 */
const client = axios.create({
  baseURL: '/api',
  timeout: 30000,
})

client.interceptors.response.use(
  (resp) => {
    const body = resp.data
    if (body && typeof body === 'object' && 'code' in body) {
      if (body.code !== 0) {
        message.error(body.message || '请求失败')
        return Promise.reject(new Error(body.message || '请求失败'))
      }
      return body.data
    }
    return body
  },
  (error) => {
    const text =
      error?.response?.data?.message ||
      (error?.code === 'ECONNABORTED' ? '请求超时，采集任务可能仍在后台运行' : '无法连接本地服务')
    message.error(text)
    return Promise.reject(error)
  },
)

export default client