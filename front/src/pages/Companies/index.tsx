import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import {
  Button,
  Card,
  Empty,
  Input,
  Modal,
  Segmented,
  Select,
  Space,
  Switch,
  Table,
  Tag,
  Tooltip,
  Typography,
  message,
} from 'antd'
import { SearchOutlined, SwapOutlined } from '@ant-design/icons'
import type { ColumnsType } from 'antd/es/table'
import client from '../../api/client'
import ScoreBadge from '../../components/ScoreBadge'
import { BRAND } from '../../theme'

const { Text } = Typography

type Company = {
  key: string
  name: string
  industry: string | null
  size: string | null
  stage: string | null
  founded: string | null
  capital: string | null
  biz_status: string | null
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
  skills: { name: string; count: number }[]
}

type Summary = {
  companies: number
  enriched: number
  failed: number
  avg_best: number | null
  industries: { name: string; count: number }[]
}

const SORTS = [
  { value: 'score', label: '最高分' },
  { value: 'salary', label: '薪资中位' },
  { value: 'jobs', label: '在招岗位' },
  { value: 'name', label: '名称' },
]

function money(v: number | null) {
  if (!v) return '—'
  return `${Math.round(v / 1000)}K`
}

// 融资只做轻量提示：上市/后期轮次偏绿，早期偏蓝，未融资保持中性
function stageColor(stage: string) {
  if (/已上市|战略融资/.test(stage)) return 'green'
  if (/[C-D]轮/.test(stage)) return 'blue'
  if (/[A-B]轮|天使/.test(stage)) return 'geekblue'
  return undefined
}

