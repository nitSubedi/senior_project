import React, { useState, useEffect, useCallback } from 'react'
import { AuthProvider, useAuth } from './context/AuthContext'
import SequenceInput from './components/SequenceInput'
import PredictionResults from './components/PredictionResults'
import PredictionTabs from './components/PredictionTabs'
import SequenceViewer from './components/SequenceViewer'
import StructureViewer from './components/StructureViewer'
import SummaryCharts from './components/SummaryCharts'
import AuthModal from './components/AuthModal'
import { predictGlycosylation, predictStructure, PredictionResponse } from './api/client'

interface ApiError {
  response?: {
    status?: number
    data?: {
      detail?: {
        error?: string
        message?: string
        title?: string
      } | string
    }
  }
}

interface ErrorInfo {
  title: string
  message: string
  type: 'model_unavailable' | 'validation' | 'generic'
}

const AppContent: React.FC = () => {
  const { user, isAuthenticated, isLoading, logout } = useAuth()
  const [sequence, setSequence] = useState('')
  const [results, setResults] = useState<PredictionResponse | null>(null)
  const [historyKey, setHistoryKey] = useState(0)
  const [loading, setLoading] = useState(false)
  const [loadingMessage, setLoadingMessage] = useState<string | null>(null)
  const [error, setError] = useState<ErrorInfo | null>(null)
  const [authModalOpen, setAuthModalOpen] = useState(false)
  const [authMode, setAuthMode] = useState<'login' | 'register'>('login')

  // 3D structure state
  const [pdbData, setPdbData] = useState<string | null>(null)
  const [structureLoading, setStructureLoading] = useState(false)
  const [structureError, setStructureError] = useState<string | null>(null)

  // Cross-component highlight state
  const [highlightedResidue, setHighlightedResidue] = useState<number | null>(null)

  useEffect(() => {
    if (!isAuthenticated) {
      setResults(null)
      setSequence('')
      setPdbData(null)
      setStructureError(null)
    }
  }, [isAuthenticated])

  const handleResidueClick = useCallback((position: number) => {
    setHighlightedResidue((prev) => (prev === position ? null : position))
  }, [])

  const fetchStructure = async (seq: string) => {
    if (seq.length > 400) {
      setStructureError(`Sequence too long for ESMFold (${seq.length} > 400 residues)`)
      return
    }
    setStructureLoading(true)
    setStructureError(null)
    setPdbData(null)
    try {
      const res = await predictStructure(seq)
      if (res.pdb_data) {
        setPdbData(res.pdb_data)
      } else {
        setStructureError(res.error || 'Failed to predict structure')
      }
    } catch (err) {
      const apiErr = err as ApiError
      if (apiErr.response?.status === 504) {
        setStructureError('Structure prediction timed out. The sequence may be too complex for the free ESMFold API.')
      } else {
        setStructureError('Structure prediction request failed')
      }
    } finally {
      setStructureLoading(false)
    }
  }

  const handlePredict = async (seq: string, name?: string) => {
    setLoading(true)
    setLoadingMessage(null)
    setError(null)
    setSequence(seq)
    setResults(null)
    setPdbData(null)
    setStructureError(null)
    setHighlightedResidue(null)

    // Timed messages so the user knows what's happening during long waits
    const t1 = setTimeout(() => setLoadingMessage('Running GPU inference...'), 3000)
    const t2 = setTimeout(() => setLoadingMessage('Your job is queued — the GPU is busy with another prediction. Hang tight...'), 10000)
    const t3 = setTimeout(() => setLoadingMessage('Still waiting in queue — large sequences take longer on the GPU...'), 30000)

    try {
      const response = await predictGlycosylation(seq, name)
      setResults(response)
      setHistoryKey((prev) => prev + 1)

      // Fire structure prediction in background
      fetchStructure(seq)
    } catch (err) {
      const apiError = err as ApiError

      if (apiError.response?.status === 504) {
        setError({
          type: 'generic',
          title: 'Request Timed Out',
          message: 'The prediction took too long to complete. This can happen with very long sequences or when the server is under heavy load. Please try again.',
        })
        return
      }

      if (apiError.response?.status === 503) {
        const detail = apiError.response?.data?.detail
        if (typeof detail === 'object' && detail?.error === 'model_not_available') {
          setError({
            type: 'model_unavailable',
            title: detail.title || 'Model Not Available',
            message: detail.message || 'The prediction model is not available right now.',
          })
          return
        }
      }

      const detail = apiError.response?.data?.detail
      let message = 'Prediction failed. Please try again.'
      if (typeof detail === 'string') {
        message = detail
      } else if (typeof detail === 'object' && detail?.message) {
        message = detail.message
      }

      setError({ type: 'generic', title: 'Error', message })
    } finally {
      clearTimeout(t1)
      clearTimeout(t2)
      clearTimeout(t3)
      setLoading(false)
      setLoadingMessage(null)
    }
  }

  const handleLoadPrediction = (result: PredictionResponse, seq: string) => {
    const fullSequence = result.sequence || seq
    setResults(result)
    setHighlightedResidue(null)
    setPdbData(null)
    setStructureError(null)
    if (fullSequence) {
      setSequence(fullSequence)
      fetchStructure(fullSequence)
    }
  }

  const openLogin = () => {
    setAuthMode('login')
    setAuthModalOpen(true)
  }

  const openRegister = () => {
    setAuthMode('register')
    setAuthModalOpen(true)
  }

  return (
    <div style={styles.container}>
      {/* Global CSS for animations */}
      <style>{`
        @keyframes fadeIn {
          from { opacity: 0; transform: translateY(10px); }
          to { opacity: 1; transform: translateY(0); }
        }
        @keyframes spin {
          to { transform: rotate(360deg); }
        }
        * { box-sizing: border-box; }
        ::-webkit-scrollbar { width: 6px; height: 6px; }
        ::-webkit-scrollbar-track { background: rgba(255,255,255,0.03); border-radius: 3px; }
        ::-webkit-scrollbar-thumb { background: rgba(255,255,255,0.12); border-radius: 3px; }
        ::-webkit-scrollbar-thumb:hover { background: rgba(255,255,255,0.2); }
      `}</style>

      <header style={styles.header}>
        <div style={styles.headerContent}>
          <div>
            <h1 style={styles.title}>GlycoPredict</h1>
            <p style={styles.subtitle}>
              Predict N-linked and O-linked glycosylation sites in protein sequences
            </p>
          </div>

          <div style={styles.authSection}>
            {isLoading ? (
              <span style={styles.loadingText}>Loading...</span>
            ) : isAuthenticated && user ? (
              <div style={styles.userInfo}>
                <span style={styles.username}>{user.username}</span>
                <button onClick={logout} style={styles.logoutButton}>
                  Sign Out
                </button>
              </div>
            ) : (
              <div style={styles.authButtons}>
                <button onClick={openLogin} style={styles.loginButton}>
                  Sign In
                </button>
                <button onClick={openRegister} style={styles.registerButton}>
                  Create Account
                </button>
              </div>
            )}
          </div>
        </div>
      </header>

      <main style={styles.main}>
        {!isAuthenticated && (
          <div style={styles.banner}>
            <span style={styles.bannerIcon}>i</span>
            <span>
              <strong>Sign in</strong> to save your predictions and share them with collaborators.
            </span>
          </div>
        )}

        <SequenceInput onSubmit={handlePredict} loading={loading} />

        {loading && loadingMessage && (
          <div style={styles.queueBanner}>
            <div style={styles.queueSpinner} />
            <span>{loadingMessage}</span>
          </div>
        )}

        {error && (
          <div style={error.type === 'model_unavailable' ? styles.modelError : styles.error}>
            <div style={styles.errorTitle}>{error.title}</div>
            <div style={styles.errorMessage}>{error.message}</div>
            {error.type === 'model_unavailable' && (
              <div style={styles.errorHint}>
                The deep learning model is currently being trained on glycosylation data.
                This feature will be available soon.
              </div>
            )}
          </div>
        )}

        {results && (
          <div style={styles.resultsArea}>
            {/* Top row: Sequence Viewer + 3D Structure */}
            <div style={styles.topGrid}>
              <SequenceViewer
                sequence={sequence}
                predictions={results.predictions}
                highlightedResidue={highlightedResidue}
                onResidueClick={handleResidueClick}
              />
              <StructureViewer
                pdbData={pdbData}
                predictions={results.predictions}
                isLoading={structureLoading}
                error={structureError}
                highlightedResidue={highlightedResidue}
              />
            </div>

            {/* Summary Charts */}
            <SummaryCharts
              predictions={results.predictions}
              proteinLength={results.protein_length}
            />

            {/* Results Table */}
            <PredictionResults
              results={results}
              highlightedResidue={highlightedResidue}
              onSiteClick={handleResidueClick}
            />
          </div>
        )}

        {isAuthenticated && (
          <PredictionTabs historyKey={historyKey} onLoadPrediction={handleLoadPrediction} />
        )}
      </main>

      <footer style={styles.footer}>
        <p>Senior Project - Glycosylation Site Prediction using Deep Learning</p>
      </footer>

      <AuthModal
        isOpen={authModalOpen}
        onClose={() => setAuthModalOpen(false)}
        initialMode={authMode}
      />
    </div>
  )
}

