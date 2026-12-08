import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Alert,
  Button,
  Card,
  Col,
  Divider,
  Empty,
  Form,
  Input,
  InputNumber,
  Modal,
  Popconfirm,
  Row,
  Segmented,
  Select,
  Space,
  Statistic,
  Table,
  Tag,
  Tooltip,
  Typography,
  message,
} from 'antd'
import {
  DeleteOutlined,
  EditOutlined,
  PlusOutlined,
  ReloadOutlined,
  SwapOutlined,
  WarningOutlined,
} from '@ant-design/icons'
import ReactECharts from 'echarts-for-react'

import client from '../../api/client'
import { BRAND } from '../../theme'

const { Text, Paragraph } = Typography

const CITIES = ['重庆', '成都', '北京', '上海', '深圳', '广州', '杭州', '武汉', '南京', '西安', '苏州', '长沙', '郑州', '远程']
const SYSTEMS = [
  { value: 'double', label: '双休' },
  { value: 'bigsmall', label: '大小周' },
  { value: 'single', label: '单休' },
]
const MONTHS = [12, 13, 14, 15, 16]
const STATUSES = [
  { value: 'pending', label: '在考虑' },
  { value: 'accepted', label: '已接受' },
  { value: 'rejected', label: '已拒' },
]

type Calc = {
  annual_total: number
  annual_cash: number
  first_year: number
  equity_share: number
  work_days: number
  work_system_label: string
  weekly_hours: number
  onsite_hours_year: number
  commute_hours_year: number
  commute_share: number
  effective_hourly: number
  hourly_onsite: number
  monthly_effective: number
}

type Offer = {
  id: number
  job_id: number | null
  company: string
  title: string | null
  city: string | null
  base_monthly: number
  months_per_year: number
  bonus_year: number
  equity_year: number
  work_system: string
  overtime_hours: number
  commute_min: number
  remote_days: number
  probation_months: number
  probation_ratio: number
  status: string
  status_label?: string
  notes: string | null
  calc: Calc
  warnings: { level: string; text: string }[]
}

type Compare = {
  items: Offer[]
  best: Record<string, { id: number; company: string; value: number } | null>
  dimensions: string[]
  radar: { name: string; value: number[]; raw: number[] }[]
  notes: { level: string; text: string }[]
  caveat: string
}

const money = (value: number | null | undefined) =>
  value == null ? '—' : `¥${Math.round(value).toLocaleString('zh-CN')}`

const wan = (value: number | null | undefined) =>
  value == null ? '—' : `${(value / 10000).toFixed(1)} 万`

const SERIES_COLORS = [BRAND.primary, BRAND.warning, '#4E6C82', '#8A6B4E', '#7A5C8A']

