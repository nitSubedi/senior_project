import React, { useState, useMemo } from 'react'
import { PredictionResponse } from '../api/client'
import { useAuth } from '../context/AuthContext'
import ShareModal from './ShareModal'

interface Props {
  results: PredictionResponse
  highlightedResidue: number | null
  onSiteClick: (position: number) => void
}

const PredictionResults: React.FC<Props> = ({ results, highlightedResidue, onSiteClick }) => {
  const { isAuthenticated } = useAuth()
  const [shareOpen, setShareOpen] = useState(false)

  const nLinked = results.predictions.filter((p) => p.site_type === 'N-linked')
  const oLinked = results.predictions.filter((p) => p.site_type === 'O-linked')

  const sortedPredictions = useMemo(
    () => [...results.predictions].sort((a, b) => b.probability - a.probability),
    [results.predictions]
  )

  const exportCSV = () => {
    const header = 'Position,Residue,Type,Probability\n'
    const rows = sortedPredictions
      .map((p) => `${p.position},${p.residue},${p.site_type},${p.probability}`)
      .join('\n')
    const blob = new Blob([header + rows], { type: 'text/csv' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `glyco_prediction_${results.prediction_id}.csv`
    a.click()
    URL.revokeObjectURL(url)
  }

  return (
    <div style={styles.card}>
      <div style={styles.titleRow}>
        <div>
          <h3 style={styles.title}>
            Prediction Results
            {results.name && (
              <span style={styles.jobName}> - {results.name}</span>
            )}
          </h3>
        </div>
        <div style={styles.titleActions}>
          <button onClick={exportCSV} style={styles.csvButton}>
            Export CSV
          </button>
          {isAuthenticated && results.prediction_id && (
            <button
              onClick={() => setShareOpen(true)}
              style={styles.shareButton}
            >
              Share
            </button>
          )}
        </div>
      </div>

      <div style={styles.summary}>
        <div style={styles.stat}>
          <span style={styles.statValue}>{results.protein_length}</span>
          <span style={styles.statLabel}>Residues</span>
        </div>
        <div style={styles.stat}>
          <span style={{ ...styles.statValue, color: '#667eea' }}>
            {nLinked.length}
          </span>
          <span style={styles.statLabel}>N-linked</span>
        </div>
        <div style={styles.stat}>
          <span style={{ ...styles.statValue, color: '#ed64a6' }}>
            {oLinked.length}
          </span>
          <span style={styles.statLabel}>O-linked</span>
        </div>
      </div>

      {results.predictions.length > 0 && (
        <div style={styles.tableWrapper}>
          <table style={styles.table}>
            <thead>
              <tr>
                <th style={styles.th}>Position</th>
                <th style={styles.th}>Residue</th>
                <th style={styles.th}>Type</th>
                <th style={styles.th}>Probability</th>
              </tr>
            </thead>
            <tbody>
              {sortedPredictions.map((pred, idx) => {
                const isHighlighted = highlightedResidue === pred.position
                return (
                  <tr
                    key={idx}
                    onClick={() => onSiteClick(pred.position)}
                    style={{
                      ...styles.row,
                      background: isHighlighted
                        ? 'rgba(251,191,36,0.15)'
                        : idx % 2 === 0
                          ? 'transparent'
                          : 'rgba(255,255,255,0.02)',
                      cursor: 'pointer',
                    }}
                  >
                    <td style={styles.td}>{pred.position}</td>
                    <td style={{ ...styles.td, fontFamily: 'monospace', fontWeight: 600 }}>
                      {pred.residue}
                    </td>
                    <td style={styles.td}>
                      <span
                        style={{
                          ...styles.badge,
                          background:
                            pred.site_type === 'N-linked' ? '#667eea' : '#ed64a6',
                        }}
                      >
                        {pred.site_type}
                      </span>
                    </td>
                    <td style={styles.td}>
                      <div style={styles.probBar}>
                        <div
                          style={{
                            ...styles.probFill,
                            width: `${pred.probability * 100}%`,
                            background:
                              pred.site_type === 'N-linked'
                                ? '#667eea'
                                : '#ed64a6',
                          }}
                        />
                        <span style={styles.probText}>
                          {(pred.probability * 100).toFixed(1)}%
                        </span>
                      </div>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}

      <div style={styles.footer}>
        <span>Model: v{results.model_version}</span>
        {results.prediction_id != null && <span>ID: {results.prediction_id}</span>}
      </div>

      {isAuthenticated && results.prediction_id && (
        <ShareModal
          isOpen={shareOpen}
          onClose={() => setShareOpen(false)}
          predictionId={results.prediction_id}
        />
      )}
    </div>
  )
}

const styles: Record<string, React.CSSProperties> = {
  card: {
    background: 'rgba(255,255,255,0.06)',
    backdropFilter: 'blur(20px)',
    border: '1px solid rgba(255,255,255,0.1)',
    borderRadius: '16px',
    padding: '1.5rem',
    animation: 'fadeIn 0.5s ease',
  },
  titleRow: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: '1rem',
    flexWrap: 'wrap',
    gap: '0.5rem',
  },
  title: {
    fontSize: '1.125rem',
    margin: 0,
    color: '#e2e8f0',
    fontWeight: 600,
  },
  jobName: {
    color: '#a0aec0',
    fontWeight: 400,
    fontSize: '0.95rem',
  },
  titleActions: {
    display: 'flex',
    gap: '0.5rem',
  },
  csvButton: {
    padding: '0.375rem 0.75rem',
    background: 'rgba(255,255,255,0.08)',
    color: '#a0aec0',
    border: '1px solid rgba(255,255,255,0.12)',
    borderRadius: '6px',
    cursor: 'pointer',
    fontSize: '0.8rem',
    fontWeight: 500,
  },
  shareButton: {
    padding: '0.375rem 0.75rem',
    background: 'transparent',
    color: '#667eea',
    border: '1px solid rgba(102,126,234,0.4)',
    borderRadius: '6px',
    cursor: 'pointer',
    fontSize: '0.8rem',
    fontWeight: 500,
  },
  summary: {
    display: 'flex',
    gap: '2rem',
    marginBottom: '1.5rem',
  },
  stat: {
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
  },
  statValue: {
    fontSize: '1.75rem',
    fontWeight: 'bold',
    color: '#e2e8f0',
  },
  statLabel: {
    fontSize: '0.8rem',
    color: '#718096',
  },
  tableWrapper: {
    overflowX: 'auto',
    maxHeight: '400px',
    overflowY: 'auto',
    borderRadius: '8px',
  },
  table: {
    width: '100%',
    borderCollapse: 'collapse',
  },
  th: {
    textAlign: 'left',
    padding: '0.75rem',
    borderBottom: '1px solid rgba(255,255,255,0.1)',
    fontSize: '0.8rem',
    fontWeight: 600,
    color: '#a0aec0',
    position: 'sticky',
    top: 0,
    background: 'rgba(26,32,44,0.95)',
    zIndex: 1,
  },
  row: {
    transition: 'background 0.15s',
  },
  td: {
    padding: '0.65rem 0.75rem',
    borderBottom: '1px solid rgba(255,255,255,0.04)',
    color: '#e2e8f0',
    fontSize: '0.85rem',
  },
  badge: {
    display: 'inline-block',
    padding: '0.2rem 0.5rem',
    borderRadius: '4px',
    color: 'white',
    fontSize: '0.7rem',
    fontWeight: 600,
  },
  probBar: {
    position: 'relative',
    height: '20px',
    background: 'rgba(255,255,255,0.06)',
    borderRadius: '4px',
    overflow: 'hidden',
    minWidth: '120px',
  },
  probFill: {
    height: '100%',
    transition: 'width 0.3s ease',
    borderRadius: '4px',
  },
  probText: {
    position: 'absolute',
    left: '50%',
    top: '50%',
    transform: 'translate(-50%, -50%)',
    fontSize: '0.7rem',
    fontWeight: 600,
    color: '#e2e8f0',
  },
  footer: {
    marginTop: '1rem',
    paddingTop: '0.75rem',
    borderTop: '1px solid rgba(255,255,255,0.06)',
    display: 'flex',
    justifyContent: 'space-between',
    fontSize: '0.7rem',
    color: '#4a5568',
  },
}

export default PredictionResults
