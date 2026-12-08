import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Button,
  Card,
  Col,
  Empty,
  Row,
  Skeleton,
  Space,
  Tag,
  Tooltip,
  Typography,
  theme,
} from 'antd'
import { ReloadOutlined, ThunderboltOutlined } from '@ant-design/icons'

import client from '../../api/client'
import ScoreBadge from '../../components/ScoreBadge'

interface PlatformRow {
  key: string
  name: string
  registered: boolean
  logged_in: boolean
  collected: boolean
  connected: boolean
  status: string
  last_sync_at: string | null
  last_login_at: string | null
  last_login_ok: boolean | null
}

interface OverviewData {
  jobs_total: number
  jobs_active: number
  jobs_today: number
  tracks: number
  scores: number
  tasks_running: number
  platforms: PlatformRow[]
}

function MiniStat({ label, value, hint }: { label: string; value: number; hint?: string }) {
  return (
    <Card bordered={false} styles={{ body: { padding: '18px 20px' } }}>
      <Typography.Text type="secondary" style={{ fontSize: 13 }}>
        {label}
      </Typography.Text>
      <div
        className="num"
        style={{ fontSize: 30, fontWeight: 650, lineHeight: 1.25, marginTop: 6, letterSpacing: '-0.02em' }}
      >
        {value}
      </div>
      <Typography.Text type="secondary" style={{ fontSize: 12 }}>
        {hint ?? '\u00A0'}
      </Typography.Text>
    </Card>
  )
}

