import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Alert,
  Button,
  Card,
  Col,
  Collapse,
  Empty,
  Input,
  Modal,
  Popconfirm,
  Progress,
  Row,
  Select,
  Space,
  Spin,
  Statistic,
  Switch,
  Table,
  Tabs,
  Tag,
  Tooltip,
  Typography,
  Upload,
  message,
} from 'antd'
import {
  DeleteOutlined,
  EditOutlined,
  FileTextOutlined,
  ImportOutlined,
  InfoCircleOutlined,
  PlusOutlined,
  ScanOutlined,
  StarFilled,
  StarOutlined,
} from '@ant-design/icons'

import client from '../../api/client'
import { BRAND } from '../../theme'

const { Text, Paragraph } = Typography

const CITIES = ['重庆', '成都', '北京', '上海', '深圳', '广州', '杭州', '武汉', '南京', '西安', '苏州', '长沙', '郑州']

type ResumeItem = {
  id: number
  name: string
  is_master: boolean
  created_at: string
  updated_at: string
  skills: string[]
  stats: {
    chars: number
    lines: number
    section_count: number
    unclassified_chars: number
    years: number
    has_phone: boolean
    has_email: boolean
  }
  missing_sections: string[]
}

type Section = { key: string; title: string; text: string; lines: number; chars: number }

type ResumeDetail = ResumeItem & { raw_text: string; sections: Section[] }

type GapRow = {
  name: string
  jobs: number
  share: number
  samples: { id: number; title: string; company: string; city: string }[]
}

type Gap = {
  resume: { id: number; name: string }
  filter: { city: string; keyword: string; limit: number }
  sample_jobs: number
  skipped_jobs: number
  demanded_skills: number
  coverage: number
  coverage_words: number
  covered: GapRow[]
  missing: GapRow[]
  resume_skills: string[]
  extra: string[]
  caveat: string
}

