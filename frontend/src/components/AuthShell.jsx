import { useEffect, useState } from 'react'
import Brand from './Brand'

const scenarios = [
  {
    quote:
      'Refunds are available within 30 days of purchase on enterprise plans.',
    citation: 'Cited B2B Return Policy',
  },
  {
    quote:
      'You can reset your password from Settings → Security → Reset password.',
    citation: 'Cited Account Security Guide',
  },
  {
    quote:
      'Seats can be added mid-cycle and are prorated for the remaining term.',
    citation: 'Cited Billing Terms',
  },
  {
    quote:
      'SOC 2 Type II reports are available under NDA from your account manager.',
    citation: 'Cited Compliance Overview',
  },
  {
    quote: 'Workspace data is stored in the EU region and encrypted at rest.',
    citation: 'Cited Data Residency Note',
  },
  {
    quote: 'API rate limits are 600 requests per minute per workspace.',
    citation: 'Cited API Limits Guide',
  },
  {
    quote: 'SSO is available on the Business plan and above.',
    citation: 'Cited SSO Setup Article',
  },
  {
    quote:
      'Cancellations take effect at the end of the current billing period.',
    citation: 'Cited Subscription Policy',
  },
  {
    quote: 'Priority support responds within four business hours.',
    citation: 'Cited Support SLA',
  },
  {
    quote: 'Admins can export workspace data as CSV from Settings → Data.',
    citation: 'Cited Data Export Guide',
  },
]

const validations = [
  'Grounded in your workspace',
  'No unsupported claims found',
  'Sources linked to the draft',
  'Confidence above threshold',
  'Checked against current policy',
  'Matched the latest article',
]

const stepStates = {
  1: { until: 'ds-mock-until-1', from: 'ds-mock-from-1' },
  2: { until: 'ds-mock-until-2', from: 'ds-mock-from-2' },
  3: { until: 'ds-mock-until-3', from: 'ds-mock-from-3' },
}

const stepStyles = {
  pending: {
    circle: 'border-hairline bg-canvas text-muted',
    icon: '•',
    label: 'font-medium text-ink',
  },
  done: {
    circle: 'border-accent/30 bg-accent/10 text-accent',
    icon: '✓',
    label: 'text-muted',
  },
  rejected: {
    circle: 'border-danger/30 bg-danger/10 text-danger',
    icon: '✕',
    label: 'text-danger',
  },
}

function Step({ state = 'pending', children }) {
  const style = stepStyles[state]
  return (
    <div className="flex items-center gap-2.5 text-[11px]">
      <span
        className={`flex h-4 w-4 shrink-0 items-center justify-center rounded-full border text-[9px] ${style.circle}`}
      >
        {style.icon}
      </span>
      <span className={style.label}>{children}</span>
    </div>
  )
}

function CycleStep({
  at,
  reduced,
  finalState = 'done',
  children,
  doneChildren,
}) {
  const classes = stepStates[at]
  if (reduced) {
    return <Step state={finalState}>{doneChildren || children}</Step>
  }
  return (
    <div className="relative">
      <div className={classes.until}>
        <Step>{children}</Step>
      </div>
      <div className={`${classes.from} absolute inset-0`} aria-hidden="true">
        <Step state={finalState}>{doneChildren || children}</Step>
      </div>
    </div>
  )
}

function prefersReducedMotion() {
  return (
    typeof window !== 'undefined' &&
    window.matchMedia('(prefers-reduced-motion: reduce)').matches
  )
}

function randomItem(items, exclude) {
  const choices =
    items.length > 1 ? items.filter((item) => item !== exclude) : items
  return choices[Math.floor(Math.random() * choices.length)]
}

function pickNumber(previous) {
  const number = 1000 + Math.floor(Math.random() * 9000)
  return number === previous ? (number % 9000) + 1000 : number
}

function pickCycle(previous) {
  return {
    number: pickNumber(previous?.number),
    scenario: randomItem(scenarios, previous?.scenario),
    validation: randomItem(validations, previous?.validation),
    outcome: Math.random() < 1 / 3 ? 'rejected' : 'approved',
  }
}

export default function AuthShell({ children }) {
  const [reduced, setReduced] = useState(() => prefersReducedMotion())
  const [cycle, setCycle] = useState(pickCycle)

  useEffect(() => {
    const query = window.matchMedia('(prefers-reduced-motion: reduce)')
    const onChange = (event) => setReduced(event.matches)
    query.addEventListener('change', onChange)
    return () => query.removeEventListener('change', onChange)
  }, [])

  const rejected = cycle.outcome === 'rejected'
  const finalTag = rejected ? 'Rejected' : 'Approved'
  const finalTagClass = rejected ? 'ds-tag-rejected' : 'ds-tag-approved'
  const finalStep = rejected
    ? 'Rejected by a human agent'
    : 'Approved by a human agent'
  const finalState = rejected ? 'rejected' : 'done'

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
              <div className={reduced ? undefined : 'ds-mock-content'}>
                <div
                  key={reduced ? 'static' : cycle.number}
                  className={reduced ? undefined : 'ds-mock-swap'}
                >
                  <div className="flex items-center justify-between gap-3">
                    <p className="ds-eyebrow">Draft #{cycle.number}</p>
                    <div className="relative h-[22px] w-[110px]">
                      {reduced ? (
                        <span
                          className={`ds-tag ${finalTagClass} absolute right-0 top-0`}
                        >
                          {finalTag}
                        </span>
                      ) : (
                        <>
                          <span className="ds-tag ds-tag-new ds-mock-status-drafting absolute right-0 top-0">
                            Drafting
                          </span>
                          <span className="ds-tag ds-tag-awaiting ds-mock-status-awaiting absolute right-0 top-0">
                            Awaiting review
                          </span>
                          <span
                            className={`ds-tag ${finalTagClass} ds-mock-status-final absolute right-0 top-0`}
                          >
                            {finalTag}
                          </span>
                        </>
                      )}
                    </div>
                  </div>
                  <p className="mt-3 min-h-[3rem] text-[13px] leading-6 text-ink">
                    “{cycle.scenario.quote}”
                  </p>
                  <div className="mt-4 space-y-2 border-t border-hairline pt-3">
                    <CycleStep at={1} reduced={reduced}>
                      {cycle.scenario.citation}
                    </CycleStep>
                    <CycleStep at={2} reduced={reduced}>
                      {cycle.validation}
                    </CycleStep>
                    <CycleStep
                      at={3}
                      reduced={reduced}
                      finalState={finalState}
                      doneChildren={finalStep}
                    >
                      Approval by a human agent
                    </CycleStep>
                  </div>
                </div>
              </div>
              <div className="mt-4 h-1 overflow-hidden rounded-full bg-canvas">
                {reduced ? (
                  <div className="h-full w-full rounded-full bg-ink/80" />
                ) : (
                  <div
                    className="ds-mock-progress h-full rounded-full bg-ink/80"
                    onAnimationIteration={() => setCycle(pickCycle)}
                  />
                )}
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
