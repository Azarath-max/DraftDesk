export default function Brand({ large = false }) {
  return (
    <div className="flex items-center gap-2.5">
      <svg
        className={large ? 'h-7 w-7' : 'h-6 w-6'}
        viewBox="0 0 32 32"
        aria-hidden="true"
      >
        <rect width="32" height="32" rx="7" fill="#181816" />
        <rect
          x="18.6"
          y="6.5"
          width="3"
          height="18.5"
          rx="1.5"
          fill="#faf9f7"
        />
        <circle cx="14" cy="18.6" r="6.4" fill="#faf9f7" />
        <path
          d="M10.8 18.4l2.1 2.1 4.3-4.8"
          fill="none"
          stroke="#181816"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
      <span
        className={
          large
            ? 'font-serif text-[20px] font-semibold tracking-[-0.02em] text-ink'
            : 'ds-brand'
        }
      >
        DraftDesk
      </span>
    </div>
  )
}