export default function Offers() {
  const [offers, setOffers] = useState<Offer[]>([])
  const [loading, setLoading] = useState(false)
  const [selected, setSelected] = useState<number[]>([])
  const [compare, setCompare] = useState<Compare | null>(null)
  const [comparing, setComparing] = useState(false)

  const [open, setOpen] = useState(false)
  const [editing, setEditing] = useState<Offer | null>(null)
  const [saving, setSaving] = useState(false)
  const [form] = Form.useForm()

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const data: any = await client.get('/offers')
      setOffers(data.items || [])
      setSelected((prev) => prev.filter((id) => (data.items || []).some((o: Offer) => o.id === id)))
    } catch {
      /* 拦截器已提示 */
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  const runCompare = useCallback(async (ids: number[]) => {
    if (ids.length < 2) {
      setCompare(null)
      return
    }
    setComparing(true)
    try {
      const data: any = await client.get('/offers/compare', { params: { ids: ids.join(',') } })
      setCompare(data)
    } catch {
      setCompare(null)
    } finally {
      setComparing(false)
    }
  }, [])

  useEffect(() => {
    runCompare(selected)
  }, [selected, runCompare])

  const openCreate = () => {
    setEditing(null)
    form.setFieldsValue({
      company: '',
      title: '',
      city: '重庆',
      base_monthly: 20000,
      months_per_year: 13,
      bonus_year: 0,
      equity_year: 0,
      work_system: 'double',
      overtime_hours: 0,
      commute_min: 30,
      remote_days: 0,
      probation_months: 3,
      probation_ratio: 0.8,
      status: 'pending',
      notes: '',
    })
    setOpen(true)
  }

  const openEdit = (offer: Offer) => {
    setEditing(offer)
    form.setFieldsValue(offer)
    setOpen(true)
  }

  const submit = async () => {
    const values = await form.validateFields()
    setSaving(true)
    try {
      if (editing) {
        await client.put(`/offers/${editing.id}`, values)
        message.success('已保存')
      } else {
        const data: any = await client.post('/offers', values)
        message.success('Offer 已记下')
        setSelected((prev) => [...prev, data.id].slice(-5))
      }
      setOpen(false)
      load()
    } catch {
      /* 拦截器已提示 */
    } finally {
      setSaving(false)
    }
  }

  const remove = async (offer: Offer) => {
    try {
      await client.delete(`/offers/${offer.id}`)
      message.success('已删除')
      load()
    } catch {
      /* 拦截器已提示 */
    }
  }

  const toggleSelect = (id: number) => {
    setSelected((prev) => {
      if (prev.includes(id)) return prev.filter((x) => x !== id)
      if (prev.length >= 5) {
        message.warning('最多并排比 5 个')
        return prev
      }
      return [...prev, id]
    })
  }

  const radarOption = useMemo(() => {
    if (!compare) return null
    return {
      color: SERIES_COLORS,
      tooltip: { trigger: 'item' },
      legend: { bottom: 0, icon: 'circle', itemWidth: 8, itemHeight: 8, textStyle: { fontSize: 12 } },
      radar: {
        radius: '60%',
        center: ['50%', '44%'],
        splitNumber: 4,
        axisName: { color: '#8A9995', fontSize: 12 },
        splitLine: { lineStyle: { color: 'rgba(128,128,128,.18)' } },
        splitArea: { areaStyle: { color: ['rgba(42,111,104,.03)', 'rgba(42,111,104,.06)'] } },
        axisLine: { lineStyle: { color: 'rgba(128,128,128,.18)' } },
        indicator: compare.dimensions.map((name) => ({ name, max: 100 })),
      },
      series: [
        {
          type: 'radar',
          symbolSize: 4,
          data: compare.radar.map((item, index) => ({
            value: item.value,
            name: item.name,
            areaStyle: { opacity: 0.12 },
            lineStyle: { width: 2 },
            itemStyle: { color: SERIES_COLORS[index % SERIES_COLORS.length] },
          })),
        },
      ],
    }
  }, [compare])

  const rows = compare?.items?.length
    ? [
        { key: 'annual_total', label: '年现金（含股票）', strong: true, render: (o: Offer) => money(o.calc.annual_total) },
        { key: 'annual_cash', label: '其中纯现金', render: (o: Offer) => money(o.calc.annual_cash) },
        { key: 'first_year', label: '第一年到手', render: (o: Offer) => money(o.calc.first_year) },
        { key: 'base_monthly', label: '月薪 × 几薪', render: (o: Offer) => `${money(o.base_monthly)} × ${o.months_per_year}` },
        { key: 'effective_hourly', label: '有效时薪（含通勤）', strong: true, render: (o: Offer) => `${o.calc.effective_hourly} 元/时` },
        { key: 'hourly_onsite', label: '只算在场', render: (o: Offer) => `${o.calc.hourly_onsite} 元/时` },
        { key: 'monthly_effective', label: '折成月薪感受', render: (o: Offer) => money(o.calc.monthly_effective) },
        { key: 'work', label: '工作制 / 周工时', render: (o: Offer) => `${o.calc.work_system_label} · ${o.calc.weekly_hours} 小时` },
        { key: 'commute', label: '单程通勤', render: (o: Offer) => `${o.commute_min} 分钟` },
        { key: 'commute_year', label: '一年在路上', render: (o: Offer) => `${o.calc.commute_hours_year} 小时` },
        { key: 'remote', label: '每周远程', render: (o: Offer) => (o.remote_days ? `${o.remote_days} 天` : '无') },
        {
          key: 'probation',
          label: '试用期',
          render: (o: Offer) =>
            o.probation_months ? `${o.probation_months} 个月 · ${Math.round(o.probation_ratio * 100)}%` : '无',
        },
      ]
    : []

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h2>Offer 对比</h2>
          <p className="sub">
            把「月薪 × 几薪」折算成一年到底值多少，再折算成每小时值多少 · 加班和通勤都算进去
          </p>
        </div>
        <Space>
          <Button icon={<ReloadOutlined />} onClick={load} loading={loading}>
            刷新
          </Button>
          <Button type="primary" icon={<PlusOutlined />} onClick={openCreate}>
            记录一个 Offer
          </Button>
        </Space>
      </div>

      {!offers.length ? (
        <Card>
          <Empty
            image={Empty.PRESENTED_IMAGE_SIMPLE}
            description={<span style={{ fontSize: 13, opacity: 0.65 }}>还没有 Offer。收到口头 offer 也可以先记下来，方便横向比</span>}
          >
            <Button type="primary" icon={<PlusOutlined />} onClick={openCreate}>
              记录一个 Offer
            </Button>
          </Empty>
        </Card>
      ) : (
        <Row gutter={[16, 16]}>
          {offers.map((offer) => {
            const active = selected.includes(offer.id)
            return (
              <Col xs={24} md={12} xl={8} key={offer.id}>
                <Card
                  hoverable
                  onClick={() => toggleSelect(offer.id)}
                  style={{
                    cursor: 'pointer',
                    borderColor: active ? BRAND.primary : undefined,
                    borderWidth: active ? 1.5 : 1,
                    height: '100%',
                  }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 8 }}>
                    <div style={{ minWidth: 0 }}>
                      <Space size={6} wrap>
                        <Text strong style={{ fontSize: 15 }}>{offer.company}</Text>
                        {offer.status !== 'pending' && (
                          <Tag bordered={false} color={offer.status === 'accepted' ? 'success' : 'default'}>
                            {offer.status_label}
                          </Tag>
                        )}
                        {active && <Tag bordered={false} color="cyan">已选中</Tag>}
                      </Space>
                      <div style={{ fontSize: 12, opacity: 0.6, marginTop: 4 }}>
                        {[offer.title, offer.city].filter(Boolean).join(' · ') || '—'}
                      </div>
                    </div>
                    <Space size={2} onClick={(e) => e.stopPropagation()}>
                      <Tooltip title="编辑">
                        <Button size="small" type="text" icon={<EditOutlined />} onClick={() => openEdit(offer)} />
                      </Tooltip>
                      <Popconfirm title="删掉这条 Offer？" okText="删" cancelText="算了" onConfirm={() => remove(offer)}>
                        <Button size="small" type="text" danger icon={<DeleteOutlined />} />
                      </Popconfirm>
                    </Space>
                  </div>

                  <Row gutter={8} style={{ marginTop: 14 }}>
                    <Col span={12}>
                      <Statistic
                        title="年现金"
                        value={wan(offer.calc.annual_total)}
                        valueStyle={{ fontSize: 22, fontWeight: 650 }}
                      />
                    </Col>
                    <Col span={12}>
                      <Statistic
                        title="有效时薪"
                        value={offer.calc.effective_hourly}
                        suffix="元/时"
                        valueStyle={{ fontSize: 22, fontWeight: 650, color: BRAND.primary }}
                      />
                    </Col>
                  </Row>

                  <div style={{ marginTop: 10, fontSize: 12, opacity: 0.62, display: 'flex', gap: 12, flexWrap: 'wrap' }}>
                    <span>首年 {wan(offer.calc.first_year)}</span>
                    <span>{offer.calc.work_system_label}</span>
                    <span>通勤 {offer.commute_min} 分</span>
                    {offer.overtime_hours > 0 && <span>加班 {offer.overtime_hours}h/天</span>}
                  </div>

                  {!!offer.warnings.length && (
                    <>
                      <Divider style={{ margin: '12px 0 10px' }} />
                      <div style={{ fontSize: 12, color: BRAND.warning, display: 'flex', gap: 6 }}>
                        <WarningOutlined style={{ marginTop: 3 }} />
                        <span>{offer.warnings[0].text}</span>
                      </div>
                    </>
                  )}
                </Card>
              </Col>
            )
          })}
        </Row>
      )}

      {offers.length > 0 && (
        <Card
          style={{ marginTop: 16 }}
          title={
            <Space>
              <SwapOutlined style={{ color: BRAND.primary }} />
              并排对比
              <Text type="secondary" style={{ fontSize: 12, fontWeight: 400 }}>
                {selected.length < 2 ? '在卡片上点选 2~5 个' : `已选 ${selected.length} 个`}
              </Text>
            </Space>
          }
          extra={
            selected.length > 0 && (
              <Button size="small" onClick={() => setSelected([])}>
                清空选择
              </Button>
            )
          }
          loading={comparing}
        >
          {!compare ? (
            <Empty
              image={Empty.PRESENTED_IMAGE_SIMPLE}
              description={<span style={{ fontSize: 13, opacity: 0.6 }}>点选两个以上的 Offer，这里会给出折算后的雷达图和逐项对照</span>}
            />
          ) : (
            <>
              {compare.notes.map((note, i) => (
                <Alert
                  key={i}
                  type={note.level === 'warn' ? 'warning' : 'info'}
                  showIcon
                  style={{ marginBottom: 10 }}
                  message={note.text}
                />
              ))}

              <Row gutter={[16, 16]} style={{ marginTop: 4 }}>
                <Col xs={24} lg={9}>
                  <div style={{ height: 300 }}>
                    {radarOption && (
                      <ReactECharts
                        option={radarOption}
                        style={{ height: '100%', width: '100%' }}
                        notMerge
                        opts={{ renderer: 'svg' }}
                      />
                    )}
                  </div>
                </Col>
                <Col xs={24} lg={15}>
                  <Table
                    size="small"
                    pagination={false}
                    rowKey="key"
                    dataSource={rows}
                    columns={[
                      {
                        title: '指标',
                        dataIndex: 'label',
                        width: 148,
                        render: (text: string) => <Text style={{ fontSize: 12.5 }}>{text}</Text>,
                      },
                      ...compare.items.map((offer) => ({
                        title: (
                          <div>
                            <div style={{ fontSize: 13 }}>{offer.company}</div>
                            <div style={{ fontSize: 11, opacity: 0.55, fontWeight: 400 }}>{offer.title || ''}</div>
                          </div>
                        ),
                        key: `c${offer.id}`,
                        render: (_: unknown, row: any) => (
                          <span
                            className="num"
                            style={{
                              fontSize: 12.5,
                              fontWeight: row.strong ? 650 : 400,
                              color: row.strong ? BRAND.primary : undefined,
                              whiteSpace: 'nowrap',
                            }}
                          >
                            {row.render(offer)}
                          </span>
                        ),
                      })),
                    ]}
                  />
                </Col>
              </Row>

              <Paragraph type="secondary" style={{ fontSize: 12, marginTop: 12, marginBottom: 0 }}>
                {compare.caveat}
              </Paragraph>
            </>
          )}
        </Card>
      )}

      <Modal
        open={open}
        title={editing ? `编辑 · ${editing.company}` : '记录一个 Offer'}
        onCancel={() => setOpen(false)}
        onOk={submit}
        okText={editing ? '保存' : '记下'}
        confirmLoading={saving}
        width={620}
        destroyOnHidden
      >
        <Form form={form} layout="vertical" style={{ marginTop: 8 }}>
          <Row gutter={12}>
            <Col span={12}>
              <Form.Item name="company" label="公司" rules={[{ required: true, message: '填公司名' }]}>
                <Input placeholder="公司简称就行" allowClear />
              </Form.Item>
            </Col>
            <Col span={12}>
              <Form.Item name="title" label="岗位">
                <Input placeholder="测试开发工程师" allowClear />
              </Form.Item>
            </Col>
          </Row>

          <Row gutter={12}>
            <Col span={9}>
              <Form.Item name="base_monthly" label="月薪（税前）" rules={[{ required: true, message: '填月薪' }]}>
                <InputNumber min={0} step={1000} style={{ width: '100%' }} addonBefore="¥" />
              </Form.Item>
            </Col>
            <Col span={7}>
              <Form.Item name="months_per_year" label="几薪" tooltip="12 = 只有 12 个月；14 = 多两个月年终">
                <Select options={MONTHS.map((m) => ({ value: m, label: `${m} 薪` }))} />
              </Form.Item>
            </Col>
            <Col span={8}>
              <Form.Item name="city" label="城市">
                <Select options={CITIES.map((c) => ({ value: c, label: c }))} showSearch />
              </Form.Item>
            </Col>
          </Row>

          <Row gutter={12}>
            <Col span={12}>
              <Form.Item name="bonus_year" label="年终奖 / 签字费（额外，不含在几薪里）">
                <InputNumber min={0} step={5000} style={{ width: '100%' }} addonBefore="¥" />
              </Form.Item>
            </Col>
            <Col span={12}>
              <Form.Item
                name="equity_year"
                label="股票 / 期权（按年折算）"
                tooltip="不会当现金花，但会算进年包，同时单独标出现金比例"
              >
                <InputNumber min={0} step={10000} style={{ width: '100%' }} addonBefore="¥" />
              </Form.Item>
            </Col>
          </Row>

          <Form.Item name="work_system" label="工作制">
            <Segmented block options={SYSTEMS} />
          </Form.Item>

          <Row gutter={12}>
            <Col span={8}>
              <Form.Item name="overtime_hours" label="日均加班（小时）" tooltip="只算常态，别按最忙那周填">
                <InputNumber min={0} max={12} step={0.5} style={{ width: '100%' }} />
              </Form.Item>
            </Col>
            <Col span={8}>
              <Form.Item name="commute_min" label="单程通勤（分钟）">
                <InputNumber min={0} max={240} step={5} style={{ width: '100%' }} />
              </Form.Item>
            </Col>
            <Col span={8}>
              <Form.Item name="remote_days" label="每周远程（天）">
                <InputNumber min={0} max={5} style={{ width: '100%' }} />
              </Form.Item>
            </Col>
          </Row>

          <Row gutter={12}>
            <Col span={8}>
              <Form.Item name="probation_months" label="试用期（月）">
                <InputNumber min={0} max={12} style={{ width: '100%' }} />
              </Form.Item>
            </Col>
            <Col span={8}>
              <Form.Item name="probation_ratio" label="试用期工资比例" tooltip="0.8 就是八折">
                <InputNumber min={0.5} max={1} step={0.05} style={{ width: '100%' }} />
              </Form.Item>
            </Col>
            <Col span={8}>
              <Form.Item name="status" label="状态">
                <Select options={STATUSES} />
              </Form.Item>
            </Col>
          </Row>

          <Form.Item name="notes" label="备注">
            <Input.TextArea rows={2} placeholder="口头承诺、福利、团队情况…随手记，比事后回忆靠谱" />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  )
}