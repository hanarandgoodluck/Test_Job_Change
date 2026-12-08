import { ConfigProvider, App as AntdApp } from 'antd'
import zhCN from 'antd/locale/zh_CN'
import dayjs from 'dayjs'
import 'dayjs/locale/zh-cn'
import { Navigate, Route, Routes } from 'react-router-dom'

import BasicLayout from './layouts/BasicLayout'
import { getTheme } from './theme'
import { useUiStore } from './store/ui'

import Dashboard from './pages/Dashboard'
import Market from './pages/Market'
import Jobs from './pages/Jobs'
import JobDetail from './pages/JobDetail'
import Companies from './pages/Companies'
import CompanyDetail from './pages/CompanyDetail'
import Monitor from './pages/Monitor'
import Resumes from './pages/Resumes'
import Offers from './pages/Offers'
import Settings from './pages/Settings'

dayjs.locale('zh-cn')

export default function App() {
  const dark = useUiStore((s) => s.dark)

  return (
    <ConfigProvider locale={zhCN} theme={getTheme(dark)}>
      <AntdApp>
        <Routes>
          <Route path="/" element={<BasicLayout />}>
            <Route index element={<Navigate to="/dashboard" replace />} />
            <Route path="dashboard" element={<Dashboard />} />
            <Route path="market" element={<Market />} />
            <Route path="jobs" element={<Jobs />} />
            <Route path="jobs/:id" element={<JobDetail />} />
            <Route path="companies" element={<Companies />} />
            <Route path="companies/:key" element={<CompanyDetail />} />
            <Route path="monitor" element={<Monitor />} />
            <Route path="resumes" element={<Resumes />} />
            <Route path="offers" element={<Offers />} />
            <Route path="settings" element={<Settings />} />
            <Route path="*" element={<Navigate to="/dashboard" replace />} />
          </Route>
        </Routes>
      </AntdApp>
    </ConfigProvider>
  )
}