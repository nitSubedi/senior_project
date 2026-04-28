import React, { useState, useEffect, useRef } from 'react'
import {
  searchUsers,
  sharePrediction,
  unsharePrediction,
  getPredictionShares,
  User,
  PredictionShareInfo,
} from '../api/client'

interface Props {
  isOpen: boolean
  onClose: () => void
  predictionId: number
}

const ShareModal: React.FC<Props> = ({ isOpen, onClose, predictionId }) => {
  const [query, setQuery] = useState('')
  const [searchResults, setSearchResults] = useState<User[]>([])
  const [shares, setShares] = useState<PredictionShareInfo[]>([])
  const [searching, setSearching] = useState(false)
  const [loadingShares, setLoadingShares] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [success, setSuccess] = useState<string | null>(null)
  const [allowReshare, setAllowReshare] = useState(false)
  const debounceRef = useRef<ReturnType<typeof setTimeout> | null>(null)

  useEffect(() => {
    if (isOpen) {
      document.body.style.overflow = 'hidden'
      fetchShares()
    } else {
      document.body.style.overflow = ''
      setQuery('')
      setSearchResults([])
      setError(null)
      setSuccess(null)
    }
    return () => {
      document.body.style.overflow = ''
    }
  }, [isOpen, predictionId])

  const fetchShares = async () => {
    try {
      setLoadingShares(true)
      const data = await getPredictionShares(predictionId)
      setShares(data)
    } catch {
      // Silently fail — shares list is supplementary
    } finally {
      setLoadingShares(false)
    }
  }

  const handleSearchChange = (value: string) => {
    setQuery(value)
    setError(null)
    setSuccess(null)

    if (debounceRef.current) clearTimeout(debounceRef.current)

    if (value.trim().length < 2) {
      setSearchResults([])
      return
    }

    debounceRef.current = setTimeout(async () => {
      try {
        setSearching(true)
        const users = await searchUsers(value.trim())
        // Filter out users already shared with
        const sharedIds = new Set(shares.map(s => s.user_id))
        setSearchResults(users.filter(u => !sharedIds.has(u.id)))
      } catch {
        setSearchResults([])
      } finally {
        setSearching(false)
      }
    }, 300)
  }

  const handleShare = async (user: User) => {
    try {
      setError(null)
      await sharePrediction({
        prediction_id: predictionId,
        share_with_email: user.email,
        can_edit: allowReshare,
      })
      setSuccess(`Shared with ${user.username}`)
      setQuery('')
      setSearchResults([])
      fetchShares()
    } catch (err: unknown) {
      const apiErr = err as { response?: { data?: { detail?: string } } }
      setError(apiErr.response?.data?.detail || 'Failed to share prediction.')
    }
  }

  const handleUnshare = async (userId: number, username: string) => {
    try {
      setError(null)
      await unsharePrediction(predictionId, userId)
      setSuccess(`Removed ${username}`)
      setShares(prev => prev.filter(s => s.user_id !== userId))
    } catch {
      setError('Failed to remove share.')
    }
  }

  if (!isOpen) return null

  const handleBackdropClick = (e: React.MouseEvent) => {
    if (e.target === e.currentTarget) onClose()
  }

  return (
    <div style={styles.backdrop} onClick={handleBackdropClick}>
      <div style={styles.modal}>
        <button onClick={onClose} style={styles.closeButton} aria-label="Close">
          &times;
        </button>

        <div style={styles.content}>
          <h3 style={styles.title}>Share Prediction #{predictionId}</h3>

          <div style={styles.searchSection}>
            <label style={styles.label}>Share with a user</label>
            <input
              type="text"
              value={query}
              onChange={e => handleSearchChange(e.target.value)}
              placeholder="Search by email or username..."
              style={styles.input}
              autoFocus
            />
            {searching && <div style={styles.hint}>Searching...</div>}

            {searchResults.length > 0 && (
              <div style={styles.dropdown}>
                {searchResults.map(user => (
                  <button
                    key={user.id}
                    onClick={() => handleShare(user)}
                    style={styles.dropdownItem}
                  >
                    <span style={styles.dropdownName}>{user.username}</span>
                    <span style={styles.dropdownEmail}>{user.email}</span>
                  </button>
                ))}
              </div>
            )}
          </div>

          <label style={styles.checkboxLabel}>
            <input
              type="checkbox"
              checked={allowReshare}
              onChange={e => setAllowReshare(e.target.checked)}
              style={styles.checkbox}
            />
            Allow recipient to reshare this prediction
          </label>

          {error && <div style={styles.error}>{error}</div>}
          {success && <div style={styles.success}>{success}</div>}

          <div style={styles.sharesSection}>
            <h4 style={styles.sharesTitle}>Shared with</h4>
            {loadingShares ? (
              <p style={styles.hint}>Loading...</p>
            ) : shares.length === 0 ? (
              <p style={styles.hint}>Not shared with anyone yet.</p>
            ) : (
              <div style={styles.sharesList}>
                {shares.map(share => (
                  <div key={share.share_id} style={styles.shareItem}>
                    <div>
                      <span style={styles.shareName}>{share.username}</span>
                      <span style={styles.shareEmail}>{share.email}</span>
                    </div>
                    <div style={styles.shareActions}>
                      {share.can_edit && <span style={styles.reshareTag}>Can reshare</span>}
                      <button
                        onClick={() => handleUnshare(share.user_id, share.username)}
                        style={styles.removeButton}
                      >
                        Remove
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}

const styles: Record<string, React.CSSProperties> = {
  backdrop: {
    position: 'fixed',
    top: 0,
    left: 0,
    right: 0,
    bottom: 0,
    background: 'rgba(0, 0, 0, 0.5)',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    zIndex: 1000,
  },
  modal: {
    background: 'white',
    borderRadius: '12px',
    position: 'relative',
    maxWidth: '480px',
    width: '90%',
    maxHeight: '90vh',
    overflow: 'auto',
    boxShadow: '0 20px 60px rgba(0, 0, 0, 0.2)',
  },
  closeButton: {
    position: 'absolute',
    top: '1rem',
    right: '1rem',
    background: 'none',
    border: 'none',
    fontSize: '1.5rem',
    cursor: 'pointer',
    color: '#999',
    width: '32px',
    height: '32px',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    borderRadius: '50%',
  },
  content: {
    padding: '2rem',
  },
  title: {
    fontSize: '1.25rem',
    fontWeight: 600,
    marginBottom: '1.5rem',
    marginTop: 0,
  },
  searchSection: {
    position: 'relative' as const,
    marginBottom: '1rem',
  },
  label: {
    display: 'block',
    fontSize: '0.875rem',
    fontWeight: 500,
    marginBottom: '0.5rem',
    color: '#333',
  },
  input: {
    width: '100%',
    padding: '0.625rem 0.75rem',
    border: '1px solid #ddd',
    borderRadius: '6px',
    fontSize: '0.875rem',
    outline: 'none',
    boxSizing: 'border-box' as const,
  },
  hint: {
    fontSize: '0.8rem',
    color: '#999',
    marginTop: '0.375rem',
  },
  dropdown: {
    position: 'absolute' as const,
    top: '100%',
    left: 0,
    right: 0,
    background: 'white',
    border: '1px solid #ddd',
    borderRadius: '6px',
    boxShadow: '0 4px 12px rgba(0,0,0,0.1)',
    zIndex: 10,
    marginTop: '0.25rem',
    maxHeight: '200px',
    overflow: 'auto',
  },
  dropdownItem: {
    display: 'flex',
    alignItems: 'center',
    gap: '0.5rem',
    width: '100%',
    padding: '0.625rem 0.75rem',
    border: 'none',
    background: 'none',
    cursor: 'pointer',
    textAlign: 'left' as const,
    fontSize: '0.875rem',
    borderBottom: '1px solid #f0f0f0',
  },
  dropdownName: {
    fontWeight: 500,
  },
  dropdownEmail: {
    color: '#888',
    fontSize: '0.8rem',
  },
  error: {
    background: '#fee',
    border: '1px solid #fcc',
    color: '#c00',
    padding: '0.625rem 0.75rem',
    borderRadius: '6px',
    fontSize: '0.8rem',
    marginBottom: '1rem',
  },
  success: {
    background: '#efd',
    border: '1px solid #bda',
    color: '#260',
    padding: '0.625rem 0.75rem',
    borderRadius: '6px',
    fontSize: '0.8rem',
    marginBottom: '1rem',
  },
  sharesSection: {
    borderTop: '1px solid #eee',
    paddingTop: '1rem',
  },
  sharesTitle: {
    fontSize: '0.95rem',
    fontWeight: 600,
    margin: '0 0 0.75rem 0',
  },
  sharesList: {
    display: 'flex',
    flexDirection: 'column' as const,
    gap: '0.5rem',
  },
  shareItem: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    padding: '0.5rem 0.75rem',
    border: '1px solid #eee',
    borderRadius: '6px',
  },
  shareName: {
    fontWeight: 500,
    fontSize: '0.875rem',
    marginRight: '0.5rem',
  },
  shareEmail: {
    color: '#888',
    fontSize: '0.8rem',
  },
  checkboxLabel: {
    display: 'flex',
    alignItems: 'center',
    gap: '0.5rem',
    fontSize: '0.85rem',
    color: '#555',
    marginBottom: '1rem',
    cursor: 'pointer',
  },
  checkbox: {
    width: '16px',
    height: '16px',
    cursor: 'pointer',
  },
  shareActions: {
    display: 'flex',
    alignItems: 'center',
    gap: '0.5rem',
    flexShrink: 0,
  },
  reshareTag: {
    fontSize: '0.7rem',
    color: '#667eea',
    background: 'rgba(102,126,234,0.1)',
    padding: '0.15rem 0.4rem',
    borderRadius: '3px',
    whiteSpace: 'nowrap' as const,
  },
  removeButton: {
    padding: '0.25rem 0.625rem',
    background: 'transparent',
    color: '#c00',
    border: '1px solid #fcc',
    borderRadius: '4px',
    cursor: 'pointer',
    fontSize: '0.75rem',
    flexShrink: 0,
  },
}

export default ShareModal
