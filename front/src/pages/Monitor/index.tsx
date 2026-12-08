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
import {
  BellOutlined,
  CheckCircleOutlined,
  DeleteOutlined,
  EditOutlined,
  PauseCircleOutlined,
  PlayCircleOutlined,
  PlusOutlined,
  ReloadOutlined,
  SendOutlined,
  ThunderboltOutlined,
  WarningOutlined,
} from '@ant-design/icons'
import type { ColumnsType } from 'antd/es/table'

import client from '../../api/client'
import { BRAND, GRADE_COLOR } from '../../theme'

const { Text, Paragraph } = Typography

const PLATFORM_LABEL: Record<string, string> = {
  boss: 'Boss直聘',
  zhaopin: '智联招聘',
  job51: '前程无忧',
  liepin: '猎聘',
}

const PLATFORMS = Object.entries(PLATFORM_LABEL).map(([value, label]) => ({ value, label }))
const CITIES = ['全国', '重庆', '成都', '北京', '上海', '深圳', '广州', '杭州', '武汉', '南京', '西安', '苏州', '长沙', '郑州']
const GRADE_LABEL: Record<string, string> = { S: 'S 必看', A: 'A 及以上', B: 'B 及以上', C: 'C 及以上', D: '全部都推' }

type Quota = {
  tier: string
  tier_label: string
  daily: number
  min_interval: number
  used: number
  remaining: number
  blocked_reason: string
}

type Task = {
  id: number
  platform: string
  keyword: string
  city: string
  scan_limit: number
  interval_minutes: number
  quota_tier: string
  notify_min_grade: string
  enabled: 0 | 1
  next_run_at: string | null
  last_run_at: string | null
  last_status: string | null
  last_new: number
  last_total: number
  last_error: string | null
  fail_count: number
  circuit_open_at: string | null
  quota: Quota
}

type Run = {
  id: number
  task_id: number
  platform: string
  keyword: string
  city: string
  status: string
  created: number
  new_jobs: { id?: number; title?: string; company?: string; score_grade?: string; score_total?: number; salary_text?: string }[]
  message: string
  started_at: string
  finished_at: string | null
}

type Channel = {
  id: number
  kind: string
  name: string
  config: Record<string, string>
  enabled: 0 | 1
  last_sent_at: string | null
  last_error: string | null
}

type Meta = {
  platforms: string[]
  tiers: Record<string, { label: string; daily: number; min_interval: number; note: string }>
  grades: string[]
  kinds: Record<string, { label: string; hint: string }>
  fail_limit: number
}

type Overview = {
  tasks: number
  runs_total: number
  runs_success: number
  new_jobs_total: number
  channels_enabled: number
  cooldown_until: string | null
  last_notify: { created_at: string; status: string; title: string } | null
  tiers: Record<string, { label: string; daily: number; min_interval: number; note: string }>
  fail_limit: number
  per_platform: Record<string, { used_today: number; daily_cap: number }>
  scheduler: { running: boolean; tick_seconds: number; last_tick: string | null; last_error: string | null }
}

const STATUS_TAG: Record<string, { color: string; text: string }> = {
  running: { color: 'processing', text: '进行中' },
  success: { color: 'success', text: '成功' },
  failed: { color: 'error', text: '失败' },
  skipped: { color: 'default', text: '跳过' },
}

function quotaColor(ratio: number) {
  if (ratio >= 1) return BRAND.danger
  if (ratio >= 0.75) return BRAND.warning
  return BRAND.primary
}

