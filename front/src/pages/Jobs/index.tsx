import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Button,
  Card,
  Col,
  Empty,
  Input,
  Progress,
  Row,
  Segmented,
  Select,
  Space,
  Table,
  Tag,
  Tooltip,
  Typography,
  message,
} from 'antd'
import { BankOutlined, CloudDownloadOutlined, FileSearchOutlined, LoginOutlined, ReloadOutlined, SearchOutlined } from '@ant-design/icons'
import type { ColumnsType } from 'antd/es/table'
import client from '../../api/client'
import ScoreBadge from '../../components/ScoreBadge'
import { BRAND } from '../../theme'

const { Text } = Typography

const CITIES = ['全国', '重庆', '成都', '北京', '上海', '深圳', '广州', '杭州', '武汉', '南京', '西安', '苏州', '长沙', '郑州']
const LIMITS = [20, 50, 100, 200]

const PLATFORM_LABEL: Record<string, string> = {
  boss: 'Boss直聘',
  zhaopin: '智联招聘',
  job51: '前程无忧',
  liepin: '猎聘',
}

const PLATFORMS = [
  { value: 'boss', label: 'Boss直聘' },
  { value: 'zhaopin', label: '智联招聘' },
  { value: 'job51', label: '前程无忧' },
  { value: 'liepin', label: '猎聘' },
]

type JobRow = {
  id: number
  platform: string
  title: string
  company: string
  company_key: string | null
  salary_text: string | null
  salary_min: number | null
  salary_max: number | null
  salary_months: number | null
  city: string
  district: string
  exp_req: string
  edu_req: string
  first_seen_at: string
  score_total: number | null
  score_grade: string | null
  evidence_rate: number | null
  dup_count: number
  detail_fetched_at: string | null
}

type Task = {
  id: number
  type: string
  status: 'pending' | 'running' | 'success' | 'failed'
  progress: number
  message: string
  error?: string | null
}

function salaryOf(row: JobRow) {
  if (row.salary_text) return row.salary_text
  if (row.salary_min && row.salary_max) return `${Math.round(row.salary_min / 1000)}-${Math.round(row.salary_max / 1000)}K`
  if (row.salary_min) return `${Math.round(row.salary_min / 1000)}K 起`
  return '面议'
}

