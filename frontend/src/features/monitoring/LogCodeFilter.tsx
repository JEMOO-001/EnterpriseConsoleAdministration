import { useId, useState } from 'react'

export function LogCodeFilter({ kind }: { kind: 'portal' | 'server' }) {
  const helpId = useId()
  const [codes, setCodes] = useState('')
  return (
    <div>
      <label>
        Log codes
        <input
          name="codes"
          value={codes}
          onChange={(event) => setCodes(event.target.value)}
          maxLength={256}
          aria-describedby={helpId}
        />
      </label>
      <p id={helpId}>
        {kind === 'portal'
          ? 'Exact codes or inclusive ranges, for example 120004, 120100-120110.'
          : 'Exact codes only, for example 40001, 50001. Server ranges are unavailable.'}{' '}
        Up to 16 comma-separated terms, using positive codes from 1 to 999999. Empty selects all
        codes. Codes belong to this source.
      </p>
      <button
        className="button button-secondary"
        type="button"
        disabled={!codes}
        onClick={() => setCodes('')}
      >
        Clear codes
      </button>
    </div>
  )
}
