import { useEffect, useMemo, useState } from 'react'
import { Badge, Layout, Menu, Space, Switch, Tooltip, Typography } from 'antd'
import {
  AppstoreOutlined,
  BankOutlined,
  BellOutlined,
  BulbFilled,
  BulbOutlined,
  FileTextOutlined,
  LineChartOutlined,
  ProfileOutlined,
  SettingOutlined,
  TrophyOutlined,
} from '@ant-design/icons'
import { Outlet, useLocation, useNavigate } from 'react-router-dom'

import client from '../api/client'
import { useUiStore } from '../store/ui'

const { Sider, Header, Content } = Layout

const MENU = [
  { key: '/dashboard', icon: <AppstoreOutlined />, label: '总览' },
  { key: '/market', icon: <LineChartOutlined />, label: '行情' },
  { key: '/jobs', icon: <ProfileOutlined />, label: '岗位' },
  { key: '/companies', icon: <BankOutlined />, label: '公司' },
  { key: '/monitor', icon: <BellOutlined />, label: '蹲岗' },
  { key: '/resumes', icon: <FileTextOutlined />, label: '简历' },
  { key: '/offers', icon: <TrophyOutlined />, label: 'Offer' },
  { key: '/settings', icon: <SettingOutlined />, label: '设置' },
]

type Health = 'checking' | 'ok' | 'down'

export default function BasicLayout() {
  const navigate = useNavigate()
  const location = useLocation()
  const dark = useUiStore((s) => s.dark)
  const toggleDark = useUiStore((s) => s.toggleDark)

  const [health, setHealth] = useState<Health>('checking')
  const [version, setVersion] = useState('')

  useEffect(() => {
    let alive = true
    const check = async () => {
      try {
        const d: any = await client.get('/system/health')
        if (!alive) return
        setHealth(d?.db?.ok ? 'ok' : 'down')
        setVersion(d?.version ?? '')
      } catch {
        if (alive) setHealth('down')
      }
    }
    check()
    const timer = setInterval(check, 30000)
    return () => {
      alive = false
      clearInterval(timer)
    }
  }, [])

  const selected = useMemo(() => {
    const hit = MENU.map((m) => m.key)
      .filter((k) => location.pathname === k || location.pathname.startsWith(k + '/'))
      .sort((a, b) => b.length - a.length)[0]
    return hit ? [hit] : ['/dashboard']
  }, [location.pathname])

  const current = MENU.find((m) => m.key === selected[0])

  return (
    <Layout style={{ minHeight: '100vh' }}>
      <Sider
        width={220}
        style={{ borderInlineEnd: '1px solid rgba(128,128,128,.12)' }}
      >
        <div className="brand">
          <div className="brand-mark">T</div>
          <div className="brand-text">
            <div className="brand-name">Test Job Change</div>
            <div className="brand-sub">本地求职工作台</div>
          </div>
        </div>

        <Menu
          mode="inline"
          selectedKeys={selected}
          items={MENU}
          onClick={({ key }) => navigate(key)}
          style={{ borderInlineEnd: 0, paddingInline: 8 }}
        />

        <div className="sider-foot">
          数据仅存本机
          <br />
          v{version || '0.1.0'} · 单用户
        </div>
      </Sider>

      <Layout>
        <Header
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            borderBottom: '1px solid rgba(128,128,128,.14)',
          }}
        >
          <Typography.Text type="secondary" style={{ fontSize: 13 }}>
            Test Job Change <span style={{ opacity: 0.4, margin: '0 6px' }}>/</span>
            <Typography.Text style={{ fontSize: 13 }}>{current?.label ?? '总览'}</Typography.Text>
          </Typography.Text>

          <Space size={18}>
            <Tooltip title={health === 'ok' ? '本地引擎已连接' : '本地引擎未响应'}>
              <Space size={6}>
                <Badge
                  status={health === 'ok' ? 'success' : health === 'down' ? 'error' : 'processing'}
                />
                <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                  {health === 'ok' ? '引擎正常' : health === 'down' ? '引擎离线' : '检测中'}
                </Typography.Text>
              </Space>
            </Tooltip>

            <Tooltip title={dark ? '切换到浅色' : '切换到暗色'}>
              <Switch
                checked={dark}
                onChange={toggleDark}
                checkedChildren={<BulbFilled />}
                unCheckedChildren={<BulbOutlined />}
              />
            </Tooltip>

            <div
              style={{
                width: 30,
                height: 30,
                borderRadius: 15,
                background: 'rgba(42,111,104,.12)',
                color: '#2A6F68',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                fontSize: 12,
                fontWeight: 600,
              }}
            >
              我
            </div>
          </Space>
        </Header>

        <Content>
          <div className="page">
            <Outlet />
          </div>
        </Content>
      </Layout>
    </Layout>
  )
}