export default function Jobs() {
  const [platform, setPlatform] = useState('boss')
  const [keyword, setKeyword] = useState('python')
  const [city, setCity] = useState('重庆')
  const [limit, setLimit] = useState(50)
  const [detailLimit, setDetailLimit] = useState(20)
  const [pending, setPending] = useState<{ done: number; total: number; pending: number } | null>(null)
  const [companyLimit, setCompanyLimit] = useState(10)
  const [companyProgress, setCompanyProgress] = useState<{ done: number; total: number; pending: number; failed?: number } | null>(null)

  const [task, setTask] = useState<Task | null>(null)
  const [starting, setStarting] = useState(false)

  const [rows, setRows] = useState<JobRow[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [size, setSize] = useState(20)
  const [loading, setLoading] = useState(false)
  const [sort, setSort] = useState<'score' | 'time'>('score')

  const timer = useRef<number | null>(null)

  const loadJobs = useCallback(
    async (p = page, s = size, order = sort) => {
      setLoading(true)
      try {
        const data: any = await client.get('/jobs', { params: { page: p, size: s, sort: order } })
        setRows(data.items || [])
        setTotal(data.total || 0)
      } finally {
        setLoading(false)
      }
    },
    [page, size, sort],
  )

  const loadPending = useCallback(async () => {
    try {
      const data: any = await client.get('/collect/pending', { params: { platform } })
      setPending(data)
    } catch {
      /* 只是辅助信息，失败不打扰 */
    }
    try {
      const data: any = await client.get('/collect/company/pending')
      setCompanyProgress(data)
    } catch {
      /* 同上 */
    }
  }, [platform])

  useEffect(() => {
    loadJobs(1, size)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // 切换平台要重算「待补详情」的条数，否则进度条还停在上一个平台
  useEffect(() => {
    loadPending()
  }, [loadPending])

  // 任务轮询：1.2s 一次，结束就停
  useEffect(() => {
    if (!task || task.status === 'success' || task.status === 'failed') return
    timer.current = window.setInterval(async () => {
      try {
        const next: any = await client.get(`/collect/tasks/${task.id}`)
        setTask(next)
        if (next.status === 'success') {
          message.success(next.message || '采集完成')
          setPage(1)
          loadJobs(1, size)
          loadPending()
        } else if (next.status === 'failed') {
          message.error(next.message || '任务失败')
          loadJobs(page, size)
          loadPending()
        }
      } catch {
        /* 拦截器已提示 */
      }
    }, 1200)
    return () => {
      if (timer.current) window.clearInterval(timer.current)
    }
  }, [task, size, loadJobs])

  const startTask = async (url: string, payload: any, failText: string) => {
    setStarting(true)
    try {
      const data: any = await client.post(url, payload)
      const detail: any = await client.get(`/collect/tasks/${data.task_id}`)
      setTask(detail)
      if (data.queued) message.info('已有任务在跑，你的任务已排队')
      return true
    } catch {
      message.error(failText)
      return false
    } finally {
      setStarting(false)
    }
  }

  const onLogin = () => startTask('/collect/login', { platform }, '无法启动登录')

  const onCollect = () => {
    if (!keyword.trim()) {
      message.warning('先填关键词')
      return
    }
    startTask(
      '/collect/start',
      { platform, keyword: keyword.trim(), city, limit },
      '无法启动采集',
    )
  }

  const running = !!task && (task.status === 'pending' || task.status === 'running')

  const onDetail = () => startTask('/collect/detail', { platform, limit: detailLimit }, '无法启动详情补全')

  const onCompany = () =>
    startTask('/collect/company', { platform: 'boss', limit: companyLimit }, '无法启动公司主页补全')

  const [recalcing, setRecalcing] = useState(false)
  const recalc = async () => {
    setRecalcing(true)
    try {
      const data: any = await client.post('/scores/recalc', {})
      message.success(
        `重算完成：${data.scored} 条，均分 ${data.avg_total}，覆盖率 ${Math.round((data.avg_evidence || 0) * 100)}%`,
      )
      loadJobs(page, size)
    } finally {
      setRecalcing(false)
    }
  }

  const columns: ColumnsType<JobRow> = [
    {
      title: '评级',
      width: 104,
      render: (_, row) =>
        row.score_grade ? (
          <ScoreBadge grade={row.score_grade} score={row.score_total} size={30} />
        ) : (
          <Text type="secondary" style={{ fontSize: 12 }}>未评分</Text>
        ),
    },
    {
      title: '岗位',
      dataIndex: 'title',
      render: (_, row) => (
        <div style={{ minWidth: 0 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <Link to={`/jobs/${row.id}`} style={{ fontWeight: 600, fontSize: 13.5 }}>
              {row.title}
            </Link>
            {row.dup_count > 1 && (
              <Tag bordered={false} style={{ fontSize: 11, marginInlineEnd: 0 }}>
                另 {row.dup_count - 1} 个在招
              </Tag>
            )}
          </div>
          <div style={{ fontSize: 12, opacity: 0.6, marginTop: 4 }}>
            {row.company_key ? (
              <Link to={`/companies/${encodeURIComponent(row.company_key)}`} style={{ color: 'inherit' }}>
                {row.company}
              </Link>
            ) : (
              row.company
            )}
            <span style={{ margin: '0 6px', opacity: 0.5 }}>·</span>
            {row.city}
            {row.district ? `·${row.district}` : ''}
            <span style={{ margin: '0 6px', opacity: 0.5 }}>·</span>
            {row.exp_req || '经验不限'}
            {row.edu_req ? ` / ${row.edu_req}` : ''}
            {row.detail_fetched_at && (
              <>
                <span style={{ margin: '0 6px', opacity: 0.5 }}>·</span>
                <span style={{ color: BRAND.primary }}>含 JD</span>
              </>
            )}
          </div>
        </div>
      ),
    },
    {
      title: '薪资',
      dataIndex: 'salary_text',
      width: 150,
      render: (_, row) => (
        <span className="num" style={{ color: BRAND.primary, fontWeight: 600, whiteSpace: 'nowrap' }}>
          {salaryOf(row)}
        </span>
      ),
    },
    {
      title: '平台',
      dataIndex: 'platform',
      width: 96,
      render: (v) => <Tag color="cyan">{PLATFORM_LABEL[v] || v}</Tag>,
    },
    {
      title: '抓取时间',
      dataIndex: 'first_seen_at',
      width: 112,
      render: (v) => (
        <Text type="secondary" className="num" style={{ fontSize: 12 }}>
          {v ? v.slice(5, 16) : '—'}
        </Text>
      ),
    },
  ]

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h2>岗位采集</h2>
          <p className="sub">M3 · Boss / 智联 / 前程无忧 / 猎聘 四平台采集，十维打分与证据都存本机</p>
        </div>
      </div>

      <Card style={{ marginBottom: 16 }}>
        <div style={{ marginBottom: 16, display: 'flex', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
          <Segmented
            value={platform}
            onChange={(v) => setPlatform(v as string)}
            options={PLATFORMS}
          />
          <Text style={{ fontSize: 12, opacity: 0.6 }}>
            {platform === 'zhaopin'
              ? '智联列表页自带完整 JD，采完不用再补详情'
              : platform === 'boss'
                ? 'Boss 有字体反爬，列表薪资由本地字库还原'
                : '列表只有摘要，JD 需要补详情'}
          </Text>
        </div>
        <Row gutter={[16, 12]} align="bottom">
          <Col xs={24} md={8}>
            <div style={{ fontSize: 12, opacity: 0.6, marginBottom: 6 }}>搜索关键词</div>
            <Input
              value={keyword}
              onChange={(e) => setKeyword(e.target.value)}
              onPressEnter={onCollect}
              placeholder="例如 python / 数据分析"
              prefix={<SearchOutlined style={{ opacity: 0.4 }} />}
              allowClear
            />
          </Col>
          <Col xs={12} md={5}>
            <div style={{ fontSize: 12, opacity: 0.6, marginBottom: 6 }}>城市</div>
            <Select value={city} onChange={setCity} style={{ width: '100%' }} options={CITIES.map((c) => ({ value: c, label: c }))} />
          </Col>
          <Col xs={12} md={4}>
            <div style={{ fontSize: 12, opacity: 0.6, marginBottom: 6 }}>最多抓取</div>
            <Select value={limit} onChange={setLimit} style={{ width: '100%' }} options={LIMITS.map((n) => ({ value: n, label: `${n} 条` }))} />
          </Col>
          <Col xs={24} md={7}>
            <Space>
              <Tooltip title="首次使用先扫码登录，登录态会保存在本地浏览器目录（四个平台共用一个 profile）">
                <Button icon={<LoginOutlined />} onClick={onLogin} disabled={starting}>
                  登录 {PLATFORM_LABEL[platform]}
                </Button>
              </Tooltip>
              <Button type="primary" icon={<CloudDownloadOutlined />} onClick={onCollect} loading={starting} disabled={running}>
                开始采集
              </Button>
            </Space>
          </Col>
        </Row>

        <div
          style={{
            marginTop: 16,
            paddingTop: 14,
            borderTop: '1px solid rgba(128,128,128,.12)',
            display: 'flex',
            alignItems: 'center',
            gap: 10,
            flexWrap: 'wrap',
          }}
        >
          <Button
            icon={<FileSearchOutlined />}
            onClick={onDetail}
            disabled={running || !pending?.pending}
            loading={starting}
          >
            补全详情
          </Button>
          <Select
            size="small"
            value={detailLimit}
            onChange={setDetailLimit}
            style={{ width: 92 }}
            options={[10, 20, 50].map((n) => ({ value: n, label: `${n} 条` }))}
          />
          <Text style={{ fontSize: 12, opacity: 0.6 }}>
            打开详情页补 JD / 公司规模 / 福利，条间随机等 3~6 秒避开风控 · 已补{' '}
            <span className="num" style={{ opacity: 1, fontWeight: 600 }}>
              {pending?.done ?? 0}/{pending?.total ?? 0}
            </span>
          </Text>
        </div>

        <div
          style={{
            marginTop: 12,
            paddingTop: 12,
            borderTop: '1px dashed rgba(128,128,128,.16)',
            display: 'flex',
            alignItems: 'center',
            gap: 10,
            flexWrap: 'wrap',
          }}
        >
          <Tooltip
            title={
              platform === 'boss'
                ? '只补「公司稳定性 / 团队资源」。公司主页只有简介和招聘职位，没有员工评价，补不了工作强度'
                : '公司主页补全目前只实现了 Boss，其它平台的公司页结构还没摸'
            }
          >
            <Button
              icon={<BankOutlined />}
              onClick={onCompany}
              disabled={running || !companyProgress?.pending || platform !== 'boss'}
              loading={starting}
            >
              补全公司
            </Button>
          </Tooltip>
          <Select
            size="small"
            value={companyLimit}
            onChange={setCompanyLimit}
            style={{ width: 92 }}
            options={[5, 10, 20].map((n) => ({ value: n, label: `${n} 家` }))}
          />
          <Text style={{ fontSize: 12, opacity: 0.6 }}>
            补工商信息与在招职位数，缺链接的会先翻一次岗位页 · 已补{' '}
            <span className="num" style={{ opacity: 1, fontWeight: 600 }}>
              {companyProgress?.done ?? 0}/{companyProgress?.total ?? 0}
            </span>
            {!!companyProgress?.failed && (
              <span style={{ marginLeft: 6 }}>（{companyProgress.failed} 家代招或名对不上，跳过）</span>
            )}
          </Text>
        </div>

        {task && (
          <div style={{ marginTop: 18 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 6 }}>
              <Text style={{ fontSize: 13 }}>
                {task.type === 'login' ? '登录任务' : task.type === 'detail' ? '详情补全' : task.type === 'company' ? '公司补全' : '采集任务'} #{task.id}
                <span style={{ marginLeft: 8, opacity: 0.6 }}>{task.message}</span>
              </Text>
              <Tag
                bordered={false}
                color={task.status === 'success' ? 'success' : task.status === 'failed' ? 'error' : 'processing'}
              >
                {task.status === 'pending' ? '排队中' : task.status === 'running' ? '进行中' : task.status === 'success' ? '已完成' : '失败'}
              </Tag>
            </div>
            <Progress
              percent={task.progress}
              status={task.status === 'failed' ? 'exception' : task.status === 'success' ? 'success' : 'active'}
              strokeColor={task.status === 'failed' ? undefined : BRAND.primary}
              size={['100%', 8]}
            />
            {task.status === 'failed' && task.error && (
              <pre style={{ marginTop: 10, marginBottom: 0, maxHeight: 120, overflow: 'auto', fontSize: 12, opacity: 0.7, whiteSpace: 'pre-wrap' }}>
                {task.error}
              </pre>
            )}
          </div>
        )}
      </Card>

      <Card
        title={`已采集 ${total} 条`}
        extra={
          <Space>
            <Segmented
              size="small"
              value={sort}
              onChange={(v) => {
                const next = v as 'score' | 'time'
                setSort(next)
                setPage(1)
                loadJobs(1, size, next)
              }}
              options={[
                { value: 'score', label: '按评分' },
                { value: 'time', label: '按抓取时间' },
              ]}
            />
            <Button size="small" loading={recalcing} onClick={recalc}>
              重算评分
            </Button>
            <Button size="small" icon={<ReloadOutlined />} onClick={() => loadJobs(page, size)} loading={loading}>
              刷新
            </Button>
          </Space>
        }
        styles={{ body: { padding: 0 } }}
      >
        <Table<JobRow>
          rowKey="id"
          columns={columns}
          dataSource={rows}
          loading={loading}
          size="middle"
          locale={{
            emptyText: (
              <Empty
                image={Empty.PRESENTED_IMAGE_SIMPLE}
                description={
                  <span style={{ fontSize: 13, opacity: 0.6 }}>
                    还没有数据。点「登录 Boss」扫码，再点「开始采集」
                  </span>
                }
              />
            ),
          }}
          pagination={{
            current: page,
            pageSize: size,
            total,
            showSizeChanger: true,
            pageSizeOptions: [20, 50, 100],
            showTotal: (t) => `共 ${t} 条`,
            onChange: (p, s) => {
              setPage(p)
              setSize(s)
              loadJobs(p, s)
            },
          }}
        />
      </Card>
    </div>
  )
}