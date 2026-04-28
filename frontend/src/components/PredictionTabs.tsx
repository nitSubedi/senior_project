import React, { useState } from 'react'
import PredictionHistory from './PredictionHistory'
import SharedWithMe from './SharedWithMe'
import SharedByMe from './SharedByMe'
import { PredictionResponse } from '../api/client'

interface Props {
  historyKey: number
  onLoadPrediction: (result: PredictionResponse, sequence: string) => void
}

type Tab = 'history' | 'shared' | 'my-shares'

const TABS: { id: Tab; label: string }[] = [
  { id: 'history', label: 'My Predictions' },
  { id: 'shared', label: 'Shared With Me' },
  { id: 'my-shares', label: 'Shared By Me' },
]

const PredictionTabs: React.FC<Props> = ({ historyKey, onLoadPrediction }) => {
  const [activeTab, setActiveTab] = useState<Tab>('history')

  return (
    <div style={styles.container}>
      <div style={styles.tabBar}>
        {TABS.map(tab => (
          <button
            key={tab.id}
            onClick={() => setActiveTab(tab.id)}
            style={activeTab === tab.id ? styles.activeTab : styles.tab}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {activeTab === 'history' && (
        <PredictionHistory key={historyKey} onLoadPrediction={onLoadPrediction} />
      )}
      {activeTab === 'shared' && (
        <SharedWithMe onLoadPrediction={onLoadPrediction} />
      )}
      {activeTab === 'my-shares' && (
        <SharedByMe />
      )}
    </div>
  )
}

const styles: Record<string, React.CSSProperties> = {
  container: {
    marginTop: '1.5rem',
  },
  tabBar: {
    display: 'flex',
    gap: '0.25rem',
    marginBottom: '0.75rem',
    background: 'rgba(255,255,255,0.04)',
    padding: '0.25rem',
    borderRadius: '10px',
    width: 'fit-content',
  },
  tab: {
    padding: '0.5rem 1rem',
    background: 'transparent',
    color: '#718096',
    border: 'none',
    borderRadius: '8px',
    cursor: 'pointer',
    fontSize: '0.825rem',
    fontWeight: 500,
    transition: 'all 0.15s',
  },
  activeTab: {
    padding: '0.5rem 1rem',
    background: 'rgba(102,126,234,0.2)',
    color: '#667eea',
    border: 'none',
    borderRadius: '8px',
    cursor: 'pointer',
    fontSize: '0.825rem',
    fontWeight: 600,
    transition: 'all 0.15s',
  },
}

export default PredictionTabs