export default function Dashboard() {
  const { token } = theme.useToken()
  const [data, setData] = useState<OverviewData | null>(null)
  const [loading, setLoading] = useState(true)
  const [top, setTop] = useState<any[]>([])

  const load = async () => {
    setLoading(true)
    try {
      const d: any = await client.get('/overview')
      setData(d)
      const t: any = await client.get('/jobs', { params: { page: 1, size: 5, sort: 'score' } })
      setTop((t.items || []).filter((j: any) => j.score_grade))
    } catch {
      setData(null)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
  }, [])

  return (
    <>
      <div className="page-head">
        <div>
          <h2>总览</h2>
          <p className="sub">四平台岗位、打分与投递进度，一屏掌控</p>
        </div>
        <Space>
          <Button icon={<ReloadOutlined />} onClick={load} loading={loading}>
            刷新
          </Button>
        </Space>
      </div>

      {loading && !data ? (
        <Card bordered={false}>
          <Skeleton active paragraph={{ rows: 6 }} />
        </Card>
      ) : (
        <>
          <Row gutter={[16, 16]}>
            <Col xs={24} sm={12} xl={6}>
              <MiniStat label="在库岗位" value={data?.jobs_total ?? 0} hint="跨 4 平台累计" />
            </Col>
            <Col xs={24} sm={12} xl={6}>
              <MiniStat label="今日新增" value={data?.jobs_today ?? 0} hint="首次抓取时间在今天" />
            </Col>
            <Col xs={24} sm={12} xl={6}>
              <MiniStat label="求职方向" value={data?.tracks ?? 0} hint="可多方向并行追踪" />
            </Col>
            <Col xs={24} sm={12} xl={6}>
              <MiniStat label="已打分岗位" value={data?.scores ?? 0} hint="10 维公式 · 零 Token" />
            </Col>
          </Row>

          {(data?.jobs_total ?? 0) === 0 && (
            <div
              style={{
                marginTop: 16,
                display: 'flex',
                gap: 12,
                alignItems: 'flex-start',
                background: token.colorBgContainer,
                border: `1px solid ${token.colorBorderSecondary}`,
                borderInlineStart: `3px solid ${token.colorPrimary}`,
                borderRadius: token.borderRadiusLG,
                padding: '14px 18px',
              }}
            >
              <ThunderboltOutlined style={{ color: token.colorPrimary, fontSize: 16, marginTop: 2 }} />
              <div>
                <div style={{ fontSize: 13.5, fontWeight: 600, marginBottom: 3 }}>
                  骨架已就绪 · 当前处于 M1 阶段
                </div>
                <div style={{ fontSize: 12.5, lineHeight: 1.75, opacity: 0.72 }}>
                  Boss 直聘采集链路已接通，去「岗位」页扫码登录后即可抓取。抓到的岗位会出现在这里，打分与推荐在 M2 上线。
                </div>
              </div>
            </div>
          )}

          <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
            <Col xs={24} lg={16}>
              <Card
                bordered={false}
                title="优先推荐"
                extra={<Typography.Text type="secondary" style={{ fontSize: 12 }}>按综合分排序</Typography.Text>}
                style={{ minHeight: 360 }}
              >
                {top.length === 0 ? (
                  <Empty
                    image={Empty.PRESENTED_IMAGE_SIMPLE}
                    description={
                      <Space direction="vertical" size={4}>
                        <Typography.Text type="secondary">还没有岗位数据</Typography.Text>
                        <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                          去「岗位」页采集，或点一次「重算评分」
                        </Typography.Text>
                      </Space>
                    }
                    style={{ marginTop: 60 }}
                  />
                ) : (
                  <div style={{ display: 'flex', flexDirection: 'column' }}>
                    {top.map((job, index) => (
                      <div
                        key={job.id}
                        style={{
                          display: 'flex',
                          alignItems: 'center',
                          gap: 14,
                          padding: '13px 0',
                          borderBottom: index === top.length - 1 ? 'none' : '1px solid rgba(128,128,128,.12)',
                        }}
                      >
                        <span
                          className="num"
                          style={{ width: 18, fontSize: 12, opacity: 0.4, textAlign: 'center' }}
                        >
                          {index + 1}
                        </span>
                        <ScoreBadge grade={job.score_grade} score={job.score_total} size={34} />
                        <div style={{ flex: 1, minWidth: 0 }}>
                          <Link to={`/jobs/${job.id}`} style={{ fontSize: 13.5, fontWeight: 600 }}>
                            {job.title}
                          </Link>
                          <div style={{ fontSize: 12, opacity: 0.6, marginTop: 3 }}>
                            {job.company} · {job.city}
                            {job.district ? ` · ${job.district}` : ''} · {job.exp_req || '经验不限'}
                          </div>
                        </div>
                        <span
                          className="num"
                          style={{ fontSize: 13, fontWeight: 600, color: token.colorPrimary, whiteSpace: 'nowrap' }}
                        >
                          {job.salary_text || '面议'}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </Card>
            </Col>

            <Col xs={24} lg={8}>
              <Card bordered={false} title="平台状态" style={{ minHeight: 360 }}>
                <Space direction="vertical" size={16} style={{ width: '100%' }}>
                  {(data?.platforms ?? []).map((p) => {
                    const tone = p.logged_in
                      ? { color: '#3F8F5B', tag: '已登录', tagColor: 'success' as const }
                      : p.collected
                        ? { color: '#4E6C82', tag: '采集过', tagColor: 'default' as const }
                        : { color: 'rgba(128,128,128,.35)', tag: '未登录', tagColor: undefined }
                    const hint = p.logged_in
                      ? `最近一次登录：${p.last_login_at ?? '—'}。这不保证 cookie 没过期，真能不能抓得跑一次才算。`
                      : p.collected
                        ? '采过，但没有成功的登录记录——要么这个平台不用登录，要么是靠浏览器里的旧登录态。'
                        : '还没登录过。去「岗位」页点登录，弹出的真 Chrome 里扫码。'
                    return (
                      <div
                        key={p.key}
                        style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}
                      >
                        <Space size={10}>
                          <span
                            style={{
                              width: 8,
                              height: 8,
                              borderRadius: 4,
                              background: tone.color,
                              display: 'inline-block',
                            }}
                          />
                          <Space direction="vertical" size={0}>
                            <Typography.Text style={{ fontSize: 13.5 }}>{p.name}</Typography.Text>
                            <Typography.Text type="secondary" style={{ fontSize: 11 }}>
                              {p.last_sync_at ? `最近采集 ${p.last_sync_at.slice(5, 16)}` : '还没采集过'}
                            </Typography.Text>
                          </Space>
                        </Space>
                        <Tooltip title={hint}>
                          <Tag
                            bordered={false}
                            color={tone.tagColor}
                            style={{ fontSize: 12, marginInlineEnd: 0 }}
                          >
                            {tone.tag}
                          </Tag>
                        </Tooltip>
                      </div>
                    )
                  })}

                  <div
                    style={{
                      marginTop: 4,
                      paddingTop: 14,
                      borderTop: '1px dashed rgba(128,128,128,.22)',
                    }}
                  >
                    <Typography.Text type="secondary" style={{ fontSize: 12, lineHeight: 1.9 }}>
                      四平台默认只读采集，打招呼与投递需要手动确认。
                      <br />
                      所有数据仅保存在本机。
                    </Typography.Text>
                  </div>
                </Space>
              </Card>
            </Col>
          </Row>
        </>
      )}
    </>
  )
}