export default function Companies() {
  const [keyword, setKeyword] = useState('')
  const [industry, setIndustry] = useState<string | undefined>()
  const [sort, setSort] = useState('score')
  const [onlyEnriched, setOnlyEnriched] = useState(false)

  const [rows, setRows] = useState<Company[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [size, setSize] = useState(20)
  const [loading, setLoading] = useState(false)
  const [summary, setSummary] = useState<Summary | null>(null)

  const [picked, setPicked] = useState<string[]>([])
  const [comparing, setComparing] = useState(false)
  const [compareData, setCompareData] = useState<any | null>(null)
  const [searchParams] = useSearchParams()

  // 从公司档案点「加入对比」会带 ?pick= 过来，先把这家勾上
  useEffect(() => {
    const pick = searchParams.get('pick')
    if (pick) setPicked([pick])
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const load = useCallback(
    async (p = page, s = size, order = sort) => {
      setLoading(true)
      try {
        const data: any = await client.get('/companies', {
          params: {
            page: p,
            size: s,
            sort: order,
            q: keyword.trim() || undefined,
            industry: industry || undefined,
            enriched: onlyEnriched ? 1 : undefined,
          },
        })
        setRows(data.items || [])
        setTotal(data.total || 0)
        setSummary(data.summary || null)
      } finally {
        setLoading(false)
      }
    },
    [page, size, sort, keyword, industry, onlyEnriched],
  )

  useEffect(() => {
    load(1, size)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // 行业 / 只看有工商资料变化后重新拉：直接用刚更新过的 state，避免闭包拿到旧值
  useEffect(() => {
    load(1, size)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [industry, onlyEnriched])

  const search = () => {
    setPage(1)
    load(1, size)
  }

  const openCompare = async () => {
    setComparing(true)
    try {
      const data: any = await client.get('/companies/compare', {
        params: { keys: picked.join(',') },
      })
      setCompareData(data)
    } catch {
      message.error('对比失败了，稍后再试')
    } finally {
      setComparing(false)
    }
  }

  const columns: ColumnsType<Company> = [
    {
      title: '公司',
      dataIndex: 'name',
      render: (_, row) => (
        <div style={{ minWidth: 0 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <Link to={`/companies/${encodeURIComponent(row.key)}`} style={{ fontWeight: 600, fontSize: 13.5 }}>
              {row.name}
            </Link>
            {!row.enriched_at && (
              <Tooltip title={row.failed_reason || '还没补公司主页'}>
                <Tag bordered={false} color="warning" style={{ fontSize: 11, marginInlineEnd: 0 }}>
                  未补全
                </Tag>
              </Tooltip>
            )}
          </div>
          <div style={{ fontSize: 12, opacity: 0.6, marginTop: 4 }}>
            {row.industry || '行业未知'}
            <span style={{ margin: '0 6px', opacity: 0.5 }}>·</span>
            {row.active_jobs} 个在招
            {row.boss_job_count ? ` · 主页 ${row.boss_job_count} 个职位` : ''}
          </div>
        </div>
      ),
    },
    {
      title: '最高分',
      width: 108,
      render: (_, row) =>
        row.best_grade ? (
          <ScoreBadge grade={row.best_grade} score={row.best_score} size={30} />
        ) : (
          <Text type="secondary" style={{ fontSize: 12 }}>
            未评分
          </Text>
        ),
    },
    {
      title: '平均分',
      width: 78,
      render: (_, row) => (
        <span className="num" style={{ fontSize: 13 }}>
          {row.avg_score ?? '—'}
        </span>
      ),
    },
    {
      title: '薪资中位',
      width: 96,
      render: (_, row) => (
        <span className="num" style={{ color: BRAND.primary, fontWeight: 600, whiteSpace: 'nowrap' }}>
          {money(row.salary_p50)}
        </span>
      ),
    },
    {
      title: '规模',
      dataIndex: 'size',
      width: 128,
      render: (v) => v || <Text type="secondary">—</Text>,
    },
    {
      title: '融资',
      dataIndex: 'stage',
      width: 96,
      render: (v) => (v ? <Tag bordered={false} color={stageColor(v)}>{v}</Tag> : <Text type="secondary">—</Text>),
    },
  ]

  const compareRows = useMemo(() => {
    if (!compareData) return []
    const cs: any[] = compareData.companies || []
    const field = (label: string, pick: (c: any) => any) => ({
      key: label,
      label,
      values: cs.map((c) => {
        const v = pick(c)
        return v === null || v === undefined || v === '' ? '—' : v
      }),
    })
    return [
      field('最高分', (c) => (c.best_score == null ? '' : `${c.best_score} ${c.best_grade || ''}`)),
      field('平均分', (c) => c.avg_score),
      field('在招岗位', (c) => `${c.active_jobs} / 共 ${c.jobs}`),
      field('薪资中位', (c) => (c.salary_p50 ? `${Math.round(c.salary_p50 / 1000)}K` : '')),
      field('岗位区间', (c) =>
        c.salary_min && c.salary_max
          ? `${Math.round(c.salary_min / 1000)}-${Math.round(c.salary_max / 1000)}K`
          : '',
      ),
      field('规模', (c) => c.size),
      field('融资阶段', (c) => c.stage),
      field('行业', (c) => c.industry),
      field('成立时间', (c) => c.founded),
      field('注册资本', (c) => c.capital),
      field('经营状态', (c) => c.biz_status),
      field('法定代表人', (c) => c.legal_person),
      field('招聘者', (c) => (c.boss_count ? `${c.boss_count} 位` : '')),
      field('岗位示例', (c) => (c.job_samples || []).join('、')),
    ]
  }, [compareData])

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h2>公司</h2>
          <p className="sub">
            M2.7 · 按公司看：工商底子 + 在招岗位 + 评分，可勾选 2~4 家并排对比
          </p>
        </div>
        <Space>
          <Tooltip title={picked.length < 2 ? '先在左边勾选 2~4 家' : '并排看工商、薪资与评分'}>
            <Button
              type="primary"
              icon={<SwapOutlined />}
              disabled={picked.length < 2}
              loading={comparing}
              onClick={openCompare}
            >
              对比选中 {picked.length ? `(${picked.length})` : ''}
            </Button>
          </Tooltip>
        </Space>
      </div>

      {summary && (
        <Space size={24} style={{ marginBottom: 14, flexWrap: 'wrap' }}>
          <Text type="secondary" style={{ fontSize: 12.5 }}>
            共 <span className="num" style={{ color: BRAND.primary, fontWeight: 600 }}>{summary.companies}</span> 家
          </Text>
          <Text type="secondary" style={{ fontSize: 12.5 }}>
            已补公司主页 <span className="num" style={{ fontWeight: 600 }}>{summary.enriched}</span>
            {summary.failed ? ` · ${summary.failed} 家补不了` : ''}
          </Text>
          <Text type="secondary" style={{ fontSize: 12.5 }}>
            平均最高分 <span className="num" style={{ fontWeight: 600 }}>{summary.avg_best ?? '—'}</span>
          </Text>
        </Space>
      )}

      <Card styles={{ body: { padding: 0 } }}>
        <div style={{ padding: '14px 16px', display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'center' }}>
          <Input
            value={keyword}
            onChange={(e) => setKeyword(e.target.value)}
            onPressEnter={search}
            placeholder="搜公司名"
            prefix={<SearchOutlined style={{ opacity: 0.4 }} />}
            allowClear
            style={{ width: 220 }}
          />
          <Select
            value={industry}
            onChange={(v) => {
              setIndustry(v)
              setPage(1)
            }}
            placeholder="全部行业"
            allowClear
            style={{ width: 168 }}
            options={(summary?.industries || []).map((i) => ({
              value: i.name,
              label: `${i.name} (${i.count})`,
            }))}
          />
          <Button onClick={search}>查询</Button>
          <span style={{ flex: 1 }} />
          <Segmented
            size="small"
            value={sort}
            onChange={(v) => {
              const next = String(v)
              setSort(next)
              setPage(1)
              load(1, size, next)
            }}
            options={SORTS}
          />
          <Space size={6}>
            <Switch size="small" checked={onlyEnriched} onChange={(v) => { setOnlyEnriched(v); setPage(1) }} />
            <Text style={{ fontSize: 12, opacity: 0.6 }}>只看有工商资料</Text>
          </Space>
        </div>

        <Table<Company>
          rowKey="key"
          columns={columns}
          dataSource={rows}
          loading={loading}
          size="middle"
          rowSelection={{
            selectedRowKeys: picked,
            onChange: (keys) => {
              if (keys.length > 4) {
                message.warning('最多同时对比 4 家')
                return
              }
              setPicked(keys as string[])
            },
            getCheckboxProps: (row) => ({
              disabled: picked.length >= 4 && !picked.includes(row.key),
            }),
          }}
          locale={{
            emptyText: (
              <Empty
                image={Empty.PRESENTED_IMAGE_SIMPLE}
                description={<span style={{ fontSize: 13, opacity: 0.6 }}>没有匹配的公司</span>}
              />
            ),
          }}
          pagination={{
            current: page,
            pageSize: size,
            total,
            showSizeChanger: true,
            pageSizeOptions: [20, 50, 100],
            showTotal: (t) => `共 ${t} 家`,
            onChange: (p, s) => {
              setPage(p)
              setSize(s)
              load(p, s)
            },
          }}
        />
      </Card>

      <Modal
        open={!!compareData}
        onCancel={() => setCompareData(null)}
        footer={null}
        width={Math.min(1180, 320 * Math.max(2, compareData?.companies?.length || 2))}
        title="公司对比"
        destroyOnClose
      >
        {compareData && (
          <>
            <div style={{ display: 'flex', gap: 12, marginBottom: 16, flexWrap: 'wrap' }}>
              {(compareData.companies || []).map((c: any) => (
                <div
                  key={c.key}
                  style={{
                    flex: '1 1 220px',
                    padding: '12px 14px',
                    border: '1px solid rgba(128,128,128,.16)',
                    borderRadius: 10,
                  }}
                >
                  <div style={{ fontWeight: 600, fontSize: 14 }}>{c.name}</div>
                  <div style={{ fontSize: 12, opacity: 0.6, marginTop: 4 }}>
                    {c.industry || '行业未知'} · {c.size || '规模未知'}
                  </div>
                  <div style={{ marginTop: 10, display: 'flex', alignItems: 'center', gap: 10 }}>
                    <ScoreBadge grade={c.best_grade} score={c.best_score} size={34} />
                    <Text type="secondary" style={{ fontSize: 12 }}>
                      最高分 · 平均 {c.avg_score ?? '—'}
                    </Text>
                  </div>
                </div>
              ))}
            </div>

            <Table
              size="small"
              pagination={false}
              rowKey="key"
              columns={[
                { title: '维度', dataIndex: 'label', width: 110 },
                ...(compareData.companies || []).map((c: any, i: number) => ({
                  title: c.name,
                  render: (_: any, row: any) => (
                    <span style={{ fontSize: 12.5 }}>{row.values[i]}</span>
                  ),
                })),
              ]}
              dataSource={compareRows}
            />

            {(compareData.shared_skills || []).length > 0 && (
              <div style={{ marginTop: 16 }}>
                <div style={{ fontSize: 12, opacity: 0.55, marginBottom: 8 }}>共同技能</div>
                <Space size={[6, 6]} wrap>
                  {(compareData.shared_skills || []).map((s: string) => (
                    <Tag key={s} bordered={false} style={{ background: 'rgba(42,111,104,.08)', color: BRAND.primary }}>
                      {s}
                    </Tag>
                  ))}
                </Space>
              </div>
            )}
            <div style={{ marginTop: 14, fontSize: 12, opacity: 0.5 }}>
              对比只做并排陈列，不做加权合成 —— 权重是主观的，摆出来自己判断。
            </div>
          </>
        )}
      </Modal>
    </div>
  )
}