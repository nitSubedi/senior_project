import React from 'react'
import {
  PieChart,
  Pie,
  Cell,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Legend,
} from 'recharts'
import { SitePrediction } from '../api/client'

interface Props {
  predictions: SitePrediction[]
  proteinLength: number
}

const COLORS = {
  nLinked: '#667eea',
  oLinked: '#ed64a6',
  nonSite: 'rgba(255,255,255,0.15)',
}

const SummaryCharts: React.FC<Props> = ({ predictions, proteinLength }) => {
  const nLinked = predictions.filter((p) => p.site_type === 'N-linked')
  const oLinked = predictions.filter((p) => p.site_type === 'O-linked')
  const nonSiteCount = proteinLength - predictions.length

  const donutData = [
    { name: 'N-linked', value: nLinked.length, color: COLORS.nLinked },
    { name: 'O-linked', value: oLinked.length, color: COLORS.oLinked },
    { name: 'Non-site', value: nonSiteCount, color: COLORS.nonSite },
  ]

  const barData = predictions
    .sort((a, b) => a.position - b.position)
    .map((p) => ({
      position: `${p.residue}${p.position}`,
      probability: Math.round(p.probability * 100),
      fill: p.site_type === 'N-linked' ? COLORS.nLinked : COLORS.oLinked,
      type: p.site_type,
    }))

  if (predictions.length === 0) return null

  return (
    <div style={styles.container}>
      <div style={styles.grid}>
        {/* Donut Chart */}
        <div style={styles.card}>
          <h4 style={styles.cardTitle}>Site Distribution</h4>
          <ResponsiveContainer width="100%" height={220}>
            <PieChart>
              <Pie
                data={donutData}
                cx="50%"
                cy="50%"
                innerRadius={55}
                outerRadius={85}
                paddingAngle={3}
                dataKey="value"
                stroke="none"
              >
                {donutData.map((entry, idx) => (
                  <Cell key={idx} fill={entry.color} />
                ))}
              </Pie>
              <Tooltip
                contentStyle={{
                  background: 'rgba(26,32,44,0.95)',
                  border: '1px solid rgba(255,255,255,0.1)',
                  borderRadius: '8px',
                  color: '#e2e8f0',
                  fontSize: '0.8rem',
                }}
                formatter={(value: number, name: string) => [value, name]}
              />
              <Legend
                wrapperStyle={{ fontSize: '0.75rem', color: '#a0aec0' }}
                formatter={(value) => (
                  <span style={{ color: '#a0aec0' }}>{value}</span>
                )}
              />
            </PieChart>
          </ResponsiveContainer>
        </div>

        {/* Bar Chart */}
        <div style={styles.card}>
          <h4 style={styles.cardTitle}>Per-Site Probability</h4>
          <ResponsiveContainer width="100%" height={220}>
            <BarChart data={barData} margin={{ top: 5, right: 10, left: -10, bottom: 5 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
              <XAxis
                dataKey="position"
                tick={{ fill: '#a0aec0', fontSize: 10 }}
                angle={-45}
                textAnchor="end"
                height={50}
                interval={barData.length > 20 ? Math.floor(barData.length / 15) : 0}
              />
              <YAxis
                tick={{ fill: '#a0aec0', fontSize: 11 }}
                domain={[0, 100]}
                tickFormatter={(v) => `${v}%`}
              />
              <Tooltip
                contentStyle={{
                  background: 'rgba(26,32,44,0.95)',
                  border: '1px solid rgba(255,255,255,0.1)',
                  borderRadius: '8px',
                  color: '#e2e8f0',
                  fontSize: '0.8rem',
                }}
                formatter={(value: number) => [`${value}%`, 'Probability']}
              />
              <Bar dataKey="probability" radius={[3, 3, 0, 0]} stroke="none">
                {barData.map((entry, idx) => (
                  <Cell key={idx} fill={entry.fill} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  )
}

const styles: Record<string, React.CSSProperties> = {
  container: {
    animation: 'fadeIn 0.5s ease',
  },
  grid: {
    display: 'grid',
    gridTemplateColumns: '1fr 2fr',
    gap: '1.25rem',
  },
  card: {
    background: 'rgba(255,255,255,0.06)',
    backdropFilter: 'blur(20px)',
    border: '1px solid rgba(255,255,255,0.1)',
    borderRadius: '16px',
    padding: '1.25rem',
  },
  cardTitle: {
    margin: '0 0 0.5rem 0',
    fontSize: '0.875rem',
    fontWeight: 600,
    color: '#cbd5e0',
  },
}

export default SummaryCharts
