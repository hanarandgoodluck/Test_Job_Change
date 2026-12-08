export type Company = {
  key: string
  name: string
  industry: string | null
  size: string | null
  stage: string | null
  url: string | null
  address: string | null
  founded: string | null
  capital: string | null
  biz_status: string | null
  biz_type: string | null
  legal_person: string | null
  intro?: string | null
  boss_job_count: number | null
  boss_count: number | null
  enriched_at: string | null
  failed_reason: string | null
  jobs: number
  active_jobs: number
  best_score: number | null
  avg_score: number | null
  best_grade: string | null
  grade_counts: Record<string, number>
  salary_p50: number | null
  salary_min: number | null
  salary_max: number | null
  salary_sample: number
  cities: { name: string; count: number }[]
  skills: { name: string; count: number }[]
  welfare: { name: string; count: number }[]
  first_seen_at: string | null
  last_seen_at: string | null
  job_samples?: string[]
}

export type CompanyJob = {
  id: number
  title: string
  url: string | null
  salary_text: string | null
  salary_min: number | null
  salary_max: number | null
  city: string
  district: string
  exp_req: string
  edu_req: string
  score_total: number | null
  score_grade: string | null
  evidence_rate: number | null
  first_seen_at: string | null
  detail_fetched_at: string | null
}

export type CompanyPage = Company & { job_list: CompanyJob[] }

export type CompanySummary = {
  companies: number
  enriched: number
  failed: number
  with_jobs: number
  avg_best: number | null
  industries: { name: string; count: number }[]
}

/** 薪资一律按「千」显示，50.5K 比 50500 好读 */
export function fmtK(v?: number | null) {
  if (v == null) return '—'
  const k = v / 1000
  return `${Number.isInteger(k) ? k : k.toFixed(1)}K`
}

export function fmtSalaryRange(c: Pick<Company, 'salary_min' | 'salary_max'>) {
  if (c.salary_min == null && c.salary_max == null) return '—'
  if (c.salary_min != null && c.salary_max != null) {
    return `${fmtK(c.salary_min)}-${fmtK(c.salary_max)}`
  }
  return c.salary_min != null ? `${fmtK(c.salary_min)} 起` : `${fmtK(c.salary_max)} 以内`
}