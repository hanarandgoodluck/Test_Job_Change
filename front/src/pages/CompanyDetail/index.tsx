import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import {
  Button,
  Card,
  Col,
  Descriptions,
  Empty,
  Row,
  Space,
  Spin,
  Tag,
  Typography,
} from 'antd'
import { ExportOutlined, SwapOutlined } from '@ant-design/icons'
import type { ColumnsType } from 'antd/es/table'
import { Table } from 'antd'
import client from '../../api/client'
import ScoreBadge from '../../components/ScoreBadge'
import { BRAND } from '../../theme'

const { Text } = Typography

type JobRow = {
  id: number
  title: string
  salary_text: string | null
  salary_min: number | null
  salary_max: number | null
  city: string
  district: string
  exp_req: string
  edu_req: string
  score_total: number | null
  score_grade: string | null
  detail_fetched_at: string | null
}

type CompanyPage = {
  key: string
  name: string
  industry: string | null
  size: string | null
  stage: string | null
  url: string | null
  address: string | null
  founded: string | null
  capital: string | null
  biz_status: string | null
  biz_type: string | null
  legal_person: string | null
  intro: string | null
  boss_job_count: number | null
  boss_count: number | null
  enriched_at: string | null
  failed_reason: string | null
  jobs: number
  active_jobs: number
  best_score: number | null
  avg_score: number | null
  best_grade: string | null
  salary_p50: number | null
  salary_min: number | null
  salary_max: number | null
  salary_sample: number
  cities: { name: string; count: number }[]
  skills: { name: string; count: number }[]
  welfare: { name: string; count: number }[]
  first_seen_at: string | null
  last_seen_at: string | null
  job_list: JobRow[]
}

function salaryOf(row: JobRow) {
  if (row.salary_text) return row.salary_text
  if (row.salary_min && row.salary_max) {
    return `${Math.round(row.salary_min / 1000)}-${Math.round(row.salary_max / 1000)}K`
  }
  if (row.salary_min) return `${Math.round(row.salary_min / 1000)}K 起`
  return '面议'
}

