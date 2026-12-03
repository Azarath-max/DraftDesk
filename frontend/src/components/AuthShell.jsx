import Brand from './Brand'

function Step({ done = false, children }) {
  return (
    <div className="flex items-center gap-2.5 text-[11px]">
      <span
        className={`flex h-4 w-4 shrink-0 items-center justify-center rounded-full border text-[9px] ${
          done
            ? 'border-accent/30 bg-accent/10 text-accent'
            : 'border-hairline bg-canvas text-muted'
        }`}
      >
        {done ? '✓' : '•'}
      </span>
      <span className={done ? 'text-muted' : 'font-medium text-ink'}>
        {children}
      </span>
    </div>
  )
}

const stepStates = {
  1: { until: 'ds-mock-until-1', from: 'ds-mock-from-1' },
  2: { until: 'ds-mock-until-2', from: 'ds-mock-from-2' },
  3: { until: 'ds-mock-until-3', from: 'ds-mock-from-3' },
}

function CycleStep({ at, children, doneChildren }) {
  const state = stepStates[at]
  return (
    <div className="relative">
      <div className={state.until}>
        <Step>{children}</Step>
      </div>
      <div className={`${state.from} absolute inset-0`} aria-hidden="true">
        <Step done>{doneChildren || children}</Step>
      </div>
    </div>
  )
}

export default function AuthShell({ children }) {
  return (
    <div className="ds-shell grid min-h-screen lg:grid-cols-[minmax(0,1.05fr)_minmax(0,1fr)]">
      <aside className="ds-auth-aside relative hidden flex-col justify-between overflow-hidden p-10 lg:flex xl:p-14">
        <Brand large />

        <div className="relative max-w-[440px]">
          <p className="ds-eyebrow flex items-center gap-2">
            <span
              className="h-1.5 w-1.5 animate-pulse rounded-full bg-accent/70 motion-reduce:animate-none"
              aria-hidden="true"
            />
            Human-in-the-loop support
          </p>
          <h1 className="mt-3 font-serif text-[42px] leading-[1.08] tracking-[-0.03em] text-ink xl:text-[48px]">
            Drafts move fast.
            <br />
            A person still signs off.
          </h1>
          <p className="mt-4 max-w-[360px] text-[13px] leading-6 text-muted">
            DraftDesk answers from your own knowledge base, writes the reply,
            then waits for a human to approve, edit, or reject it.
          </p>

          <div className="mt-9 rounded-md border border-hairline bg-surface/85 p-4 shadow-hair backdrop-blur-sm">
            <div className="ds-mock-cycle" aria-hidden="true">
              <div className="flex items-center justify-between gap-3">
                <p className="ds-eyebrow">Draft #4821</p>
                <div className="relative h-[22px] w-[110px]">
                  <span className="ds-tag ds-tag-new ds-mock-status-drafting absolute right-0 top-0">
                    Drafting
                  </span>
                  <span className="ds-tag ds-tag-awaiting ds-mock-status-awaiting absolute right-0 top-0">
                    Awaiting review
                  </span>
                  <span className="ds-tag ds-tag-approved ds-mock-status-approved absolute right-0 top-0">
                    Approved
                  </span>
                </div>
              </div>
              <p className="mt-3 text-[13px] leading-6 text-ink">
                “Refunds are available within 30 days of purchase on enterprise
                plans.”
              </p>
              <div className="mt-4 space-y-2 border-t border-hairline pt-3">
                <CycleStep at={1}>Cited B2B Return Policy</CycleStep>
                <CycleStep at={2}>Grounded in your workspace</CycleStep>
                <CycleStep at={3} doneChildren="Approved by a human agent">
                  Approval by a human agent
                </CycleStep>
              </div>
              <div className="mt-4 h-1 overflow-hidden rounded-full bg-canvas">
                <div className="ds-mock-progress h-full rounded-full bg-ink/80" />
              </div>
            </div>
          </div>
        </div>

        <p className="text-[10px] uppercase tracking-[0.16em] text-faint">
          No auto-send · Audit trail on every decision
        </p>
      </aside>

      <main className="flex items-center justify-center px-5 py-10">
        <div className="w-full max-w-[390px]">
          <div className="mb-8 lg:hidden">
            <Brand large />
          </div>
          {children}
          <p className="mt-6 text-center text-[10px] uppercase tracking-[0.16em] text-faint">
            AI drafts. Human decides.
          </p>
        </div>
      </main>
    </div>
  )
}
