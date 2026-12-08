import { useEffect, useState } from 'react'
import { Card, Col, Empty, Progress, Row, Select, Statistic, Table, Tag, Tooltip, Typography, message } from 'antd'
import type { ColumnsType } from 'antd/es/table'
import client from '../../api/client'
import { BRAND } from '../../theme'

const { Text } = Typography

type SalaryStat = {
  city: string
  keyword: string
  sample: number
  enough: boolean
  min: number | null
  max: number | null
  p25?: number
  p50?: number
  p75?: number
}

type SkillRow = { skill: string; count: number; share: number }

const fmt = (v?: number | null) => (v == null ? '—' : `${Math.round(v / 100) / 10}K`)

export default function Market() {
  const [groups, setGroups] = useState<{ city: string; keyword: string | null; n: number }[]>([])
  const [stats, setStats] = useState<SalaryStat[]>([])
  const [skills, setSkills] = useState<SkillRow[]>([])
  const [minSample, setMinSample] = useState(20)
  const [active, setActive] = useState<string>('')
  const [loading, setLoading] = useState(false)

  const load = async () => {
    setLoading(true)
    try {
      const data: any = await client.get('/market/summary')
      setGroups(data.groups || [])
      setStats(data.salary || [])
      setSkills(data.skills || [])
      setMinSample(data.min_sample || 20)
      if (!active && data.groups?.length) {
        setActive(`${data.groups[0].city}|${data.groups[0].keyword || ''}`)
      }
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load().catch(() => message.error('行情数据加载失败'))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const current = stats.find((s) => `${s.city}|${s.keyword || ''}` === active) || stats[0]

  const maxCount = skills.length ? skills[0].count : 1

  const groupColumns: ColumnsType<{ city: string; keyword: string | null; n: number }> = [
    { title: '城市', dataIndex: 'city', width: 84 },
    {
      title: '关键词',
      dataIndex: 'keyword',
      width: 110,
      ellipsis: true,
      render: (v) => (v ? <Tag bordered={false}>{v}</Tag> : <Text type="secondary" style={{ fontSize: 12 }}>未记录</Text>),
    },
    { title: '样本', dataIndex: 'n', width: 72, render: (v) => <span className="num">{v}</span> },
    {
      title: '能否出分位',
      width: 118,
      render: (_, row) =>
        row.n >= minSample ? (
          <Tag color="success" bordered={false}>{`可以（≥${minSample}）`}</Tag>
        ) : (
          <Tag color="warning" bordered={false}>样本不足</Tag>
        ),
    },
  ]

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h2>行情</h2>
          <p className="sub">薪资分位与技能词频，全部来自本机已采集的岗位</p>
        </div>
        <Select
          value={active}
          onChange={setActive}
          style={{ width: 240 }}
          loading={loading}
          options={groups.map((g) => ({
            value: `${g.city}|${g.keyword || ''}`,
            label: `${g.city} · ${g.keyword || '未记录关键词'}（${g.n}）`,
          }))}
        />
      </div>

      <Row gutter={[16, 16]}>
        <Col xs={24} lg={8}>
          <Card>
            <Statistic
              title="薪资样本量"
              value={current?.sample ?? 0}
              suffix="条"
              valueStyle={{ fontVariantNumeric: 'tabular-nums' }}
            />
            <div style={{ marginTop: 6, fontSize: 12, opacity: 0.6 }}>
              已解析出月薪的岗位数，少于 {minSample} 条不出分位数
            </div>
          </Card>
        </Col>
        <Col xs={24} lg={8}>
          <Card>
            <Statistic
              title={current?.enough ? '中位月薪 P50' : '薪资区间'}
              value={current?.enough ? fmt(current?.p50) : current?.min != null ? `${fmt(current?.min)} ~ ${fmt(current?.max)}` : '—'}
              valueStyle={{ color: BRAND.primary, fontVariantNumeric: 'tabular-nums' }}
            />
            <div style={{ marginTop: 6, fontSize: 12, opacity: 0.6 }}>
              {current?.enough ? '含年终折算的月均' : '样本不足，只报区间'}
            </div>
          </Card>
        </Col>
        <Col xs={24} lg={8}>
          <Card>
            <div style={{ fontSize: 13, opacity: 0.65, marginBottom: 10 }}>四分位</div>
            {current?.enough ? (
              <>
                <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 8 }}>
                  {[
                    ['P25', current.p25],
                    ['P50', current.p50],
                    ['P75', current.p75],
                  ].map(([label, value]) => (
                    <div key={label as string} style={{ textAlign: 'center', flex: 1 }}>
                      <div style={{ fontSize: 11, opacity: 0.55 }}>{label}</div>
                      <div className="num" style={{ fontSize: 16, fontWeight: 650 }}>
                        {fmt(value as number)}
                      </div>
                    </div>
                  ))}
                </div>
                <div style={{ position: 'relative', height: 6, borderRadius: 3, background: 'rgba(128,128,128,.15)' }}>
                  {(() => {
                    const lo = current.min ?? 0
                    const hi = current.max ?? 1
                    const span = Math.max(1, hi - lo)
                    const left = ((current.p25 ?? lo) - lo) / span
                    const width = Math.max(0.04, ((current.p75 ?? hi) - (current.p25 ?? lo)) / span)
                    return (
                      <div
                        style={{
                          position: 'absolute',
                          left: `${left * 100}%`,
                          width: `${width * 100}%`,
                          height: 6,
                          borderRadius: 3,
                          background: BRAND.primary,
                        }}
                      />
                    )
                  })()}
                </div>
                <div style={{ display: 'flex', justifyContent: 'space-between', marginTop: 6, fontSize: 11, opacity: 0.5 }}>
                  <span>最低 {fmt(current.min)}</span>
                  <span>最高 {fmt(current.max)}</span>
                </div>
              </>
            ) : (
              <Text type="secondary" style={{ fontSize: 12 }}>
                样本 {current?.sample ?? 0} 条，不足 {minSample} 条，不计算分位数
              </Text>
            )}
          </Card>
        </Col>

        <Col xs={24} lg={14}>
          <Card title="技能出现频次 TOP20" bordered={false}>
            {skills.length === 0 ? (
              <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="还没有数据" />
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                {skills.map((s, i) => (
                  <div key={s.skill} style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                    <span style={{ width: 18, fontSize: 12, opacity: 0.45 }} className="num">
                      {i + 1}
                    </span>
                    <span style={{ width: 96, fontSize: 13 }}>{s.skill}</span>
                    <div style={{ flex: 1 }}>
                      <Progress
                        percent={Math.round((s.count / maxCount) * 100)}
                        showInfo={false}
                        size={['100%', 6]}
                        strokeColor={BRAND.primary}
                        trailColor="rgba(42,111,104,.10)"
                      />
                    </div>
                    <Tooltip title={`出现在 ${(s.share * 100).toFixed(1)}% 的岗位里`}>
                      <span className="num" style={{ width: 34, textAlign: 'right', fontSize: 12, opacity: 0.7 }}>
                        {s.count}
                      </span>
                    </Tooltip>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </Col>

        <Col xs={24} lg={10}>
          <Card title="城市 × 关键词 分组" bordered={false} styles={{ body: { padding: 0 } }}>
            <Table
              rowKey={(r) => `${r.city}-${r.keyword || ''}`}
              columns={groupColumns}
              dataSource={groups}
              size="small"
              pagination={false}
              locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="还没有数据" /> }}
            />
          </Card>
        </Col>
      </Row>
    </div>
  )
}