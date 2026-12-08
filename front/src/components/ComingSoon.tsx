import { Card, Empty, Space, Typography } from 'antd'
import type { ReactNode } from 'react'

/** 未开发页面的统一占位：说清楚「这一步要做什么」，而不是一张灰图。 */
export default function ComingSoon({
  title,
  desc,
  points,
  icon,
}: {
  title: string
  desc: string
  points?: string[]
  icon?: ReactNode
}) {
  return (
    <Card
      bordered={false}
      style={{ minHeight: 460, display: 'flex', alignItems: 'center', justifyContent: 'center' }}
      styles={{ body: { width: '100%' } }}
    >
      <Empty
        image={icon ?? Empty.PRESENTED_IMAGE_SIMPLE}
        imageStyle={{ height: 72, opacity: 0.75 }}
        description={
          <Space direction="vertical" size={10} style={{ maxWidth: 520, marginTop: 8 }}>
            <Typography.Text strong style={{ fontSize: 16 }}>
              {title}
            </Typography.Text>
            <Typography.Text type="secondary">{desc}</Typography.Text>
            {points && points.length > 0 && (
              <Space direction="vertical" size={4} style={{ marginTop: 6, textAlign: 'left' }}>
                {points.map((p) => (
                  <Typography.Text key={p} type="secondary" style={{ fontSize: 12.5 }}>
                    · {p}
                  </Typography.Text>
                ))}
              </Space>
            )}
          </Space>
        }
      />
    </Card>
  )
}