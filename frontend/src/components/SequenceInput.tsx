import React, { useState } from 'react'

interface Props {
  onSubmit: (sequence: string, name?: string) => void
  loading: boolean
}

const EXAMPLE_SEQUENCE = `MKTLLLTLVVVTIVCLDLGYTFQTQGTFSDVSVNNPQQSWAQSGFKVGNG
ETWVGADSITLVNKDDTYYSKVWNKGESTTLAPRTVTGSSSFSNLTNTASVSNKVT`

const sanitizeJobName = (input: string): string => {
  let cleaned = input.replace(/<[^>]*>/g, '')
  cleaned = cleaned.replace(/[^\w\s\-.,()/#]/g, '')
  return cleaned
}

const SequenceInput: React.FC<Props> = ({ onSubmit, loading }) => {
  const [sequence, setSequence] = useState('')
  const [jobName, setJobName] = useState('')

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    const cleaned = sequence.replace(/\s/g, '').toUpperCase()
    if (cleaned.length >= 10) {
      onSubmit(cleaned, jobName.trim() || undefined)
    }
  }

  const loadExample = () => {
    setSequence(EXAMPLE_SEQUENCE)
  }

  return (
    <form onSubmit={handleSubmit} style={styles.form}>
      <div style={styles.row}>
        <div style={styles.nameGroup}>
          <label style={styles.label}>Job Name (optional)</label>
          <input
            type="text"
            value={jobName}
            onChange={(e) => setJobName(sanitizeJobName(e.target.value))}
            placeholder="e.g. Fetuin-A analysis"
            maxLength={255}
            style={styles.nameInput}
          />
        </div>
      </div>

      <div style={styles.inputGroup}>
        <label style={styles.label}>
          Protein Sequence (FASTA or raw sequence)
        </label>
        <textarea
          value={sequence}
          onChange={(e) => setSequence(e.target.value)}
          placeholder="Paste your protein sequence here..."
          style={styles.textarea}
          rows={6}
        />
      </div>

      <div style={styles.actions}>
        <button
          type="button"
          onClick={loadExample}
          style={styles.exampleButton}
        >
          Load Example
        </button>
        <button
          type="submit"
          disabled={loading || sequence.replace(/\s/g, '').length < 10}
          style={{
            ...styles.submitButton,
            opacity: loading ? 0.6 : 1,
          }}
        >
          {loading ? 'Predicting...' : 'Predict Glycosylation Sites'}
        </button>
      </div>
    </form>
  )
}

const styles: Record<string, React.CSSProperties> = {
  form: {
    background: 'rgba(255,255,255,0.06)',
    backdropFilter: 'blur(20px)',
    border: '1px solid rgba(255,255,255,0.1)',
    padding: '1.5rem',
    borderRadius: '16px',
  },
  row: {
    marginBottom: '1rem',
  },
  nameGroup: {
    maxWidth: '360px',
  },
  inputGroup: {
    marginBottom: '1rem',
  },
  label: {
    display: 'block',
    marginBottom: '0.5rem',
    fontWeight: 500,
    fontSize: '0.875rem',
    color: '#cbd5e0',
  },
  nameInput: {
    width: '100%',
    padding: '0.6rem 0.75rem',
    fontSize: '0.875rem',
    background: 'rgba(255,255,255,0.06)',
    border: '1px solid rgba(255,255,255,0.12)',
    borderRadius: '8px',
    color: '#e2e8f0',
    outline: 'none',
    boxSizing: 'border-box',
  },
  textarea: {
    width: '100%',
    padding: '0.75rem',
    fontSize: '0.875rem',
    fontFamily: 'monospace',
    background: 'rgba(255,255,255,0.06)',
    border: '1px solid rgba(255,255,255,0.12)',
    borderRadius: '8px',
    resize: 'vertical',
    color: '#e2e8f0',
    outline: 'none',
    boxSizing: 'border-box',
  },
  actions: {
    display: 'flex',
    gap: '1rem',
    justifyContent: 'flex-end',
  },
  exampleButton: {
    padding: '0.75rem 1.5rem',
    border: '1px solid rgba(102,126,234,0.5)',
    background: 'transparent',
    color: '#667eea',
    borderRadius: '8px',
    cursor: 'pointer',
    fontSize: '0.875rem',
    fontWeight: 500,
  },
  submitButton: {
    padding: '0.75rem 1.5rem',
    border: 'none',
    background: 'linear-gradient(135deg, #667eea 0%, #764ba2 100%)',
    color: 'white',
    borderRadius: '8px',
    cursor: 'pointer',
    fontSize: '0.875rem',
    fontWeight: 600,
  },
}

export default SequenceInput