export default function Monitor() {
  const [meta, setMeta] = useState<Meta | null>(null)
  const [overview, setOverview] = useState<Overview | null>(null)
  const [tasks, setTasks] = useState<Task[]>([])
  const [runs, setRuns] = useState<Run[]>([])
  const [channels, setChannels] = useState<Channel[]>([])
  const [loading, setLoading] = useState(false)
  const [busy, setBusy] = useState<number | null>(null)

  const [editing, setEditing] = useState<Task | null>(null)
  const [modalOpen, setModalOpen] = useState(false)
  const [form] = Form.useForm()
  const [saving, setSaving] = useState(false)

  const [channelOpen, setChannelOpen] = useState(false)
  const [channelForm] = Form.useForm()
  const [channelSaving, setChannelSaving] = useState(false)

  const loadAll = useCallback(async () => {
    setLoading(true)
    try {
      const [m, o, t, r, c] = await Promise.all([
        client.get('/monitor/meta'),
        client.get('/monitor/overview'),
        client.get('/monitor/tasks'),
        client.get('/monitor/runs', { params: { limit: 15 } }),
        client.get('/monitor/channels'),
      ])
      setMeta(m as unknown as Meta)
      setOverview(o as unknown as Overview)
      setTasks((t as any).items || [])
      setRuns((r as any).items || [])
      setChannels((c as any).items || [])
    } catch {
      /* 拦截器已提示 */
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadAll()
    // 蹲岗是「后台在动」的页面，10 秒刷一次，比自己点刷新靠谱
    const timer = window.setInterval(loadAll, 10000)
    return () => window.clearInterval(timer)
  }, [loadAll])

  const tierOf = (key: string) => meta?.tiers?.[key]

  const openCreate = () => {
    setEditing(null)
    form.setFieldsValue({
      platform: 'boss',
      keyword: 'python',
      city: '重庆',
      scan_limit: 50,
      quota_tier: 'standard',
      interval_minutes: 60,
      notify_min_grade: 'B',
    })
    setModalOpen(true)
  }

  const openEdit = (task: Task) => {
    setEditing(task)
    form.setFieldsValue({ ...task })
    setModalOpen(true)
  }

  const submitTask = async () => {
    const values = await form.validateFields()
    setSaving(true)
    try {
      if (editing) {
        await client.put(`/monitor/tasks/${editing.id}`, values)
        message.success('已保存')
      } else {
        await client.post('/monitor/tasks', values)
        message.success('蹲岗任务已创建，到点自动跑')
      }
      setModalOpen(false)
      loadAll()
    } catch {
      /* 拦截器已提示 */
    } finally {
      setSaving(false)
    }
  }

  const act = async (id: number, fn: () => Promise<unknown>, ok: string) => {
    setBusy(id)
    try {
      await fn()
      if (ok) message.success(ok)
      loadAll()
    } catch {
      /* 拦截器已提示 */
    } finally {
      setBusy(null)
    }
  }

  const onRunNow = (task: Task) =>
    act(task.id, () => client.post(`/monitor/tasks/${task.id}/run`), '已投递，浏览器马上开跑')

  const onToggle = (task: Task) =>
    act(
      task.id,
      () => client.post(`/monitor/tasks/${task.id}/toggle`),
      task.enabled ? '已暂停' : '已启用',
    )

  const onResume = (task: Task) =>
    act(task.id, () => client.post(`/monitor/tasks/${task.id}/resume`), '熔断已解除')

  const onDelete = (task: Task) =>
    act(task.id, () => client.delete(`/monitor/tasks/${task.id}`), '已删除')

  const clearCooldown = () =>
    act(0, () => client.post('/monitor/cooldown/clear'), '冷却已解除')

  const submitChannel = async () => {
    const values = await channelForm.validateFields()
    const config =
      values.kind === 'bark' ? { url: values.url } : { webhook: values.url }
    setChannelSaving(true)
    try {
      await client.post('/monitor/channels', { kind: values.kind, name: values.name, config, enabled: true })
      message.success('渠道已保存')
      setChannelOpen(false)
      loadAll()
    } catch {
      /* 拦截器已提示 */
    } finally {
      setChannelSaving(false)
    }
  }

  const testChannel = (channel: Channel) =>
    act(
      channel.id,
      async () => {
        const data: any = await client.post(`/monitor/channels/${channel.id}/test`)
        if (data.ok) message.success('测试消息已发出，去看手机/群里收到没有')
        else message.warning(`没发出去：${data.message}`)
        return data
      },
      '',
    )

  const removeChannel = (channel: Channel) =>
    act(channel.id, () => client.delete(`/monitor/channels/${channel.id}`), '渠道已删除')

  const totalQuota = useMemo(() => {
    const daily = Object.values(overview?.per_platform || {}).reduce((sum: number, p: any) => sum + (p.daily_cap || 0), 0)
    const used = Object.values(overview?.per_platform || {}).reduce((sum: number, p: any) => sum + (p.used_today || 0), 0)
    return { daily, used }
  }, [overview])

  const runColumns: ColumnsType<Run> = [
    {
      title: '时间',
      dataIndex: 'started_at',
      width: 128,
      render: (v) => <Text className="num" style={{ fontSize: 12 }}>{v ? v.slice(5, 16) : '—'}</Text>,
    },
    {
      title: '任务',
      render: (_, row) => (
        <span style={{ fontSize: 13 }}>
          <Tag color="cyan" bordered={false}>{PLATFORM_LABEL[row.platform] || row.platform}</Tag>
          {row.keyword}
          <span style={{ opacity: 0.5, marginLeft: 6 }}>{row.city}</span>
        </span>
      ),
    },
    {
      title: '结果',
      width: 88,
      render: (_, row) => {
        const s = STATUS_TAG[row.status] || { color: 'default', text: row.status }
        return <Tag bordered={false} color={s.color}>{s.text}</Tag>
      },
    },
    {
      title: '新增',
      dataIndex: 'created',
      width: 70,
      render: (v: number) => (
        <span className="num" style={{ fontWeight: v ? 700 : 400, color: v ? BRAND.primary : undefined }}>
          {v || 0}
        </span>
      ),
    },
    {
      title: '新岗位 / 说明',
      render: (_, row) =>
        row.new_jobs?.length ? (
          <Space size={4} wrap>
            {row.new_jobs.slice(0, 4).map((job, i) => (
              <Tag
                key={i}
                bordered={false}
                style={{
                  background: GRADE_COLOR[job.score_grade || 'D']?.bg,
                  color: GRADE_COLOR[job.score_grade || 'D']?.fg,
                  fontSize: 11,
                }}
              >
                {job.score_grade || 'D'} · {(job.title || '').slice(0, 12)}
              </Tag>
            ))}
            {row.new_jobs.length > 4 && (
              <Text type="secondary" style={{ fontSize: 11 }}>+{row.new_jobs.length - 4}</Text>
            )}
          </Space>
        ) : (
          <Text type="secondary" style={{ fontSize: 12 }}>{row.message || '—'}</Text>
        ),
    },
  ]

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h2>蹲岗通知</h2>
          <p className="sub">
            M4 · 到点自动搜一轮，只把够格的岗位推给你 · 额度按「天」算，撞风控自动停手
          </p>
        </div>
        <Space>
          <Button icon={<ReloadOutlined />} onClick={loadAll} loading={loading}>
            刷新
          </Button>
          <Button type="primary" icon={<PlusOutlined />} onClick={openCreate}>
            新建蹲岗
          </Button>
        </Space>
      </div>

      {overview && !overview.scheduler.running && (
        <Alert
          type="warning"
          showIcon
          style={{ marginBottom: 16 }}
          message="调度器没在跑"
          description="到点的任务不会被自动投递。通常是服务刚启动或 APScheduler 启动失败，看一眼控制台日志；手动采集不受影响。"
        />
      )}

      {overview?.cooldown_until && (
        <Alert
          type="error"
          showIcon
          style={{ marginBottom: 16 }}
          message={`全局冷却中，到 ${overview.cooldown_until.slice(5, 16)} 为止`}
          description="之前有任务撞到平台的验证/风控了。这会儿所有蹲岗任务都会等着，期间手动采集也容易被盯上。"
          action={
            <Button size="small" danger onClick={clearCooldown}>
              我确认已处理，解除
            </Button>
          }
        />
      )}

      <Row gutter={[16, 16]} style={{ marginBottom: 16 }}>
        <Col xs={12} md={6}>
          <Card size="small">
            <Text type="secondary" style={{ fontSize: 12 }}>蹲岗任务</Text>
            <div className="num" style={{ fontSize: 26, fontWeight: 650, lineHeight: 1.3 }}>
              {overview?.tasks ?? 0}
            </div>
            <Text type="secondary" style={{ fontSize: 12 }}>
              成功 {overview?.runs_success ?? 0} / 共跑 {overview?.runs_total ?? 0} 次
            </Text>
          </Card>
        </Col>
        <Col xs={12} md={6}>
          <Card size="small">
            <Text type="secondary" style={{ fontSize: 12 }}>蹲到的新岗</Text>
            <div className="num" style={{ fontSize: 26, fontWeight: 650, lineHeight: 1.3, color: BRAND.primary }}>
              {overview?.new_jobs_total ?? 0}
            </div>
            <Text type="secondary" style={{ fontSize: 12 }}>不含重复岗位</Text>
          </Card>
        </Col>
        <Col xs={12} md={6}>
          <Card size="small">
            <Text type="secondary" style={{ fontSize: 12 }}>今日搜索额度</Text>
            <div className="num" style={{ fontSize: 26, fontWeight: 650, lineHeight: 1.3 }}>
              {totalQuota.used}
              <span style={{ fontSize: 14, opacity: 0.45 }}> / {totalQuota.daily}</span>
            </div>
            <Text type="secondary" style={{ fontSize: 12 }}>四平台合计，按档位上限算</Text>
          </Card>
        </Col>
        <Col xs={12} md={6}>
          <Card size="small">
            <Text type="secondary" style={{ fontSize: 12 }}>通知渠道</Text>
            <div className="num" style={{ fontSize: 26, fontWeight: 650, lineHeight: 1.3 }}>
              {overview?.channels_enabled ?? 0}
            </div>
            <Text type="secondary" style={{ fontSize: 12 }}>
              {overview?.last_notify
                ? `上次 ${overview.last_notify.created_at.slice(5, 16)} · ${overview.last_notify.status === 'success' ? '已送达' : '失败'}`
                : '还没推过'}
            </Text>
          </Card>
        </Col>
      </Row>

      <Card
        title="蹲岗任务"
        extra={
          <Text type="secondary" style={{ fontSize: 12 }}>
            调度每 {overview?.scheduler.tick_seconds ?? 30} 秒检查一次
            {overview?.scheduler.last_tick ? ` · 上次 ${overview.scheduler.last_tick.slice(11, 16)}` : ''}
          </Text>
        }
        styles={{ body: { padding: tasks.length ? 16 : 0 } }}
      >
        {!tasks.length ? (
          <Empty
            style={{ padding: '32px 0' }}
            image={Empty.PRESENTED_IMAGE_SIMPLE}
            description={
              <span style={{ fontSize: 13, opacity: 0.6 }}>
                还没有蹲岗任务。建一个「python · 重庆 · 每小时一次」，睡觉时它会替你盯
              </span>
            }
          >
            <Button type="primary" onClick={openCreate} icon={<PlusOutlined />}>
              新建蹲岗
            </Button>
          </Empty>
        ) : (
          <Row gutter={[16, 16]}>
            {tasks.map((task) => {
              const quota = task.quota
              const pct = quota.daily ? Math.round((quota.used / quota.daily) * 100) : 0
              const broken = !!task.circuit_open_at
              const paused = !task.enabled && !broken
              return (
                <Col xs={24} lg={12} key={task.id}>
                  <Card
                    size="small"
                    style={{
                      borderColor: broken
                        ? 'rgba(192,57,43,.35)'
                        : paused
                          ? 'rgba(128,128,128,.2)'
                          : 'rgba(42,111,104,.25)',
                      borderWidth: 1,
                    }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 12 }}>
                      <div style={{ minWidth: 0 }}>
                        <Space size={8} wrap>
                          <Text strong style={{ fontSize: 15 }}>{task.keyword || '（未填关键词）'}</Text>
                          <Tag bordered={false} color="cyan">{PLATFORM_LABEL[task.platform] || task.platform}</Tag>
                          <Tag bordered={false}>{task.city}</Tag>
                          {broken && (
                            <Tag bordered={false} color="error" icon={<WarningOutlined />}>已熔断</Tag>
                          )}
                          {paused && <Tag bordered={false}>已暂停</Tag>}
                        </Space>
                        <div style={{ marginTop: 8, fontSize: 12, opacity: 0.62 }}>
                          每 {task.interval_minutes} 分钟 · {quota.tier_label}档（{quota.daily} 次/天） · 推{' '}
                          {GRADE_LABEL[task.notify_min_grade] || task.notify_min_grade}
                        </div>
                      </div>

                      <Space size={4}>
                        <Tooltip title={broken ? '先恢复再跑' : paused ? '先启用' : '立刻跑一轮'}>
                          <Button
                            size="small"
                            type="text"
                            icon={<ThunderboltOutlined />}
                            disabled={broken || paused}
                            loading={busy === task.id}
                            onClick={() => onRunNow(task)}
                          />
                        </Tooltip>
                        <Tooltip title={paused ? '启用' : '暂停'}>
                          <Button
                            size="small"
                            type="text"
                            icon={paused ? <PlayCircleOutlined /> : <PauseCircleOutlined />}
                            onClick={() => onToggle(task)}
                          />
                        </Tooltip>
                        <Tooltip title="编辑">
                          <Button size="small" type="text" icon={<EditOutlined />} onClick={() => openEdit(task)} />
                        </Tooltip>
                        <Popconfirm title="删掉这个蹲岗任务？" okText="删" cancelText="算了" onConfirm={() => onDelete(task)}>
                          <Button size="small" type="text" danger icon={<DeleteOutlined />} />
                        </Popconfirm>
                      </Space>
                    </div>

                    <div style={{ marginTop: 14 }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12, marginBottom: 4 }}>
                        <Text type="secondary">今日已用 {quota.used} / {quota.daily} 次</Text>
                        <Text type="secondary">
                          {task.next_run_at ? `下次 ${task.next_run_at.slice(5, 16)}` : '等待首次运行'}
                        </Text>
                      </div>
                      <Progress
                        percent={pct}
                        showInfo={false}
                        size={['100%', 6]}
                        strokeColor={quotaColor(pct / 100)}
                        trailColor="rgba(128,128,128,.14)"
                      />
                    </div>

                    <div style={{ marginTop: 12, fontSize: 12, display: 'flex', gap: 14, flexWrap: 'wrap' }}>
                      <Text type="secondary">
                        上次：
                        {task.last_run_at ? task.last_run_at.slice(5, 16) : '未跑过'}
                        {task.last_status === 'success' && (
                          <span style={{ color: BRAND.primary, marginLeft: 6 }}>新增 {task.last_new}</span>
                        )}
                        {task.last_status === 'failed' && (
                          <span style={{ color: BRAND.danger, marginLeft: 6 }}>失败 {task.fail_count} 次</span>
                        )}
                      </Text>
                      {quota.blocked_reason && (
                        <Text style={{ color: broken ? BRAND.danger : BRAND.warning }}>
                          {quota.blocked_reason}
                        </Text>
                      )}
                    </div>

                    {(broken || task.last_error) && (
                      <>
                        <Divider style={{ margin: '12px 0 10px' }} />
                        <Paragraph
                          type="secondary"
                          style={{ fontSize: 12, marginBottom: broken ? 10 : 0 }}
                          ellipsis={{ rows: 2, expandable: true, symbol: '展开' }}
                        >
                          {task.last_error || '连续失败或撞到风控，已自动停手'}
                        </Paragraph>
                        {broken && (
                          <Button size="small" icon={<CheckCircleOutlined />} onClick={() => onResume(task)}>
                            恢复（清熔断）
                          </Button>
                        )}
                      </>
                    )}
                  </Card>
                </Col>
              )
            })}
          </Row>
        )}
      </Card>

      <Card
        title="通知渠道"
        style={{ marginTop: 16 }}
        extra={
          <Button size="small" icon={<PlusOutlined />} onClick={() => {
            channelForm.setFieldsValue({ kind: 'feishu', name: '飞书群', url: '' })
            setChannelOpen(true)
          }}>
            添加渠道
          </Button>
        }
      >
        {!channels.length ? (
          <Empty
            image={Empty.PRESENTED_IMAGE_SIMPLE}
            description={
              <span style={{ fontSize: 13, opacity: 0.6 }}>
                还没有渠道。配一个飞书群机器人或 Bark，蹲到好岗位时手机能响
              </span>
            }
          />
        ) : (
          <Row gutter={[16, 16]}>
            {channels.map((channel) => (
              <Col xs={24} md={12} lg={8} key={channel.id}>
                <Card size="small" style={{ background: 'transparent' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <Space>
                      <BellOutlined style={{ color: BRAND.primary }} />
                      <Text strong style={{ fontSize: 14 }}>{channel.name}</Text>
                      <Tag bordered={false}>{meta?.kinds?.[channel.kind]?.label || channel.kind}</Tag>
                    </Space>
                    <Space size={2}>
                      <Tooltip title="发一条测试消息">
                        <Button
                          size="small"
                          type="text"
                          icon={<SendOutlined />}
                          loading={busy === channel.id}
                          onClick={() => testChannel(channel)}
                        />
                      </Tooltip>
                      <Popconfirm title="删掉这个渠道？" okText="删" cancelText="算了" onConfirm={() => removeChannel(channel)}>
                        <Button size="small" type="text" danger icon={<DeleteOutlined />} />
                      </Popconfirm>
                    </Space>
                  </div>
                  <div style={{ marginTop: 8, fontSize: 12, opacity: 0.6 }}>
                    {channel.last_sent_at ? `上次发送 ${channel.last_sent_at.slice(5, 16)}` : '还没发过'}
                    {channel.last_error && (
                      <div style={{ color: BRAND.danger, marginTop: 4 }}>上次失败：{channel.last_error.slice(0, 60)}</div>
                    )}
                  </div>
                </Card>
              </Col>
            ))}
          </Row>
        )}
      </Card>

      <Card title="运行记录" style={{ marginTop: 16 }} styles={{ body: { padding: 0 } }}>
        <Table<Run>
          rowKey="id"
          columns={runColumns}
          dataSource={runs}
          size="small"
          pagination={false}
          locale={{
            emptyText: (
              <Empty
                image={Empty.PRESENTED_IMAGE_SIMPLE}
                description={<span style={{ fontSize: 13, opacity: 0.6 }}>还没跑过。建个任务，或者点某个任务的闪电按钮试一轮</span>}
              />
            ),
          }}
        />
      </Card>

      <Modal
        open={modalOpen}
        title={editing ? '编辑蹲岗任务' : '新建蹲岗任务'}
        onCancel={() => setModalOpen(false)}
        onOk={submitTask}
        okText={editing ? '保存' : '创建'}
        confirmLoading={saving}
        destroyOnHidden
        width={560}
      >
        <Form form={form} layout="vertical" style={{ marginTop: 8 }}>
          <Row gutter={12}>
            <Col span={14}>
              <Form.Item
                name="keyword"
                label="搜索关键词"
                rules={[{ required: true, message: '填个关键词' }, { max: 40, message: '最多 40 字' }]}
              >
                <Input placeholder="python / 软件测试 / 自动化测试" allowClear />
              </Form.Item>
            </Col>
            <Col span={10}>
              <Form.Item name="city" label="城市" rules={[{ required: true, message: '选个城市' }]}>
                <Select options={CITIES.map((c) => ({ value: c, label: c }))} showSearch />
              </Form.Item>
            </Col>
          </Row>

          <Row gutter={12}>
            <Col span={14}>
              <Form.Item name="platform" label="平台" rules={[{ required: true }]}>
                <Select options={PLATFORMS} />
              </Form.Item>
            </Col>
            <Col span={10}>
              <Form.Item name="scan_limit" label="每轮抓多少条" tooltip="只影响一次搜索翻多少条，别调太大">
                <InputNumber min={10} max={200} step={10} style={{ width: '100%' }} addonAfter="条" />
              </Form.Item>
            </Col>
          </Row>

          <Form.Item name="quota_tier" label="额度档位" rules={[{ required: true }]}>
            <Segmented
              block
              options={Object.entries(meta?.tiers || {}).map(([key, tier]) => ({
                value: key,
                label: (
                  <Tooltip title={tier.note}>
                    <span style={{ fontSize: 13 }}>{tier.label}</span>
                    <span style={{ fontSize: 11, opacity: 0.55, marginLeft: 6 }}>{tier.daily}次/天</span>
                  </Tooltip>
                ),
              }))}
            />
          </Form.Item>

          <Row gutter={12}>
            <Col span={12}>
              <Form.Item
                name="interval_minutes"
                label="间隔（分钟）"
                tooltip="不能低于档位下限，低于会被自动抬上来"
                dependencies={['quota_tier']}
                rules={[
                  ({ getFieldValue }) => ({
                    validator(_, value) {
                      const tier = tierOf(getFieldValue('quota_tier'))
                      if (!tier || !value) return Promise.resolve()
                      if (value < tier.min_interval) {
                        return Promise.reject(new Error(`${tier.label}档最少 ${tier.min_interval} 分钟`))
                      }
                      return Promise.resolve()
                    },
                  }),
                ]}
              >
                <InputNumber min={5} max={1440} step={30} style={{ width: '100%' }} />
              </Form.Item>
            </Col>
            <Col span={12}>
              <Form.Item name="notify_min_grade" label="通知门槛" tooltip="低于这个评级的新岗不推送，只在页面里留痕">
                <Select
                  options={(meta?.grades || ['S', 'A', 'B', 'C', 'D']).map((g) => ({
                    value: g,
                    label: GRADE_LABEL[g] || g,
                  }))}
                />
              </Form.Item>
            </Col>
          </Row>

          <Alert
            type="info"
            showIcon
            style={{ marginTop: 4 }}
            message="额度是怎么算的"
            description={
              <span style={{ fontSize: 12 }}>
                每个平台每天独立计数，跑够就停；两次之间还要满足最小间隔，两条闸取严的那个。
                撞到验证/登录页会立刻停手并全局冷却，避免把账号送进小黑屋。
              </span>
            }
          />
        </Form>
      </Modal>

      <Modal
        open={channelOpen}
        title="添加通知渠道"
        onCancel={() => setChannelOpen(false)}
        onOk={submitChannel}
        okText="保存"
        confirmLoading={channelSaving}
        destroyOnHidden
      >
        <Form form={channelForm} layout="vertical" style={{ marginTop: 8 }}>
          <Form.Item name="kind" label="类型" rules={[{ required: true }]}>
            <Select
              options={Object.entries(meta?.kinds || {}).map(([value, kind]) => ({ value, label: kind.label }))}
              onChange={(v) => channelForm.setFieldValue('name', meta?.kinds?.[v]?.label || '')}
            />
          </Form.Item>
          <Form.Item name="name" label="名称" rules={[{ required: true, message: '给渠道起个名' }]}>
            <Input placeholder="比如「求职通知群」/「我的 iPhone」" />
          </Form.Item>
          <Form.Item
            noStyle
            shouldUpdate={(prev, cur) => prev.kind !== cur.kind}
          >
            {({ getFieldValue }) => {
              const kind = getFieldValue('kind') as string
              return (
                <Form.Item
                  name="url"
                  label={kind === 'bark' ? 'Bark 地址' : 'Webhook 地址'}
                  rules={[{ required: true, message: '地址不能为空' }]}
                  extra={<span style={{ fontSize: 12 }}>{meta?.kinds?.[kind]?.hint}</span>}
                >
                  <Input
                    placeholder={kind === 'bark' ? 'https://api.day.app/你的key' : 'https://open.feishu.cn/open-apis/bot/v2/hook/...'}
                  />
                </Form.Item>
              )
            }}
          </Form.Item>
        </Form>
      </Modal>
    </div>
  )
}