const App: React.FC = () => {
  return (
    <AuthProvider>
      <AppContent />
    </AuthProvider>
  )
}

const styles: Record<string, React.CSSProperties> = {
  container: {
    minHeight: '100vh',
    display: 'flex',
    flexDirection: 'column',
    background: 'linear-gradient(135deg, #0f0c29 0%, #1a1a2e 40%, #16213e 100%)',
    color: '#e2e8f0',
  },
  header: {
    background: 'rgba(255,255,255,0.04)',
    backdropFilter: 'blur(20px)',
    borderBottom: '1px solid rgba(255,255,255,0.08)',
    color: 'white',
    padding: '1.5rem 2rem',
  },
  headerContent: {
    maxWidth: '1400px',
    margin: '0 auto',
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    flexWrap: 'wrap',
    gap: '1rem',
  },
  title: {
    fontSize: '1.75rem',
    marginBottom: '0.25rem',
    fontWeight: 700,
    background: 'linear-gradient(135deg, #667eea 0%, #764ba2 100%)',
    WebkitBackgroundClip: 'text',
    WebkitTextFillColor: 'transparent',
  },
  subtitle: {
    fontSize: '0.9rem',
    opacity: 0.6,
    color: '#a0aec0',
  },
  authSection: {
    display: 'flex',
    alignItems: 'center',
  },
  loadingText: {
    opacity: 0.6,
    color: '#a0aec0',
  },
  userInfo: {
    display: 'flex',
    alignItems: 'center',
    gap: '1rem',
  },
  username: {
    fontWeight: 500,
    color: '#e2e8f0',
  },
  logoutButton: {
    padding: '0.5rem 1rem',
    background: 'rgba(255,255,255,0.08)',
    color: '#a0aec0',
    border: '1px solid rgba(255,255,255,0.12)',
    borderRadius: '8px',
    cursor: 'pointer',
    fontSize: '0.875rem',
    fontWeight: 500,
  },
  authButtons: {
    display: 'flex',
    gap: '0.75rem',
  },
  loginButton: {
    padding: '0.5rem 1rem',
    background: 'transparent',
    color: '#a0aec0',
    border: '1px solid rgba(255,255,255,0.2)',
    borderRadius: '8px',
    cursor: 'pointer',
    fontSize: '0.875rem',
    fontWeight: 500,
  },
  registerButton: {
    padding: '0.5rem 1rem',
    background: 'linear-gradient(135deg, #667eea 0%, #764ba2 100%)',
    color: 'white',
    border: 'none',
    borderRadius: '8px',
    cursor: 'pointer',
    fontSize: '0.875rem',
    fontWeight: 600,
  },
  main: {
    flex: 1,
    maxWidth: '1400px',
    margin: '0 auto',
    padding: '2rem',
    width: '100%',
    boxSizing: 'border-box',
  },
  banner: {
    background: 'rgba(102,126,234,0.1)',
    border: '1px solid rgba(102,126,234,0.2)',
    borderRadius: '12px',
    padding: '1rem 1.25rem',
    marginBottom: '1.5rem',
    display: 'flex',
    alignItems: 'center',
    gap: '0.75rem',
    color: '#a0aec0',
  },
  bannerIcon: {
    width: '20px',
    height: '20px',
    borderRadius: '50%',
    background: '#667eea',
    color: 'white',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    fontSize: '0.75rem',
    fontWeight: 700,
    flexShrink: 0,
  },
  resultsArea: {
    marginTop: '1.5rem',
    display: 'flex',
    flexDirection: 'column',
    gap: '1.25rem',
    animation: 'fadeIn 0.4s ease',
  },
  topGrid: {
    display: 'grid',
    gridTemplateColumns: '1fr 1fr',
    gap: '1.25rem',
  },
  error: {
    background: 'rgba(252,129,129,0.1)',
    border: '1px solid rgba(252,129,129,0.2)',
    color: '#fc8181',
    padding: '1.25rem',
    borderRadius: '12px',
    marginTop: '1.5rem',
  },
  modelError: {
    background: 'rgba(251,191,36,0.1)',
    border: '1px solid rgba(251,191,36,0.2)',
    color: '#fbbf24',
    padding: '1.5rem',
    borderRadius: '12px',
    marginTop: '1.5rem',
    textAlign: 'center' as const,
  },
  errorTitle: {
    fontSize: '1.125rem',
    fontWeight: 600,
    marginBottom: '0.5rem',
  },
  errorMessage: {
    fontSize: '0.95rem',
    lineHeight: 1.5,
  },
  errorHint: {
    marginTop: '1rem',
    paddingTop: '1rem',
    borderTop: '1px solid rgba(255,255,255,0.08)',
    fontSize: '0.875rem',
    opacity: 0.7,
  },
  queueBanner: {
    marginTop: '1rem',
    padding: '0.875rem 1.25rem',
    background: 'rgba(102,126,234,0.1)',
    border: '1px solid rgba(102,126,234,0.25)',
    borderRadius: '12px',
    display: 'flex',
    alignItems: 'center',
    gap: '0.75rem',
    color: '#a0aec0',
    fontSize: '0.875rem',
    animation: 'fadeIn 0.3s ease',
  },
  queueSpinner: {
    width: '16px',
    height: '16px',
    border: '2px solid rgba(255,255,255,0.1)',
    borderTopColor: '#667eea',
    borderRadius: '50%',
    animation: 'spin 1s linear infinite',
    flexShrink: 0,
  },
  footer: {
    background: 'rgba(0,0,0,0.3)',
    color: '#4a5568',
    padding: '1rem',
    textAlign: 'center',
    fontSize: '0.8rem',
    borderTop: '1px solid rgba(255,255,255,0.04)',
  },
}

export default App
