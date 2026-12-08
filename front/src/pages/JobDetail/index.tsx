import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import {
  Alert,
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
import { BankOutlined, ExportOutlined } from '@ant-design/icons'
import client from '../../api/client'
import ScoreBadge from '../../components/ScoreBadge'
import { BRAND } from '../../theme'

const { Text } = Typography

type Dim = { label: string; axis: 'A' | 'B'; stars: number | null; known: boolean; evidence: string }

type CompanyProfile = {
  name: string | null
  url: string | null
  size: string | null
  stage: string | null
  industry: string | null
  founded: string | null
  capital: string | null
  biz_status: string | null
  biz_type: string | null
  legal_person: string | null
  job_count: number | null
  boss_count: number | null
  intro: string | null
  address: string | null
  enriched_at: string | null
  failed_reason: string | null
}

type Job = {
  id: number
  title: string
  company: string
  company_key?: string | null
  url: string
  salary_text: string | null
  city: string
  district: string
  exp_req: string
  edu_req: string
  skills: string | null
  jd_text: string | null
  company_size: string | null
  company_stage: string | null
  company_industry: string | null
  company_intro: string | null
  welfare: string | null
  address: string | null
  detail_fetched_at: string | null
  platform: string
  first_seen_at: string
  last_seen_at: string
  score_total: number | null
  score_grade: string | null
  evidence_rate: number | null
  dims: string | null
  company_profile?: CompanyProfile | null
}

/** 五格星条：已知维度实心填充，未知维度虚线灰格 */
function StarBar({ stars }: { stars: number | null }) {
  const filled = stars ?? 0
  return (
    <div style={{ display: 'flex', gap: 3 }}>
      {[1, 2, 3, 4, 5].map((i) => {
        const on = stars !== null && filled >= i
        const half = stars !== null && !on && filled > i - 1
        return (
          <div
            key={i}
            style={{
              width: 26,
              height: 6,
              borderRadius: 3,
              background: on
                ? BRAND.primary
                : half
                  ? `linear-gradient(90deg, ${BRAND.primary} 50%, rgba(128,128,128,.18) 50%)`
                  : 'rgba(128,128,128,.18)',
              opacity: stars === null ? 0.45 : 1,
            }}
          />
        )
      })}
    </div>
  )
}

export default function JobDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [job, setJob] = useState<Job | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    client
      .get(`/jobs/${id}`)
      .then((data: any) => setJob(data))
      .finally(() => setLoading(false))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id])

  if (loading) {
    return (
      <div className="page" style={{ textAlign: 'center', paddingTop: 120 }}>
        <Spin />
      </div>
    )
  }

  if (!job) {
    return (
      <div className="page">
        <Empty description="岗位不存在" />
      </div>
    )
  }

  let dims: Record<string, Dim> = {}
  let redlines: string[] = []
  let flags: string[] = []
  if (job.dims) {
    try {
      const parsed = JSON.parse(job.dims)
      dims = parsed.dims || {}
      redlines = parsed.redlines || []
      flags = parsed.flags || []
    } catch {
      dims = {}
    }
  }

  const known = Object.values(dims).filter((d) => d.known).length
  const skills: string[] = (() => {
    try {
      return JSON.parse(job.skills || '[]')
    } catch {
      return []
    }
  })()
  const welfare: string[] = (() => {
    try {
      return JSON.parse(job.welfare || '[]')
    } catch {
      return []
    }
  })()
  const hasDetail = !!job.detail_fetched_at
  const comp = job.company_profile || null
  const compDone = !!comp?.enriched_at
  const bizRows: { k: string; v: string }[] = comp
    ? [
        { k: '成立时间', v: comp.founded || '' },
        { k: '注册资本', v: comp.capital || '' },
        { k: '经营状态', v: comp.biz_status || '' },
        { k: '企业类型', v: comp.biz_type || '' },
        { k: '法定代表人', v: comp.legal_person || '' },
      ].filter((r) => r.v)
    : []

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h2 style={{ marginBottom: 4 }}>{job.title}</h2>
          <p className="sub">
            {job.company_key ? (
              <Link to={`/companies/${encodeURIComponent(job.company_key)}`} style={{ color: 'inherit' }}>
                {job.company}
              </Link>
            ) : (
              job.company
            )}{' '}
            · {job.city}
            {job.district ? ` · ${job.district}` : ''} · 首次抓取 {job.first_seen_at}
          </p>
        </div>
        <Space>
          {job.url && (
            <Button icon={<ExportOutlined />} href={job.url} target="_blank">
              去原站
            </Button>
          )}
          <Button onClick={() => navigate('/jobs')}>返回清单</Button>
        </Space>
      </div>

      {redlines.length > 0 && (
        <Alert
          type="error"
          showIcon
          style={{ marginBottom: 16 }}
          message={`命中红线：${redlines.join('、')}`}
          description="红线一票否决，直接判 D 级，不参与分数排序。"
        />
      )}

      {flags.length > 0 && (
        <Alert
          type="warning"
          showIcon
          style={{ marginBottom: 16 }}
          message={flags.join('；')}
          description="薪资、公司可能都好看，但岗位方向不对，分数已封顶 C 级。"
        />
      )}

      <Row gutter={[16, 16]}>
        <Col xs={24} lg={8}>
          <Card>
            <div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
              <ScoreBadge grade={job.score_grade} score={job.score_total} size={64} />
              <div>
                <div style={{ fontSize: 13, opacity: 0.6 }}>综合评分</div>
                <div style={{ fontSize: 12, opacity: 0.5, marginTop: 4 }}>
                  {job.score_grade ? '十维加权，未知维度已重归一化' : '还没有评分，去岗位页点「重算评分」'}
                </div>
              </div>
            </div>
            <div style={{ marginTop: 18, fontSize: 13 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 8 }}>
                <Text type="secondary">证据覆盖率</Text>
                <span className="num" style={{ fontWeight: 600 }}>
                  {job.evidence_rate != null ? `${Math.round(job.evidence_rate * 100)}%` : '—'}
                </span>
              </div>
              <div style={{ height: 6, borderRadius: 3, background: 'rgba(128,128,128,.18)' }}>
                <div
                  style={{
                    height: 6,
                    borderRadius: 3,
                    width: `${Math.round((job.evidence_rate || 0) * 100)}%`,
                    background: BRAND.primary,
                  }}
                />
              </div>
              <div style={{ marginTop: 10, fontSize: 12, opacity: 0.55, lineHeight: 1.7 }}>
                {known}/10 维有据可依。覆盖率低说明分数只用了少量信息，
                {hasDetail ? (
                  <>
                    JD 已补全，缺的一般是「工作强度」这类页面没写的维度——没写就是没写，
                    <strong> 不会靠猜补分</strong>。
                  </>
                ) : (
                  <>
                    这条还没抓详情页，<strong>去岗位清单点「补全详情」</strong>能把 JD、公司规模、福利补进来。
                  </>
                )}
              </div>
            </div>
          </Card>

          <Card title="基本信息" style={{ marginTop: 16 }}>
            <Descriptions column={1} size="small" colon={false}>
              <Descriptions.Item label="薪资">{job.salary_text || '面议'}</Descriptions.Item>
              <Descriptions.Item label="经验要求">{job.exp_req || '—'}</Descriptions.Item>
              <Descriptions.Item label="学历要求">{job.edu_req || '—'}</Descriptions.Item>
              <Descriptions.Item label="平台">
                {({ boss: 'Boss直聘', zhaopin: '智联招聘', job51: '前程无忧', liepin: '猎聘' } as Record<string, string>)[
                  job.platform
                ] || job.platform}
              </Descriptions.Item>
              <Descriptions.Item label="最近见到">{job.last_seen_at}</Descriptions.Item>
            </Descriptions>
            {skills.length > 0 && (
              <div style={{ marginTop: 12 }}>
                <div style={{ fontSize: 12, opacity: 0.55, marginBottom: 6 }}>卡片标签</div>
                <Space size={4} wrap>
                  {skills.map((s) => (
                    <Tag key={s} bordered={false}>
                      {s}
                    </Tag>
                  ))}
                </Space>
              </div>
            )}
          </Card>
        </Col>

        <Col xs={24} lg={16}>
          <Card title="十维明细" extra={<Text type="secondary" style={{ fontSize: 12 }}>灰条 = 该维没有证据</Text>}>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
              {Object.entries(dims).map(([key, dim]) => (
                <div
                  key={key}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: 14,
                    padding: '11px 4px',
                    borderBottom: '1px solid rgba(128,128,128,.10)',
                  }}
                >
                  <Tag
                    bordered={false}
                    style={{
                      width: 26,
                      textAlign: 'center',
                      marginInlineEnd: 0,
                      background: dim.axis === 'A' ? 'rgba(42,111,104,.10)' : 'rgba(90,116,138,.10)',
                      color: dim.axis === 'A' ? BRAND.primary : '#4E6C82',
                      fontSize: 11,
                    }}
                  >
                    {dim.axis}
                  </Tag>
                  <div style={{ width: 84, fontSize: 13 }}>{dim.label}</div>
                  <StarBar stars={dim.stars} />
                  <div style={{ width: 44, fontSize: 12, opacity: 0.6 }} className="num">
                    {dim.stars == null ? '未知' : `${dim.stars.toFixed(1)}`}
                  </div>
                  <div style={{ flex: 1, fontSize: 12.5, opacity: 0.7, lineHeight: 1.6 }}>{dim.evidence}</div>
                </div>
              ))}
              {Object.keys(dims).length === 0 && <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="还没有评分明细" />}
            </div>
          </Card>
        </Col>
      </Row>

      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col xs={24} lg={14}>
          <Card
            title="职位描述"
            extra={
              hasDetail ? (
                <Text type="secondary" style={{ fontSize: 12 }}>
                  抓取于 {job.detail_fetched_at?.slice(5, 16)}
                </Text>
              ) : (
                <Tag bordered={false} color="warning">
                  未补全
                </Tag>
              )
            }
          >
            {job.jd_text ? (
              <div style={{ fontSize: 13, lineHeight: 1.95, whiteSpace: 'pre-wrap', opacity: 0.85 }}>
                {job.jd_text}
              </div>
            ) : (
              <Empty
                image={Empty.PRESENTED_IMAGE_SIMPLE}
                description={
                  <span style={{ fontSize: 13, opacity: 0.6 }}>
                    还没抓这条的详情页，回岗位清单点「补全详情」
                  </span>
                }
              />
            )}

            {welfare.length > 0 && (
              <div style={{ marginTop: 18, paddingTop: 14, borderTop: '1px solid rgba(128,128,128,.12)' }}>
                <div style={{ fontSize: 12, opacity: 0.55, marginBottom: 8 }}>福利待遇</div>
                <Space size={[6, 6]} wrap>
                  {welfare.map((w) => (
                    <Tag key={w} bordered={false} style={{ background: 'rgba(42,111,104,.08)', color: BRAND.primary }}>
                      {w}
                    </Tag>
                  ))}
                </Space>
              </div>
            )}
          </Card>
        </Col>

        <Col xs={24} lg={10}>
          <Card
            title="公司信息"
            extra={
              <Space size={2}>
                {(job.company_key || job.company) ? (
                  <Button
                    size="small"
                    type="text"
                    icon={<BankOutlined />}
                    onClick={() =>
                      navigate(`/companies/${encodeURIComponent(job.company_key || job.company || '')}`)
                    }
                  >
                    公司档案
                  </Button>
                ) : null}
                {comp?.url ? (
                  <Button size="small" type="text" icon={<ExportOutlined />} href={comp.url} target="_blank">
                    公司主页
                  </Button>
                ) : null}
              </Space>
            }
          >
            <Descriptions column={1} size="small" colon={false}>
              <Descriptions.Item label="规模">{job.company_size || comp?.size || '—'}</Descriptions.Item>
              <Descriptions.Item label="融资阶段">{job.company_stage || comp?.stage || '—'}</Descriptions.Item>
              <Descriptions.Item label="行业">{job.company_industry || comp?.industry || '—'}</Descriptions.Item>
              <Descriptions.Item label="在招职位">
                {comp?.job_count ? (
                  <span>
                    <span className="num" style={{ fontWeight: 600 }}>{comp.job_count}</span> 个
                    {comp.boss_count ? (
                      <Text type="secondary" style={{ fontSize: 12, marginLeft: 8 }}>
                        {comp.boss_count} 位招聘者
                      </Text>
                    ) : null}
                  </span>
                ) : (
                  '—'
                )}
              </Descriptions.Item>
              <Descriptions.Item label="工作地址">{job.address || `${job.city}${job.district ? ` · ${job.district}` : ''}`}</Descriptions.Item>
            </Descriptions>

            {bizRows.length > 0 && (
              <div style={{ marginTop: 12, paddingTop: 12, borderTop: '1px solid rgba(128,128,128,.12)' }}>
                <div style={{ fontSize: 12, opacity: 0.55, marginBottom: 8 }}>工商信息</div>
                <Descriptions column={1} size="small" colon={false}>
                  {bizRows.map((r) => (
                    <Descriptions.Item key={r.k} label={r.k}>
                      {r.k === '经营状态' ? (
                        <Tag bordered={false} color={/存续|在业|开业|正常/.test(r.v) ? 'green' : 'red'}>
                          {r.v}
                        </Tag>
                      ) : (
                        r.v
                      )}
                    </Descriptions.Item>
                  ))}
                </Descriptions>
              </div>
            )}

            {!compDone && (
              <div style={{ marginTop: 12, fontSize: 12, opacity: 0.5, lineHeight: 1.7 }}>
                {comp?.failed_reason
                  ? `公司主页没补上：${comp.failed_reason}`
                  : '还没补公司主页。回岗位清单点「补全公司」，能补工商信息与在招职位数。'}
              </div>
            )}

            {(job.company_intro || comp?.intro) ? (
              <div
                style={{
                  marginTop: 12,
                  paddingTop: 12,
                  borderTop: '1px solid rgba(128,128,128,.12)',
                  maxHeight: 220,
                  overflow: 'auto',
                  fontSize: 12.5,
                  lineHeight: 1.85,
                  opacity: 0.75,
                  whiteSpace: 'pre-wrap',
                }}
              >
                {job.company_intro || comp?.intro}
              </div>
            ) : (
              <div style={{ marginTop: 12, fontSize: 12, opacity: 0.5 }}>没有公司介绍（未补全详情）</div>
            )}
          </Card>
        </Col>
      </Row>
    </div>
  )
}