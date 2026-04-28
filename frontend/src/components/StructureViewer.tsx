import React, { useRef, useEffect, useState } from 'react'
import { SitePrediction } from '../api/client'

interface Props {
  pdbData: string | null
  predictions: SitePrediction[]
  isLoading: boolean
  error: string | null
  highlightedResidue: number | null
}

const StructureViewer: React.FC<Props> = ({
  pdbData,
  predictions,
  isLoading,
  error,
  highlightedResidue,
}) => {
  const containerRef = useRef<HTMLDivElement>(null)
  const viewerRef = useRef<any>(null)
  const [viewerReady, setViewerReady] = useState(false)

  useEffect(() => {
    if (!pdbData || !containerRef.current) return

    let cancelled = false

    const init = async () => {
      const $3Dmol = await import('3dmol')
      if (cancelled || !containerRef.current) return

      if (viewerRef.current) {
        viewerRef.current.clear()
        viewerRef.current.removeAllModels()
      } else {
        viewerRef.current = $3Dmol.createViewer(containerRef.current, {
          backgroundColor: '0x0a0a1a',
          antialias: true,
        })
      }

      const viewer = viewerRef.current
      viewer.addModel(pdbData, 'pdb')

      // Base cartoon style
      viewer.setStyle({}, {
        cartoon: { color: 'white', opacity: 0.85 },
      })

      // Highlight glycosylation sites
      predictions.forEach((pred) => {
        const color = pred.site_type === 'N-linked' ? '#667eea' : '#ed64a6'
        viewer.addStyle(
          { resi: pred.position },
          {
            cartoon: { color },
            stick: { radius: 0.15, color },
          }
        )
      })

      viewer.zoomTo()
      viewer.zoom(0.9, 300)
      viewer.render()
      setViewerReady(true)
    }

    init()

    return () => { cancelled = true }
  }, [pdbData, predictions])

  // Handle highlighted residue changes
  useEffect(() => {
    if (!viewerRef.current || !viewerReady || !pdbData) return

    const viewer = viewerRef.current

    // Reset styles
    viewer.setStyle({}, {
      cartoon: { color: 'white', opacity: 0.85 },
    })

    predictions.forEach((pred) => {
      const color = pred.site_type === 'N-linked' ? '#667eea' : '#ed64a6'
      viewer.addStyle(
        { resi: pred.position },
        {
          cartoon: { color },
          stick: { radius: 0.15, color },
        }
      )
    })

    if (highlightedResidue) {
      viewer.addStyle(
        { resi: highlightedResidue },
        {
          sphere: { radius: 0.8, color: '#fbbf24', opacity: 0.9 },
        }
      )
      viewer.zoomTo({ resi: highlightedResidue }, 500)
    }

    viewer.render()
  }, [highlightedResidue, viewerReady, pdbData, predictions])

  // Resize handler
  useEffect(() => {
    const handleResize = () => viewerRef.current?.resize()
    window.addEventListener('resize', handleResize)
    return () => window.removeEventListener('resize', handleResize)
  }, [])

  return (
    <div style={styles.card}>
      <h3 style={styles.title}>3D Structure</h3>

      {isLoading && (
        <div style={styles.skeleton}>
          <div style={styles.spinner} />
          <p style={styles.loadingText}>Predicting 3D structure with ESMFold...</p>
          <p style={styles.loadingHint}>This can take up to 2 minutes</p>
        </div>
      )}

      {error && !isLoading && (
        <div style={styles.errorContainer}>
          <p style={styles.errorText}>{error}</p>
        </div>
      )}

      {!isLoading && !error && !pdbData && (
        <div style={styles.skeleton}>
          <p style={styles.placeholderText}>
            Submit a sequence to view its predicted 3D structure
          </p>
        </div>
      )}

      <div
        ref={containerRef}
        style={{
          ...styles.viewer,
          display: pdbData && !isLoading ? 'block' : 'none',
        }}
      />

      {pdbData && !isLoading && (
        <div style={styles.legend}>
          <span style={styles.legendItem}>
            <span style={{ ...styles.dot, background: '#667eea' }} />
            N-linked
          </span>
          <span style={styles.legendItem}>
            <span style={{ ...styles.dot, background: '#ed64a6' }} />
            O-linked
          </span>
          {highlightedResidue && (
            <span style={styles.legendItem}>
              <span style={{ ...styles.dot, background: '#fbbf24' }} />
              Selected
            </span>
          )}
        </div>
      )}
    </div>
  )
}

const styles: Record<string, React.CSSProperties> = {
  card: {
    background: 'rgba(255,255,255,0.08)',
    backdropFilter: 'blur(20px)',
    border: '1px solid rgba(255,255,255,0.12)',
    borderRadius: '16px',
    padding: '1.25rem',
    display: 'flex',
    flexDirection: 'column',
  },
  title: {
    margin: '0 0 0.75rem 0',
    fontSize: '1rem',
    fontWeight: 600,
    color: '#e2e8f0',
  },
  viewer: {
    width: '100%',
    height: '420px',
    borderRadius: '12px',
    overflow: 'hidden',
    position: 'relative',
  },
  skeleton: {
    width: '100%',
    height: '420px',
    borderRadius: '12px',
    background: 'rgba(255,255,255,0.04)',
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    justifyContent: 'center',
    gap: '0.75rem',
  },
  spinner: {
    width: '40px',
    height: '40px',
    border: '3px solid rgba(255,255,255,0.1)',
    borderTopColor: '#667eea',
    borderRadius: '50%',
    animation: 'spin 1s linear infinite',
  },
  loadingText: {
    color: '#a0aec0',
    fontSize: '0.875rem',
    margin: 0,
  },
  loadingHint: {
    color: '#718096',
    fontSize: '0.75rem',
    margin: 0,
  },
  placeholderText: {
    color: '#718096',
    fontSize: '0.875rem',
    margin: 0,
    textAlign: 'center',
    padding: '0 2rem',
  },
  errorContainer: {
    width: '100%',
    height: '420px',
    borderRadius: '12px',
    background: 'rgba(245,101,101,0.08)',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    padding: '2rem',
  },
  errorText: {
    color: '#fc8181',
    fontSize: '0.875rem',
    textAlign: 'center',
    margin: 0,
  },
  legend: {
    display: 'flex',
    gap: '1rem',
    marginTop: '0.75rem',
    paddingTop: '0.75rem',
    borderTop: '1px solid rgba(255,255,255,0.08)',
  },
  legendItem: {
    display: 'flex',
    alignItems: 'center',
    gap: '0.375rem',
    fontSize: '0.75rem',
    color: '#a0aec0',
  },
  dot: {
    width: '10px',
    height: '10px',
    borderRadius: '50%',
    display: 'inline-block',
  },
}

export default StructureViewer
