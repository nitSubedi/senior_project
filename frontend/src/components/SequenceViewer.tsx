import React, { useMemo } from 'react'
import { SitePrediction } from '../api/client'

interface Props {
  sequence: string
  predictions: SitePrediction[]
  highlightedResidue: number | null
  onResidueClick: (position: number) => void
}

const CHUNK_SIZE = 60

const SequenceViewer: React.FC<Props> = ({
  sequence,
  predictions,
  highlightedResidue,
  onResidueClick,
}) => {
  const predictionMap = useMemo(() => {
    const map = new Map<number, SitePrediction>()
    predictions.forEach((p) => map.set(p.position, p))
    return map
  }, [predictions])

  const chunks = useMemo(() => {
    const result: string[] = []
    for (let i = 0; i < sequence.length; i += CHUNK_SIZE) {
      result.push(sequence.slice(i, i + CHUNK_SIZE))
    }
    return result
  }, [sequence])

  const getResidueColor = (pred: SitePrediction): string => {
    const alpha = 0.3 + pred.probability * 0.7
    return pred.site_type === 'N-linked'
      ? `rgba(102, 126, 234, ${alpha})`
      : `rgba(237, 100, 166, ${alpha})`
  }

  // Build ruler marks
  const buildRuler = (chunkStart: number, chunkLen: number): React.ReactNode => {
    const marks: React.ReactNode[] = []
    for (let i = 0; i < chunkLen; i++) {
      const pos = chunkStart + i + 1
      if (pos % 10 === 0) {
        marks.push(
          <span key={i} style={styles.rulerMark}>|</span>
        )
      } else {
        marks.push(
          <span key={i} style={styles.rulerDot}>
            {pos % 5 === 0 ? '.' : '\u00A0'}
          </span>
        )
      }
    }
    return marks
  }

  // Build heatmap track
  const buildHeatmap = (chunkStart: number, chunkLen: number): React.ReactNode => {
    const cells: React.ReactNode[] = []
    for (let i = 0; i < chunkLen; i++) {
      const pos = chunkStart + i + 1
      const pred = predictionMap.get(pos)
      cells.push(
        <span
          key={i}
          style={{
            ...styles.heatCell,
            background: pred ? getResidueColor(pred) : 'transparent',
          }}
        />
      )
    }
    return cells
  }

  return (
    <div style={styles.card}>
      <h3 style={styles.title}>Sequence Viewer</h3>

      <div style={styles.legend}>
        <span style={styles.legendItem}>
          <span style={{ ...styles.legendColor, background: '#667eea' }} />
          N-linked
        </span>
        <span style={styles.legendItem}>
          <span style={{ ...styles.legendColor, background: '#ed64a6' }} />
          O-linked
        </span>
        <span style={styles.legendHint}>Click a residue to highlight</span>
      </div>

      <div style={styles.sequenceContainer}>
        {chunks.map((chunk, chunkIdx) => {
          const chunkStart = chunkIdx * CHUNK_SIZE
          return (
            <div key={chunkIdx} style={styles.chunkBlock}>
              {/* Ruler */}
              <div style={styles.rulerLine}>
                <span style={styles.lineNumber}>{'\u00A0'.repeat(5)}</span>
                <span style={styles.rulerTrack}>
                  {buildRuler(chunkStart, chunk.length)}
                </span>
              </div>
              {/* Sequence */}
              <div style={styles.sequenceLine}>
                <span style={styles.lineNumber}>
                  {String(chunkStart + 1).padStart(5, '\u00A0')}
                </span>
                <span style={styles.sequence}>
                  {chunk.split('').map((aa, aaIdx) => {
                    const position = chunkStart + aaIdx + 1
                    const pred = predictionMap.get(position)
                    const isHighlighted = highlightedResidue === position
                    return (
                      <span
                        key={aaIdx}
                        onClick={() => onResidueClick(position)}
                        style={{
                          ...styles.residue,
                          background: pred ? getResidueColor(pred) : undefined,
                          color: pred && pred.probability > 0.5 ? 'white' : '#e2e8f0',
                          fontWeight: pred ? 'bold' : 'normal',
                          outline: isHighlighted ? '2px solid #fbbf24' : 'none',
                          outlineOffset: '1px',
                          borderRadius: isHighlighted ? '2px' : '1px',
                        }}
                        title={
                          pred
                            ? `${pred.site_type}: ${(pred.probability * 100).toFixed(1)}%`
                            : `${aa}${position}`
                        }
                      >
                        {aa}
                      </span>
                    )
                  })}
                </span>
              </div>
              {/* Heatmap track */}
              <div style={styles.heatLine}>
                <span style={styles.lineNumber}>{'\u00A0'.repeat(5)}</span>
                <span style={styles.heatTrack}>
                  {buildHeatmap(chunkStart, chunk.length)}
                </span>
              </div>
            </div>
          )
        })}
      </div>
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
  legend: {
    display: 'flex',
    gap: '1.25rem',
    marginBottom: '0.75rem',
    alignItems: 'center',
  },
  legendItem: {
    display: 'flex',
    alignItems: 'center',
    gap: '0.375rem',
    fontSize: '0.75rem',
    color: '#a0aec0',
  },
  legendColor: {
    width: '12px',
    height: '12px',
    borderRadius: '2px',
    display: 'inline-block',
  },
  legendHint: {
    fontSize: '0.7rem',
    color: '#718096',
    marginLeft: 'auto',
    fontStyle: 'italic',
  },
  sequenceContainer: {
    fontFamily: "'JetBrains Mono', 'Fira Code', 'Consolas', monospace",
    fontSize: '0.8rem',
    overflowX: 'auto',
    overflowY: 'auto',
    maxHeight: '400px',
  },
  chunkBlock: {
    marginBottom: '0.25rem',
  },
  rulerLine: {
    whiteSpace: 'pre',
    lineHeight: '1.1',
    userSelect: 'none',
  },
  rulerTrack: {
    letterSpacing: '1px',
  },
  rulerMark: {
    color: '#4a5568',
    fontSize: '0.7rem',
  },
  rulerDot: {
    color: '#2d3748',
    fontSize: '0.7rem',
  },
  sequenceLine: {
    whiteSpace: 'pre',
    lineHeight: '1.6',
  },
  lineNumber: {
    color: '#4a5568',
    marginRight: '0.75rem',
    userSelect: 'none',
    fontSize: '0.75rem',
  },
  sequence: {
    letterSpacing: '1px',
  },
  residue: {
    cursor: 'pointer',
    padding: '0 1px',
    borderRadius: '1px',
    transition: 'background 0.15s',
  },
  heatLine: {
    whiteSpace: 'pre',
    lineHeight: '0.6',
    userSelect: 'none',
  },
  heatTrack: {
    letterSpacing: '1px',
    display: 'inline-flex',
  },
  heatCell: {
    width: '0.58em',
    height: '4px',
    display: 'inline-block',
    borderRadius: '1px',
    marginRight: '0.5px',
  },
}

export default SequenceViewer