export default function Resumes() {
  const [items, setItems] = useState<ResumeItem[]>([])
  const [current, setCurrent] = useState<number | null>(null)
  const [detail, setDetail] = useState<ResumeDetail | null>(null)
  const [loading, setLoading] = useState(false)

  const [open, setOpen] = useState(false)
  const [editing, setEditing] = useState<ResumeDetail | null>(null)
  const [saving, setSaving] = useState(false)
  const [draftName, setDraftName] = useState('')
  const [draftText, setDraftText] = useState('')
  const [draftMaster, setDraftMaster] = useState(false)
  const [importing, setImporting] = useState(false)
  const [importInfo, setImportInfo] = useState<{ filename: string; warnings: string[] } | null>(null)

  const [city, setCity] = useState<string>('重庆')
  const [keyword, setKeyword] = useState('')
  const [gap, setGap] = useState<Gap | null>(null)
  const [gapping, setGapping] = useState(false)

  const loadList = useCallback(async (keep?: number | null) => {
    setLoading(true)
    try {
      const data: any = await client.get('/resumes')
      const list: ResumeItem[] = data.items ?? []
      setItems(list)
      const next = keep ?? (list.find((x) => x.is_master)?.id ?? list[0]?.id ?? null)
      setCurrent(next)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadList()
  }, [loadList])

  useEffect(() => {
    if (current == null) {
      setDetail(null)
      return
    }
    let alive = true
    client
      .get(`/resumes/${current}`)
      .then((data: any) => {
        if (alive) {
          setDetail(data)
          setGap(null)
        }
      })
      .catch(() => {})
    return () => {
      alive = false
    }
  }, [current])

  const openCreate = () => {
    setEditing(null)
    setDraftName('')
    setDraftText('')
    setDraftMaster(false)
    setImportInfo(null)
    setOpen(true)
  }

  const importFile = async (file: File) => {
    setImporting(true)
    try {
      const form = new FormData()
      form.append('file', file)
      const data: any = await client.post('/resumes/import', form)
      setEditing(null)
      setDraftName(data.suggest_name || file.name.replace(/\.[^.]+$/, ''))
      setDraftText(data.text || '')
      setDraftMaster(false)
      setImportInfo({ filename: data.filename, warnings: data.warnings ?? [] })
      setOpen(true)
      message.success(`读出来 ${data.chars} 个字，看一眼再保存`)
    } catch {
      /* 拦截器已弹提示（扫描件、加密、格式不支持都会走这里） */
    } finally {
      setImporting(false)
    }
  }

  const openEdit = async () => {
    if (!detail) return
    setEditing(detail)
    setDraftName(detail.name)
    setDraftText(detail.raw_text)
    setDraftMaster(detail.is_master)
    setOpen(true)
  }

  const save = async () => {
    if (!draftName.trim()) {
      message.warning('先起个名字')
      return
    }
    setSaving(true)
    try {
      if (editing) {
        const data: any = await client.put(`/resumes/${editing.id}`, {
          name: draftName,
          raw_text: draftText,
          is_master: draftMaster,
        })
        setDetail(data.resume)
        message.success('已保存')
        loadList(editing.id)
      } else {
        const data: any = await client.post('/resumes', {
          name: draftName,
          raw_text: draftText,
          is_master: draftMaster,
        })
        message.success('已新建，下面就是拆出来的结果')
        loadList(data.id)
      }
      setOpen(false)
    } catch {
      /* 拦截器已弹提示 */
    } finally {
      setSaving(false)
    }
  }

  const setMaster = async (item: ResumeItem) => {
    await client.put(`/resumes/${item.id}`, { is_master: !item.is_master })
    loadList(item.is_master ? current : item.id)
  }

  const remove = async (item: ResumeItem) => {
    await client.delete(`/resumes/${item.id}`)
    message.success('已删除')
    const rest = items.filter((x) => x.id !== item.id)
    loadList(rest[0]?.id ?? null)
  }

  const runGap = async () => {
    if (!detail) return
    setGapping(true)
    try {
      const params: Record<string, any> = { limit: 60 }
      if (city) params.city = city
      if (keyword.trim()) params.keyword = keyword.trim()
      const data: any = await client.get(`/resumes/${detail.id}/gap`, { params })
      setGap(data)
      if (data.sample_jobs === 0) message.warning('这批条件下没有能对照的 JD')
    } finally {
      setGapping(false)
    }
  }

  const sectionItems = useMemo(
    () =>
      (detail?.sections ?? []).map((section) => ({
        key: section.key,
        label: (
          <Space size={8}>
            <Text strong>{section.title}</Text>
            <Text type="secondary" style={{ fontSize: 12 }}>
              {section.chars} 字
            </Text>
            {section.key === 'other' && (
              <Tag bordered={false} color="warning" style={{ marginInlineStart: 2 }}>
                没认出小标题的内容都在这
              </Tag>
            )}
          </Space>
        ),
        children: (
          <Paragraph
            style={{
              whiteSpace: 'pre-wrap',
              marginBottom: 0,
              fontSize: 13,
              lineHeight: 1.9,
              color: 'inherit',
              opacity: 0.86,
            }}
          >
            {section.text}
          </Paragraph>
        ),
      })),
    [detail],
  )

  const missingColumns = [
    {
      title: '技能',
      dataIndex: 'name',
      width: 150,
      render: (value: string) => <Text strong>{value}</Text>,
    },
    {
      title: '有多少岗位要它',
      dataIndex: 'jobs',
      width: 130,
      sorter: (a: GapRow, b: GapRow) => a.jobs - b.jobs,
      render: (value: number) => <Text>{value} 条</Text>,
    },
    {
      title: '占比',
      dataIndex: 'share',
      width: 90,
      render: (value: number) => `${Math.round(value * 100)}%`,
    },
    {
      title: '这些岗位在招',
      dataIndex: 'samples',
      render: (rows: GapRow['samples']) => (
        <Space size={4} wrap>
          {rows.slice(0, 2).map((row) => (
            <Tooltip key={row.id} title={`${row.company ?? ''} · ${row.city ?? ''}`}>
              <Tag bordered={false} style={{ marginInlineEnd: 0 }}>
                {row.title}
              </Tag>
            </Tooltip>
          ))}
          {rows.length > 2 && <Text type="secondary">…</Text>}
        </Space>
      ),
    },
  ]

  const uploadHint = (
    <Alert
      type="info"
      showIcon={false}
      style={{ marginBottom: 12 }}
      message={
        <span style={{ fontSize: 12, lineHeight: 1.8 }}>
          <InfoCircleOutlined style={{ marginRight: 6 }} />
          支持导入 .docx / .pdf / .txt / .md（扫描件 PDF 和加密文件读不了，会直接告诉你原因），也可以直接粘贴正文。
          文件只在本机解析，不上传、不调用任何模型。
        </span>
      }
    />
  )

  const gapPanel = detail ? (
    <>
      <Space wrap style={{ marginBottom: 12 }}>
        <Select
          style={{ width: 140 }}
          value={city}
          onChange={setCity}
          allowClear
          placeholder="城市不限"
          options={CITIES.map((value) => ({ value, label: value }))}
        />
        <Input
          style={{ width: 180 }}
          value={keyword}
          onChange={(event) => setKeyword(event.target.value)}
          placeholder="岗位关键词，如 python"
          allowClear
        />
        <Button icon={<ScanOutlined />} loading={gapping} onClick={runGap}>
          对照这批 JD
        </Button>
        <Text type="secondary" style={{ fontSize: 12 }}>
          拿库里最新的 60 条在招岗位 JD 来比
        </Text>
      </Space>

      {!gap && (
        <Empty description="还没有对照过" image={Empty.PRESENTED_IMAGE_SIMPLE}>
          <Text type="secondary" style={{ fontSize: 12 }}>
            选个方向点一下，会告诉你：这批岗位最常要哪些技能、你写了哪些、差在哪几个词上
          </Text>
        </Empty>
      )}

      {gap && (
        <Row gutter={[16, 16]}>
          <Col xs={24} md={8}>
            <Card bordered={false} size="small">
              <Statistic
                title="技能覆盖率（按次数加权）"
                value={Math.round(gap.coverage * 100)}
                suffix="%"
                valueStyle={{ color: BRAND.primary, fontWeight: 600 }}
              />
              <Progress
                percent={Math.round(gap.coverage * 100)}
                showInfo={false}
                strokeColor={BRAND.primary}
                style={{ marginTop: 8 }}
              />
              <Text type="secondary" style={{ fontSize: 12 }}>
                按词个数算是 {Math.round(gap.coverage_words * 100)}%：{gap.demanded_skills} 个被点名的技能里，你写了{' '}
                {gap.covered.length} 个
              </Text>
            </Card>
          </Col>
          <Col xs={24} md={8}>
            <Card bordered={false} size="small">
              <Statistic title="对照的 JD" value={gap.sample_jobs} suffix="条" />
              <Text type="secondary" style={{ fontSize: 12 }}>
                另外 {gap.skipped_jobs} 条 JD 一个词库词都没提到，没算进分母
              </Text>
            </Card>
          </Col>
          <Col xs={24} md={8}>
            <Card bordered={false} size="small">
              <Statistic
                title="缺口"
                value={gap.missing.length}
                suffix="个"
                valueStyle={{ color: gap.missing.length ? BRAND.warning : BRAND.success }}
              />
              <Text type="secondary" style={{ fontSize: 12 }}>
                写不上真实经历的就别硬加，面试一追问就露
              </Text>
            </Card>
          </Col>

          <Col xs={24}>
            <Card
              bordered={false}
              size="small"
              title={`缺的（按被要求次数排序，共 ${gap.missing.length} 个）`}
            >
              {gap.missing.length ? (
                <Table
                  size="small"
                  rowKey="name"
                  pagination={gap.missing.length > 12 ? { pageSize: 12, size: 'small' } : false}
                  columns={missingColumns as any}
                  dataSource={gap.missing}
                />
              ) : (
                <Empty
                  image={Empty.PRESENTED_IMAGE_SIMPLE}
                  description="这批岗位点名的技能，你简历里都写了"
                />
              )}
            </Card>
          </Col>

          <Col xs={24} md={12}>
            <Card bordered={false} size="small" title={`已命中 ${gap.covered.length} 个`}>
              <Space size={[6, 6]} wrap>
                {gap.covered.map((row) => (
                  <Tag key={row.name} bordered={false} color="success">
                    {row.name} · {row.jobs}
                  </Tag>
                ))}
                {!gap.covered.length && <Text type="secondary">一个都没对上</Text>}
              </Space>
            </Card>
          </Col>
          <Col xs={24} md={12}>
            <Card bordered={false} size="small" title={`你写了但这批岗位没提 ${gap.extra.length} 个`}>
              <Space size={[6, 6]} wrap>
                {gap.extra.map((name) => (
                  <Tag key={name} bordered={false}>
                    {name}
                  </Tag>
                ))}
                {!gap.extra.length && <Text type="secondary">没有多余的</Text>}
              </Space>
              <div style={{ marginTop: 8 }}>
                <Text type="secondary" style={{ fontSize: 12 }}>
                  没提不代表没用，只是这次样本里没人写；别急着删
                </Text>
              </div>
            </Card>
          </Col>

          <Col xs={24}>
            <Alert type="warning" showIcon message={gap.caveat} />
          </Col>
        </Row>
      )}
    </>
  ) : null

  const detailPanel = detail ? (
    <Space direction="vertical" size={16} style={{ width: '100%' }}>
      <Card bordered={false}>
        <Row gutter={[16, 12]} align="middle">
          <Col xs={24} md={8}>
            <Space direction="vertical" size={2}>
              <Space size={8}>
                <Text strong style={{ fontSize: 17 }}>
                  {detail.name}
                </Text>
                {detail.is_master && (
                  <Tag bordered={false} color="success">
                    母版
                  </Tag>
                )}
              </Space>
              <Text type="secondary" style={{ fontSize: 12 }}>
                更新于 {detail.updated_at}
              </Text>
            </Space>
          </Col>
          <Col xs={12} md={4}>
            <Statistic title="正文字数" value={detail.stats.chars} />
          </Col>
          <Col xs={12} md={4}>
            <Statistic title="认出技能" value={detail.skills.length} suffix="个" />
          </Col>
          <Col xs={12} md={4}>
            <Statistic
              title="板块"
              value={detail.stats.section_count}
              suffix="段"
              valueStyle={{ fontSize: 22 }}
            />
          </Col>
          <Col xs={12} md={4}>
            <Statistic
              title="未归类"
              value={detail.stats.chars ? Math.round((detail.stats.unclassified_chars / detail.stats.chars) * 100) : 0}
              suffix="%"
              valueStyle={{
                fontSize: 22,
                color: detail.stats.unclassified_chars > detail.stats.chars * 0.4 ? BRAND.warning : undefined,
              }}
            />
          </Col>
        </Row>

        {(detail.missing_sections.length > 0 || detail.stats.has_phone) && (
          <div style={{ marginTop: 12 }}>
            <Space direction="vertical" size={6} style={{ width: '100%' }}>
              {detail.missing_sections.length > 0 && (
                <Text type="secondary" style={{ fontSize: 12 }}>
                  <InfoCircleOutlined style={{ marginRight: 6 }} />
                  没认出这些常见板块：{detail.missing_sections.join(' / ')}。要么确实没写，要么小标题跟常见叫法不一样。
                </Text>
              )}
              {detail.stats.has_phone && (
                <Text type="secondary" style={{ fontSize: 12 }}>
                  <InfoCircleOutlined style={{ marginRight: 6 }} />
                  正文里有手机号{detail.stats.has_email ? '和邮箱' : ''}——投递前自己确认要不要留。
                </Text>
              )}
            </Space>
          </div>
        )}
      </Card>

      <Card bordered={false} title="认出的技能" size="small">
        {detail.skills.length ? (
          <Space size={[6, 6]} wrap>
            {detail.skills.map((name) => (
              <Tag
                key={name}
                bordered
                style={{
                  color: BRAND.primary,
                  borderColor: 'rgba(42,111,104,.30)',
                  background: 'rgba(42,111,104,.07)',
                  marginInlineEnd: 0,
                }}
              >
                {name}
              </Tag>
            ))}
          </Space>
        ) : (
          <Text type="secondary">
            一个词库词都没匹配上。检查一下是否粘成了图片/空文本，或者简历里用的是很具体的内部技术名。
          </Text>
        )}
      </Card>

      <Card bordered={false} size="small" styles={{ body: { paddingTop: 8 } }}>
        <Tabs
          items={[
            {
              key: 'structure',
              label: `结构拆解（${detail.sections.length} 段）`,
              children: detail.sections.length ? (
                <Collapse
                  ghost
                  size="small"
                  defaultActiveKey={detail.sections.map((section) => section.key)}
                  items={sectionItems}
                />
              ) : (
                <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="正文是空的" />
              ),
            },
            { key: 'gap', label: '缺口对照', children: gapPanel },
          ]}
        />
      </Card>
    </Space>
  ) : (
    <Card bordered={false}>
      <Empty
        description={loading ? '读取中…' : '左边还没有简历'}
        image={Empty.PRESENTED_IMAGE_SIMPLE}
      >
        <Button type="primary" icon={<PlusOutlined />} onClick={openCreate}>
          粘贴第一份简历
        </Button>
      </Empty>
    </Card>
  )

  return (
    <>
      <div className="page-head">
        <div>
          <h2>简历</h2>
          <p className="sub">本地拆解 + 拿真实 JD 对照缺口 · 不接模型，文本不出本机</p>
        </div>
        <Space>
          <Upload
            accept=".docx,.pdf,.txt,.md"
            showUploadList={false}
            beforeUpload={(file) => {
              importFile(file as unknown as File)
              return false
            }}
          >
            <Button icon={<ImportOutlined />} loading={importing}>
              导入文件
            </Button>
          </Upload>
          <Button type="primary" icon={<PlusOutlined />} onClick={openCreate}>
            粘贴简历
          </Button>
        </Space>
      </div>

      <Row gutter={[16, 16]}>
        <Col xs={24} lg={7}>
          <Card bordered={false} size="small" title={`我的简历（${items.length}）`} loading={loading && !items.length}>
            <Space direction="vertical" size={10} style={{ width: '100%' }}>
              {items.map((item) => {
                const active = item.id === current
                return (
                  <div
                    key={item.id}
                    onClick={() => setCurrent(item.id)}
                    style={{
                      cursor: 'pointer',
                      padding: '10px 12px',
                      borderRadius: 10,
                      border: `1px solid ${active ? BRAND.primary : 'transparent'}`,
                      background: active ? 'rgba(42,111,104,.06)' : 'transparent',
                      transition: 'all .18s',
                    }}
                  >
                    <Space style={{ justifyContent: 'space-between', width: '100%' }} align="start">
                      <Space size={6} align="center">
                        <FileTextOutlined style={{ color: active ? BRAND.primary : undefined }} />
                        <Text strong={active}>{item.name}</Text>
                        {item.is_master && <Tag bordered={false} color="success">母版</Tag>}
                      </Space>
                      <Space size={0}>
                        <Tooltip title={item.is_master ? '取消母版' : '设为母版'}>
                          <Button
                            type="text"
                            size="small"
                            icon={item.is_master ? <StarFilled style={{ color: BRAND.warning }} /> : <StarOutlined />}
                            onClick={(event) => {
                              event.stopPropagation()
                              setMaster(item)
                            }}
                          />
                        </Tooltip>
                        <Popconfirm
                          title="删掉这份简历？"
                          description="只有正文会被删，岗位和 Offer 都不动。"
                          okText="删"
                          cancelText="算了"
                          okButtonProps={{ danger: true }}
                          onConfirm={() => remove(item)}
                        >
                          <Button
                            type="text"
                            size="small"
                            danger
                            icon={<DeleteOutlined />}
                            onClick={(event) => event.stopPropagation()}
                          />
                        </Popconfirm>
                      </Space>
                    </Space>
                    <div style={{ marginTop: 6 }}>
                      <Text type="secondary" style={{ fontSize: 12 }}>
                        {item.stats.chars} 字 · {item.skills.length} 个技能 · {item.stats.section_count} 段 ·{' '}
                        {item.updated_at.slice(5, 16)}
                      </Text>
                    </div>
                  </div>
                )
              })}
              {!items.length && !loading && (
                <Text type="secondary" style={{ fontSize: 12 }}>
                  还没有简历。建议先存两份：一份「母版」，一份针对具体方向改过的。
                </Text>
              )}
            </Space>
          </Card>
        </Col>

        <Col xs={24} lg={17}>
          {detailPanel}
        </Col>
      </Row>

      <Modal
        open={open}
        title={editing ? `编辑「${editing.name}」` : importInfo ? '确认导入结果' : '粘贴一份简历'}
        okText="保存"
        cancelText="取消"
        width={860}
        confirmLoading={saving}
        onOk={save}
        onCancel={() => {
          setOpen(false)
          setImportInfo(null)
        }}
        destroyOnClose
      >
        {uploadHint}
        {importInfo && (
          <Alert
            type={importInfo.warnings.length ? 'warning' : 'success'}
            showIcon
            style={{ marginBottom: 12 }}
            message={`已从「${importInfo.filename}」读入，保存前请检查下面正文有没有缺行或串行`}
            description={
              importInfo.warnings.length ? (
                <ul style={{ margin: 0, paddingInlineStart: 18, fontSize: 12 }}>
                  {importInfo.warnings.map((text) => (
                    <li key={text}>{text}</li>
                  ))}
                </ul>
              ) : undefined
            }
          />
        )}
        <Space direction="vertical" size={10} style={{ width: '100%' }}>
          <Input
            value={draftName}
            onChange={(event) => setDraftName(event.target.value)}
            placeholder="名字，例如「母版 2026-12」或「测试开发方向」"
            maxLength={40}
          />
          <Input.TextArea
            value={draftText}
            onChange={(event) => setDraftText(event.target.value)}
            rows={18}
            placeholder={'把简历正文粘在这里，例如：\n\n张伟\n男 | 33岁 | 重庆\n\n专业技能\nPython、pytest、JMeter…\n\n工作经历\n2021.03 - 至今 …'}
            style={{ fontSize: 13, lineHeight: 1.8 }}
          />
          <Space size={8}>
            <Switch checked={draftMaster} onChange={setDraftMaster} size="small" />
            <Text style={{ fontSize: 13 }}>设为母版</Text>
            <Text type="secondary" style={{ fontSize: 12 }}>
              母版是默认对照的那份，其他版本用来做方向变体
            </Text>
          </Space>
        </Space>
      </Modal>
    </>
  )
}