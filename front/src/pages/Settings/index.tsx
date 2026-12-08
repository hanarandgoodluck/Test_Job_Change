import { useEffect, useState } from 'react'
import {
  Button,
  Card,
  Col,
  Descriptions,
  Divider,
  Input,
  InputNumber,
  Row,
  Segmented,
  Slider,
  Space,
  Switch,
  Tag,
  Tooltip,
  Typography,
  message,
} from 'antd'
import { CloudUploadOutlined, InfoCircleOutlined } from '@ant-design/icons'

import client from '../../api/client'
import ScoreBadge from '../../components/ScoreBadge'
import { useUiStore } from '../../store/ui'

export default function Settings() {
  const dark = useUiStore((s) => s.dark)
  const setDark = useUiStore((s) => s.setDark)

  const [info, setInfo] = useState<any>(null)
  const [health, setHealth] = useState<any>(null)
  const [backups, setBackups] = useState<any>(null)
  const [backingUp, setBackingUp] = useState(false)

  const [track, setTrack] = useState<any>(null)
  const [saving, setSaving] = useState(false)

  const loadBackups = () => {
    client.get('/system/backups').then(setBackups as any).catch(() => {})
  }

  useEffect(() => {
    client.get('/system/info').then(setInfo as any).catch(() => {})
    client.get('/system/health').then(setHealth as any).catch(() => {})
    client.get('/tracks').then((data: any) => setTrack(data.items?.[0] ?? null)).catch(() => {})
    loadBackups()
  }, [])

  const runBackup = async () => {
    setBackingUp(true)
    try {
      const data: any = await client.post('/system/backup', {})
      message.success(`已备份 ${data.name}（${Math.round(data.size / 1024)} KB）`)
      loadBackups()
    } catch {
      /* 拦截器已提示 */
    } finally {
      setBackingUp(false)
    }
  }

  const saveTrack = async () => {
    if (!track) return
    setSaving(true)
    try {
      await client.put(`/tracks/${track.id}`, {
        city: track.city,
        keyword: track.keyword,
        salary_floor: track.salary_floor,
        axis_ratio: track.axis_ratio,
      })
      const data: any = await client.post('/scores/recalc', {})
      message.success(`已保存并重算：${data.scored} 条，均分 ${data.avg_total}`)
    } finally {
      setSaving(false)
    }
  }

  return (
    <>
      <div className="page-head">
        <div>
          <h2>设置</h2>
          <p className="sub">外观、引擎信息与采集强度</p>
        </div>
      </div>

      <Row gutter={[16, 16]}>
        <Col xs={24}>
          <Card
            bordered={false}
            title="求职方向"
            extra={
              <Button type="primary" size="small" loading={saving} disabled={!track} onClick={saveTrack}>
                保存并重算
              </Button>
            }
          >
            <Row gutter={[16, 12]}>
              <Col xs={24} md={6}>
                <div style={{ fontSize: 12, opacity: 0.6, marginBottom: 6 }}>目标城市</div>
                <Input
                  value={track?.city ?? ''}
                  onChange={(e) => setTrack({ ...track, city: e.target.value })}
                  placeholder="重庆"
                />
              </Col>
              <Col xs={24} md={6}>
                <div style={{ fontSize: 12, opacity: 0.6, marginBottom: 6 }}>方向关键词</div>
                <Input
                  value={track?.keyword ?? ''}
                  onChange={(e) => setTrack({ ...track, keyword: e.target.value })}
                  placeholder="python"
                />
              </Col>
              <Col xs={24} md={6}>
                <div style={{ fontSize: 12, opacity: 0.6, marginBottom: 6 }}>期望月薪底薪</div>
                <InputNumber
                  style={{ width: '100%' }}
                  min={0}
                  step={1000}
                  value={track?.salary_floor ?? undefined}
                  onChange={(v) => setTrack({ ...track, salary_floor: v })}
                  placeholder="留空则不判「低于底薪」红线"
                />
              </Col>
              <Col xs={24} md={6}>
                <div style={{ fontSize: 12, opacity: 0.6, marginBottom: 6 }}>
                  主观权重 {Math.round((track?.axis_ratio ?? 0.5) * 100)}%（A 轴占比）
                </div>
                <Slider
                  min={0}
                  max={100}
                  value={Math.round((track?.axis_ratio ?? 0.5) * 100)}
                  onChange={(v) => setTrack({ ...track, axis_ratio: v / 100 })}
                  tooltip={{ formatter: (v) => `${v}%` }}
                />
              </Col>
            </Row>
            <Typography.Text type="secondary" style={{ fontSize: 12, lineHeight: 1.9 }}>
              <InfoCircleOutlined style={{ marginRight: 6 }} />
              期望底薪一旦填了就会启用「低于底薪」红线（直接判 D），留空则只按市场水平打分。
              A 轴是主观五维（技能/成长/薪资/地点/强度），B 轴是客观五维（核心度/公司/新鲜度/团队/行业）。
            </Typography.Text>
          </Card>
        </Col>

        <Col xs={24} lg={12}>
          <Card bordered={false} title="外观">
            <Space align="center" style={{ justifyContent: 'space-between', width: '100%' }}>
              <Space direction="vertical" size={2}>
                <Typography.Text>暗色模式</Typography.Text>
                <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                  收藏在本地，重开浏览器仍然生效
                </Typography.Text>
              </Space>
              <Switch checked={dark} onChange={setDark} />
            </Space>

            <Divider style={{ margin: '18px 0' }} />

            <div style={{ fontSize: 12, opacity: 0.62, marginBottom: 12 }}>评级色板</div>
            <Space size={16}>
              {['S', 'A', 'B', 'C', 'D'].map((g) => (
                <ScoreBadge key={g} grade={g} size={34} />
              ))}
            </Space>
          </Card>
        </Col>

        <Col xs={24} lg={12}>
          <Card bordered={false} title="采集强度">
            <Typography.Text type="secondary" style={{ fontSize: 12, lineHeight: 1.9 }}>
              <InfoCircleOutlined style={{ marginRight: 6 }} />
              额度按任务走，不再全局设置：每个蹲岗任务自己选档位（保守 8 次/天 · 标准 16 次/天 ·
              激进 32 次/天），在「蹲岗」页里配。撞到验证或登录页会自动熔断并全局冷却。
            </Typography.Text>

            <Divider style={{ margin: '18px 0' }} />

            <Space direction="vertical" size={8} style={{ width: '100%' }}>
              <Space style={{ justifyContent: 'space-between', width: '100%' }}>
                <Typography.Text>只读采集</Typography.Text>
                <Tag bordered={false} color="green">
                  已开启
                </Tag>
              </Space>
              <Space style={{ justifyContent: 'space-between', width: '100%' }}>
                <Typography.Text>自动投递</Typography.Text>
                <Tooltip title="账号安全红线，不提供该能力">
                  <Tag bordered={false}>不提供</Tag>
                </Tooltip>
              </Space>
            </Space>
          </Card>
        </Col>

        <Col xs={24}>
          <Card
            bordered={false}
            title="数据备份"
            extra={
              <Button
                size="small"
                icon={<CloudUploadOutlined />}
                loading={backingUp}
                onClick={runBackup}
              >
                立即备份
              </Button>
            }
          >
            <Row gutter={[16, 12]} align="middle">
              <Col xs={24} md={8}>
                <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                  最近一次备份
                </Typography.Text>
                <div style={{ fontSize: 15, fontWeight: 600, marginTop: 4 }}>
                  {backups?.last?.at ?? '还没有备份过'}
                </div>
                <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                  数据库 {backups?.db_size ? `${(backups.db_size / 1024 / 1024).toFixed(1)} MB` : '—'} ·
                  保留最近 {backups?.keep ?? 7} 份
                </Typography.Text>
              </Col>
              <Col xs={24} md={16}>
                {backups?.stale && (
                  <Tag bordered={false} color="warning" style={{ marginBottom: 8 }}>
                    超过 20 小时没备份了
                  </Tag>
                )}
                <Typography.Text type="secondary" style={{ fontSize: 12, display: 'block', marginBottom: 6 }}>
                  历史快照（最新的在最左边，超出的自动删掉）
                </Typography.Text>
                <Space size={[8, 8]} wrap>
                  {(backups?.items ?? []).length ? (
                    (backups.items as any[]).map((item) => (
                      <Tag key={item.name} bordered={false} style={{ fontFamily: 'inherit' }}>
                        {item.created_at.slice(5, 16)} · {Math.round(item.size / 1024)} KB
                      </Tag>
                    ))
                  ) : (
                    <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                      还没有备份文件
                    </Typography.Text>
                  )}
                </Space>
              </Col>
            </Row>

            <Divider style={{ margin: '16px 0 12px' }} />
            <Typography.Text type="secondary" style={{ fontSize: 12, lineHeight: 1.9 }}>
              <InfoCircleOutlined style={{ marginRight: 6 }} />
              每天 03:00 自动备份一次，机器关机错过的会在下次启动时补上；备份走 SQLite 在线备份 API，服务开着也能拿到一致快照（直接复制 .db 文件在 WAL 模式下可能拿到残缺的一份）。
              <br />
              {backups?.hint ?? ''} 目录：{backups?.dir ?? 'data/backups'}
            </Typography.Text>
          </Card>
        </Col>

        <Col xs={24}>
          <Card bordered={false} title="引擎信息">
            <Descriptions
              column={{ xs: 1, sm: 1, md: 2, lg: 3 }}
              size="small"
              colon={false}
              items={[
                { key: 'app', label: '版本', children: info?.version ?? '—' },
                { key: 'py', label: 'Python', children: health?.python ?? '—' },
                { key: 'os', label: '系统', children: health?.system ?? '—' },
                {
                  key: 'db',
                  label: '数据库',
                  children: health?.db?.ok ? `${health.db.tables} 张表` : '未连接',
                },
                {
                  key: 'mig',
                  label: '迁移版本',
                  children: (info?.migrations ?? []).join(', ') || '—',
                },
                { key: 'dir', label: '数据目录', children: info?.data_dir ?? '—' },
              ]}
            />
          </Card>
        </Col>
      </Row>
    </>
  )
}