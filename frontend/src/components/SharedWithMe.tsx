import React, { useState, useEffect } from 'react'
import { getSharedWithMe, getPrediction, SharedPrediction, PredictionResponse } from '../api/client'
import ShareModal from './ShareModal'

interface Props {
  onLoadPrediction: (result: PredictionResponse, sequence: string) => void
}

const SharedWithMe: React.FC<Props> = ({ onLoadPrediction }) => {
  const [shared, setShared] = useState<SharedPrediction[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [loadingId, setLoadingId] = useState<number | null>(null)
  const [shareModalPredictionId, setShareModalPredictionId] = useState<number | null>(null)

  const fetchShared = async () => {
    try {
      setLoading(true)
      setError(null)
      const data = await getSharedWithMe()
      setShared(data)
    } catch {
      setError('Failed to load shared predictions.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchShared()
  }, [])

  const handleLoad = async (predictionId: number) => {
    try {
      setLoadingId(predictionId)
      const result = await getPrediction(predictionId)
      onLoadPrediction(result, '')
    } catch {
      setError('Failed to load shared prediction.')
    } finally {
      setLoadingId(null)
    }
  }

  if (loading) {
    return (
      <div style={styles.card}>
        <h3 style={styles.title}>Shared with Me</h3>
        <p style={styles.emptyText}>Loading...</p>
      </div>
    )
  }

  if (shared.length === 0 && !error) return null

  return (
    <div style={styles.card}>
      <div style={styles.header}>
        <h3 style={styles.title}>Shared with Me</h3>
        <button onClick={fetchShared} style={styles.refreshButton}>
          Refresh
        </button>
      </div>

      {error && <p style={styles.error}>{error}</p>}

      <div style={styles.list}>
        {shared.map(sp => (
          <div key={sp.share_id} style={styles.item}>
            <div style={styles.itemMain}>
              <div style={styles.itemTop}>
                <span style={styles.itemId}>#{sp.prediction_id}</span>
                <span style={styles.itemLength}>{sp.protein_length} residues</span>
                <span style={styles.itemVersion}>v{sp.model_version}</span>
              </div>
              <div style={styles.itemMeta}>
                Shared by <strong>{sp.shared_by.username}</strong>
                {' '}on {new Date(sp.shared_at).toLocaleDateString()}
              </div>
            </div>
            <div style={styles.itemActions}>
              <button
                onClick={() => handleLoad(sp.prediction_id)}
                style={styles.loadButton}
                disabled={loadingId === sp.prediction_id}
              >
                {loadingId === sp.prediction_id ? 'Loading...' : 'View'}
              </button>
              {sp.can_edit && (
                <button
                  onClick={() => setShareModalPredictionId(sp.prediction_id)}
                  style={styles.shareButton}
                >
                  Share
                </button>
              )}
            </div>
          </div>
        ))}
      </div>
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
  itemLength: {
    fontSize: '0.8rem',
    color: '#718096',
  },
  itemVersion: {
    fontSize: '0.7rem',
    color: '#4a5568',
    background: 'rgba(255,255,255,0.06)',
    padding: '0.125rem 0.375rem',
    borderRadius: '3px',
  },
  itemMeta: {
    fontSize: '0.8rem',
    color: '#718096',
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
}

export default SharedWithMe
