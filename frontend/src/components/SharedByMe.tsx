import React, { useState, useEffect } from 'react'
import { getMyShares, unsharePrediction, MyShareEntry } from '../api/client'

const SharedByMe: React.FC = () => {
  const [shares, setShares] = useState<MyShareEntry[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const fetchShares = async () => {
    try {
      setLoading(true)
      setError(null)
      const data = await getMyShares()
      setShares(data)
    } catch {
      setError('Failed to load shared predictions.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchShares()
  }, [])

  const handleRevoke = async (shareId: number, predictionId: number, userId: number, username: string) => {
    try {
      await unsharePrediction(predictionId, userId)
      setShares(prev => prev.filter(s => s.share_id !== shareId))
    } catch {
      setError(`Failed to revoke share with ${username}.`)
    }
  }

  if (loading) {
    return (
      <div style={styles.card}>
        <div style={styles.header}>
          <h3 style={styles.title}>Shared By Me</h3>
        </div>
        <p style={styles.emptyText}>Loading...</p>
      </div>
    )
  }

  return (
    <div style={styles.card}>
      <div style={styles.header}>
        <h3 style={styles.title}>Shared By Me</h3>
        <button onClick={fetchShares} style={styles.refreshButton}>
          Refresh
        </button>
      </div>

      {error && <p style={styles.error}>{error}</p>}

      {shares.length === 0 ? (
        <p style={styles.emptyText}>You haven't shared any predictions yet.</p>
      ) : (
        <div style={styles.list}>
          {shares.map(share => (
            <div key={share.share_id} style={styles.item}>
              <div style={styles.itemMain}>
                <div style={styles.itemTop}>
                  <span style={styles.itemId}>Prediction #{share.prediction_id}</span>
                  <span style={styles.itemLength}>{share.protein_length} residues</span>
                </div>
                <div style={styles.itemMeta}>
                  Shared with <strong>{share.shared_with.username}</strong>
                  {' '}({share.shared_with.email})
                  {' '}on {new Date(share.shared_at).toLocaleDateString()}
                  {share.can_edit && <span style={styles.reshareTag}>Can reshare</span>}
                </div>
              </div>
              <div style={styles.itemActions}>
                <button
                  onClick={() => handleRevoke(share.share_id, share.prediction_id, share.shared_with.id, share.shared_with.username)}
                  style={styles.revokeButton}
                >
                  Revoke
                </button>
              </div>
            </div>
          ))}
        </div>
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
  reshareTag: {
    display: 'inline-block',
    marginLeft: '0.5rem',
    fontSize: '0.7rem',
    color: '#667eea',
    background: 'rgba(102,126,234,0.15)',
    padding: '0.1rem 0.4rem',
    borderRadius: '3px',
    verticalAlign: 'middle',
  },
  revokeButton: {
    padding: '0.375rem 0.75rem',
    background: 'transparent',
    color: '#fc8181',
    border: '1px solid rgba(252,129,129,0.3)',
    borderRadius: '6px',
    cursor: 'pointer',
    fontSize: '0.8rem',
  },
}

export default SharedByMe
