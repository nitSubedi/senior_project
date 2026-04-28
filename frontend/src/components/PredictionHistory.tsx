import React, { useState, useEffect } from 'react'
import { getMyPredictions, getPrediction, deletePrediction, PredictionSummary, PredictionResponse } from '../api/client'
import ShareModal from './ShareModal'

interface Props {
  onLoadPrediction: (result: PredictionResponse, sequence: string) => void
}

const PredictionHistory: React.FC<Props> = ({ onLoadPrediction }) => {
  const [predictions, setPredictions] = useState<PredictionSummary[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [loadingId, setLoadingId] = useState<number | null>(null)
  const [shareModalPredictionId, setShareModalPredictionId] = useState<number | null>(null)

  const fetchHistory = async () => {
    try {
      setLoading(true)
      setError(null)
      const data = await getMyPredictions()
      setPredictions(data)
    } catch {
      setError('Failed to load prediction history.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchHistory()
  }, [])

  const handleLoad = async (predictionId: number) => {
    try {
      setLoadingId(predictionId)
      const result = await getPrediction(predictionId)
      const summary = predictions.find(p => p.prediction_id === predictionId)
      const sequence = summary?.sequence_preview?.replace('...', '') || ''
      onLoadPrediction(result, sequence)
    } catch {
      setError('Failed to load prediction.')
    } finally {
      setLoadingId(null)
    }
  }

  const handleDelete = async (predictionId: number) => {
    try {
      await deletePrediction(predictionId)
      setPredictions(prev => prev.filter(p => p.prediction_id !== predictionId))
    } catch {
      setError('Failed to delete prediction.')
    }
  }

  if (loading) {
    return (
      <div style={styles.card}>
        <h3 style={styles.title}>Prediction History</h3>
        <p style={styles.emptyText}>Loading...</p>
      </div>
    )
  }

  return (
    <div style={styles.card}>
      <div style={styles.header}>
        <h3 style={styles.title}>Prediction History</h3>
        <button onClick={fetchHistory} style={styles.refreshButton}>
          Refresh
        </button>
      </div>

      {error && <p style={styles.error}>{error}</p>}

      {predictions.length === 0 ? (
        <p style={styles.emptyText}>No predictions yet. Submit a sequence to get started.</p>
      ) : (
        <div style={styles.list}>
          {predictions.map((pred) => (
            <div key={pred.prediction_id} style={styles.item}>
              <div style={styles.itemMain}>
                <div style={styles.itemTop}>
                  <span style={styles.itemId}>
                    {pred.name || `#${pred.prediction_id}`}
                  </span>
                  {pred.name && (
                    <span style={styles.itemIdSmall}>#{pred.prediction_id}</span>
                  )}
                  <span style={styles.itemLength}>{pred.protein_length} residues</span>
                  <span style={styles.itemSites}>
                    {pred.site_count} site{pred.site_count !== 1 ? 's' : ''}
                  </span>
                  <span style={styles.itemVersion}>v{pred.model_version}</span>
                </div>
                <div style={styles.itemSequence}>
                  {pred.sequence_preview}
                </div>
                <div style={styles.itemDate}>
                  {new Date(pred.created_at).toLocaleString()}
                </div>
              </div>
              <div style={styles.itemActions}>
                <button
                  onClick={() => handleLoad(pred.prediction_id)}
                  style={styles.loadButton}
                  disabled={loadingId === pred.prediction_id}
                >
                  {loadingId === pred.prediction_id ? 'Loading...' : 'View'}
                </button>
                <button
                  onClick={() => setShareModalPredictionId(pred.prediction_id)}
                  style={styles.shareButton}
                >
                  Share
                </button>
                <button
                  onClick={() => handleDelete(pred.prediction_id)}
                  style={styles.deleteButton}
                >
                  Delete
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {shareModalPredictionId !== null && (
        <ShareModal
          isOpen={true}
          onClose={() => setShareModalPredictionId(null)}
          predictionId={shareModalPredictionId}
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
    padding: '1.5rem',
    borderRadius: '16px',
  },
  header: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: '1rem',
  },
  title: {
    fontSize: '1.125rem',
    margin: 0,
    color: '#e2e8f0',
    fontWeight: 600,
  },
  refreshButton: {
    padding: '0.375rem 0.75rem',
    background: 'rgba(255,255,255,0.08)',
    border: '1px solid rgba(255,255,255,0.12)',
    borderRadius: '6px',
    cursor: 'pointer',
    fontSize: '0.8rem',
    color: '#a0aec0',
  },
  error: {
    color: '#fc8181',
    fontSize: '0.875rem',
    marginBottom: '0.5rem',
  },
  emptyText: {
    color: '#718096',
    fontSize: '0.875rem',
    textAlign: 'center' as const,
    padding: '1rem 0',
  },
  list: {
    display: 'flex',
    flexDirection: 'column' as const,
    gap: '0.75rem',
  },
  item: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    padding: '0.75rem 1rem',
    border: '1px solid rgba(255,255,255,0.08)',
    borderRadius: '10px',
    gap: '1rem',
    background: 'rgba(255,255,255,0.02)',
    transition: 'background 0.15s',
  },
  itemMain: {
    flex: 1,
    minWidth: 0,
  },
  itemTop: {
    display: 'flex',
    gap: '0.75rem',
    alignItems: 'center',
    flexWrap: 'wrap' as const,
    marginBottom: '0.25rem',
  },
  itemId: {
    fontWeight: 600,
    color: '#667eea',
    fontSize: '0.875rem',
  },
  itemIdSmall: {
    fontWeight: 400,
    color: '#4a5568',
    fontSize: '0.7rem',
  },
  itemLength: {
    fontSize: '0.8rem',
    color: '#718096',
  },
  itemSites: {
    fontSize: '0.8rem',
    color: '#a0aec0',
    fontWeight: 500,
  },
  itemVersion: {
    fontSize: '0.7rem',
    color: '#4a5568',
    background: 'rgba(255,255,255,0.06)',
    padding: '0.125rem 0.375rem',
    borderRadius: '3px',
  },
  itemSequence: {
    fontFamily: 'monospace',
    fontSize: '0.75rem',
    color: '#4a5568',
    overflow: 'hidden',
    textOverflow: 'ellipsis',
    whiteSpace: 'nowrap' as const,
  },
  itemDate: {
    fontSize: '0.7rem',
    color: '#4a5568',
    marginTop: '0.25rem',
  },
  itemActions: {
    display: 'flex',
    gap: '0.5rem',
    flexShrink: 0,
  },
  loadButton: {
    padding: '0.375rem 0.75rem',
    background: 'linear-gradient(135deg, #667eea 0%, #764ba2 100%)',
    color: 'white',
    border: 'none',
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
  deleteButton: {
    padding: '0.375rem 0.75rem',
    background: 'transparent',
    color: '#fc8181',
    border: '1px solid rgba(252,129,129,0.3)',
    borderRadius: '6px',
    cursor: 'pointer',
    fontSize: '0.8rem',
  },
}

export default PredictionHistory
