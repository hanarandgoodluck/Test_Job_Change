import { GRADE_COLOR } from '../theme'

/**
 * 评级章：S 深青实心 → D 朱红。
 * 全站最显眼的元素，表格、卡片、详情页统一用它，避免"一行数字"没人看。
 */
export default function ScoreBadge({
  grade,
  size = 40,
  score,
}: {
  grade?: string | null
  size?: number
  score?: number | null
}) {
  const g = (grade || 'D').toUpperCase()
  const c = GRADE_COLOR[g] ?? GRADE_COLOR.D

  return (
    <div style={{ display: 'inline-flex', alignItems: 'center', gap: 10 }}>
      <div
        style={{
          width: size,
          height: size,
          borderRadius: size / 2,
          background: c.bg,
          color: c.fg,
          border: `1.5px solid ${c.border}`,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          fontSize: size * 0.42,
          fontWeight: 700,
          letterSpacing: 0,
          lineHeight: 1,
          flex: 'none',
        }}
      >
        {g}
      </div>
      {score !== undefined && score !== null && (
        <span className="num" style={{ fontSize: size * 0.4, fontWeight: 600, opacity: 0.85 }}>
          {Number(score).toFixed(1)}
        </span>
      )}
    </div>
  )
}