export default function CompanyDetail() {
  const { key } = useParams()
  const navigate = useNavigate()
  const [data, setData] = useState<CompanyPage | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    setLoading(true)
    client
      .get(`/companies/${encodeURIComponent(key || '')}`)
      .then((d: any) => setData(d))
      .catch(() => setData(null))
      .finally(() => setLoading(false))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key])

  if (loading) {
    return (
      <div className="page" style={{ textAlign: 'center', paddingTop: 120 }}>
        <Spin />
      </div>
    )
  }

  if (!data) {
    return (
      <div className="page">
        <Empty description="公司不存在" />
      </div>
    )
  }

  const columns: ColumnsType<JobRow> = [
    {
      title: '评级',
      width: 104,
      render: (_, row) =>
        row.score_grade ? (
          <ScoreBadge grade={row.score_grade} score={row.score_total} size={28} />
        ) : (
          <Text type="secondary" style={{ fontSize: 12 }}>未评分</Text>
        ),
    },
    {
      title: '岗位',
      render: (_, row) => (
        <div>
          <Link to={`/jobs/${row.id}`} style={{ fontWeight: 600, fontSize: 13.5 }}>
            {row.title}
          </Link>
          <div style={{ fontSize: 12, opacity: 0.6, marginTop: 4 }}>
            {row.city}
            {row.district ? `·${row.district}` : ''} · {row.exp_req || '经验不限'}
            {row.edu_req ? ` / ${row.edu_req}` : ''}
            {row.detail_fetched_at ? ' · 含 JD' : ''}
          </div>
        </div>
      ),
    },
    {
      title: '薪资',
      width: 150,
      render: (_, row) => (
        <span className="num" style={{ color: BRAND.primary, fontWeight: 600, whiteSpace: 'nowrap' }}>
          {salaryOf(row)}
        </span>
      ),
    },
  ]

  const stats = [
    { label: '最高分', value: data.best_score ?? '—', hint: data.best_grade ? `${data.best_grade} 级` : '未评分' },
    { label: '平均分', value: data.avg_score ?? '—', hint: `${data.jobs} 条岗位` },
    {
      label: '薪资中位',
      value: data.salary_p50 ? `${Math.round(data.salary_p50 / 1000)}K` : '—',
      hint: data.salary_sample ? `${data.salary_sample} 条样本` : '无薪资',
    },
    {
      label: '在招岗位',
      value: data.boss_job_count ?? data.active_jobs,
      hint: data.boss_count ? `${data.boss_count} 位招聘者` : '主页没给招聘者数',
    },
  ]

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h2 style={{ marginBottom: 4 }}>{data.name}</h2>
          <p className="sub">
            {data.industry || '行业未知'} · {data.size || '规模未知'} · {data.stage || '融资未知'}
            {data.last_seen_at ? ` · 最近见到 ${data.last_seen_at.slice(0, 10)}` : ''}
          </p>
        </div>
        <Space>
          {data.url && (
            <Button icon={<ExportOutlined />} href={data.url} target="_blank">
              公司主页
            </Button>
          )}
          <Button
            icon={<SwapOutlined />}
            onClick={() => navigate(`/companies?pick=${encodeURIComponent(data.key)}`)}
          >
            加入对比
          </Button>
          <Button onClick={() => navigate('/companies')}>返回公司清单</Button>
        </Space>
      </div>

      <Row gutter={[12, 12]} style={{ marginBottom: 16 }}>
        {stats.map((s) => (
          <Col xs={12} md={6} key={s.label}>
            <Card styles={{ body: { padding: '14px 16px' } }}>
              <div style={{ fontSize: 12, opacity: 0.6 }}>{s.label}</div>
              <div className="num" style={{ fontSize: 24, fontWeight: 600, lineHeight: 1.4 }}>
                {s.value}
              </div>
              <div style={{ fontSize: 11.5, opacity: 0.5 }}>{s.hint}</div>
            </Card>
          </Col>
        ))}
      </Row>

      <Row gutter={[16, 16]}>
        <Col xs={24} lg={10}>
          <Card title="工商信息">
            <Descriptions column={1} size="small" colon={false}>
              <Descriptions.Item label="成立时间">{data.founded || '—'}</Descriptions.Item>
              <Descriptions.Item label="注册资本">{data.capital || '—'}</Descriptions.Item>
              <Descriptions.Item label="经营状态">
                {data.biz_status ? (
                  <Tag bordered={false} color={/存续|在业|开业|正常/.test(data.biz_status) ? 'green' : 'red'}>
                    {data.biz_status}
                  </Tag>
                ) : (
                  '—'
                )}
              </Descriptions.Item>
              <Descriptions.Item label="企业类型">{data.biz_type || '—'}</Descriptions.Item>
              <Descriptions.Item label="法定代表人">{data.legal_person || '—'}</Descriptions.Item>
              <Descriptions.Item label="公司地址">
                {data.address || '—'}
              </Descriptions.Item>
            </Descriptions>
            {!data.enriched_at && (
              <div style={{ marginTop: 10, fontSize: 12, opacity: 0.5, lineHeight: 1.7 }}>
                {data.failed_reason
                  ? `没补上公司主页：${data.failed_reason}`
                  : '还没补公司主页，回岗位页点「补全公司」。'}
              </div>
            )}
          </Card>

          <Card title="技能与福利" style={{ marginTop: 16 }}>
            {data.skills.length ? (
              <>
                <div style={{ fontSize: 12, opacity: 0.55, marginBottom: 8 }}>在招岗位提到的技能</div>
                <Space size={[6, 6]} wrap>
                  {data.skills.map((s) => (
                    <Tag key={s.name} bordered={false} style={{ background: 'rgba(42,111,104,.08)', color: BRAND.primary }}>
                      {s.name}
                      <span className="num" style={{ marginLeft: 5, opacity: 0.6 }}>{s.count}</span>
                    </Tag>
                  ))}
                </Space>
              </>
            ) : (
              <Text type="secondary" style={{ fontSize: 12 }}>岗位还没补技能</Text>
            )}
            {data.welfare.length > 0 && (
              <div style={{ marginTop: 14 }}>
                <div style={{ fontSize: 12, opacity: 0.55, marginBottom: 8 }}>福利</div>
                <Space size={[6, 6]} wrap>
                  {data.welfare.map((w) => (
                    <Tag key={w.name} bordered={false}>{w.name}</Tag>
                  ))}
                </Space>
              </div>
            )}
          </Card>
        </Col>

        <Col xs={24} lg={14}>
          <Card title="在招岗位" extra={<Text type="secondary" style={{ fontSize: 12 }}>{data.active_jobs} 个在招</Text>}>
            <Table<JobRow>
              rowKey="id"
              columns={columns}
              dataSource={data.job_list}
              size="middle"
              pagination={data.job_list.length > 8 ? { pageSize: 8, size: 'small' } : false}
              locale={{
                emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="这家公司现在没有在招岗位" />,
              }}
            />
          </Card>

          {data.intro && (
            <Card title="公司简介" style={{ marginTop: 16 }}>
              <div
                style={{
                  maxHeight: 260,
                  overflow: 'auto',
                  fontSize: 12.5,
                  lineHeight: 1.9,
                  opacity: 0.8,
                  whiteSpace: 'pre-wrap',
                }}
              >
                {data.intro}
              </div>
            </Card>
          )}
        </Col>
      </Row>
    </div>
  )
}