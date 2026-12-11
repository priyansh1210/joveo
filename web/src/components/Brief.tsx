import { useState } from 'react'
import type { Brief as BriefT, Confidence, Outlook } from '../api'

const OUTLOOK: Record<Outlook, { colour: string; meaning: string }> = {
  Favourable: { colour: 'text-favourable border-favourable', meaning: 'Plenty of talent relative to demand; standard pay is competitive.' },
  Competitive: { colour: 'text-competitive border-competitive', meaning: 'Many employers chase the same profile; pay and ad quality matter.' },
  'Hard to fill': { colour: 'text-hard border-hard', meaning: 'Scarce talent or high demand; expect a long time-to-hire or premium pay.' },
}
const pct = (share: number) => `${Math.round(share * 100)}%`
// Posting links come from the jobs API: only http(s) links become clickable, never javascript: or data: URLs.
const safeUrl = (url: string | null) => (url && /^https?:\/\//i.test(url) ? url : undefined)

function Gauge({ level }: { level: Confidence }) {
  const filled = { High: 3, Medium: 2, Low: 1 }[level]
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap text-[13px] font-sans text-ink-soft" title={`${level} confidence`}>
      <span className="flex gap-[3px]" aria-hidden>
        {[1, 2, 3].map((i) => <span key={i} className={`h-3 w-1.5 rounded-sm ${i <= filled ? 'bg-ink' : 'bg-rule'}`} />)}
      </span>
      {level}
    </span>
  )
}

function download(name: string, text: string, type: string) {
  const url = URL.createObjectURL(new Blob([text], { type }))
  const a = Object.assign(document.createElement('a'), { href: url, download: name })
  a.click()
  URL.revokeObjectURL(url)
}

export default function Brief({ brief: b, markdown }: { brief: BriefT; markdown: string }) {
  const [allSources, setAllSources] = useState(false)
  const { stats: st, run_notes: rn, recommendations: rec } = b
  const s = st.salary
  const slug = `${b.role} ${b.location}`.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '')
  const out = OUTLOOK[b.outlook.label]
  const shown = allSources ? b.sources : b.sources.slice(0, 25)

  return (
    <article className="sheet mx-auto max-w-[62rem] rounded-xl border border-rule bg-sheet px-6 py-10 shadow-[0_1px_2px_rgba(19,35,58,0.06),0_12px_40px_-20px_rgba(19,35,58,0.35)] sm:px-14">
      <div className="no-print mb-8 flex flex-wrap gap-3 text-[15px] font-medium">
        <button type="button" onClick={() => download(`${slug}.md`, markdown, 'text/markdown')} className="rounded-lg border-2 border-ink px-4 py-2 hover:bg-paper">Download Markdown</button>
        <button type="button" onClick={() => download(`${slug}.json`, JSON.stringify(b, null, 2), 'application/json')} className="rounded-lg border-2 border-ink px-4 py-2 hover:bg-paper">Download JSON</button>
        <button type="button" onClick={() => window.print()} className="rounded-lg border-2 border-ink px-4 py-2 hover:bg-paper">Print</button>
      </div>

      <header>
        <p className="text-[15px] text-ink-soft">Hiring market brief, {b.generated_on}</p>
        <h1 className="mt-1 text-[clamp(2rem,4vw,3rem)] font-bold leading-tight tracking-[-0.02em]">{b.role} in {b.location}</h1>
        <p className="mt-2 text-[15px] text-ink-soft">
          From {st.relevant} live job postings analysed{st.market_postings > st.relevant ? `, out of about ${st.market_postings} listed` : ''}, last {st.window_days} days.
        </p>
      </header>

      <section className={`mt-8 border-l-[6px] py-1 pl-5 ${out.colour}`} aria-label="Hiring outlook">
        <p className="text-[clamp(1.6rem,3vw,2.2rem)] font-bold leading-tight">{b.outlook.label}</p>
        <p className="mt-1 font-serif text-lg text-ink">{b.outlook.reason}</p>
        <p className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-[14px] text-ink-soft">
          <Gauge level={b.outlook.confidence} />
          <span>{out.meaning} Based on demand signals only: the jobs data has no candidate counts.</span>
        </p>
      </section>

      <p className="mt-8 max-w-[68ch] font-serif text-[1.3rem] leading-[1.6]">{b.summary}</p>

      <section className="mt-10 grid gap-6 border-y border-rule py-6 sm:grid-cols-3" aria-label="Recommendations">
        <Rec label="Advertise as" value={rec.job_title} note={rec.title_reason} />
        <Rec label="Pay band" value={rec.salary_band ? rec.salary_band.replace(/ \(middle.*$/, '') : 'Not enough data'}
          note={rec.salary_band ? `Middle 50% of ${s.n} published salaries.` : `Only ${s.n} postings publish usable pay, so no band is suggested.`} />
        <Rec label="Lead the ad with" value={rec.top_skills.join(', ') || 'No skills found'} note={`Most-asked skills, from ${st.skills_basis}.`} />
      </section>

      <H2>What the postings say</H2>
      <ul className="space-y-4">
        {b.insights.map((ins) => (
          <li key={ins.statement} className="grid gap-x-6 gap-y-1 sm:grid-cols-[1fr_auto]">
            <p className="max-w-[68ch] font-serif text-[1.12rem] leading-[1.55]">{ins.statement}</p>
            <p className="flex items-center gap-3 text-[13px] text-ink-soft sm:justify-end">
              <Gauge level={ins.confidence} />
              <span>{ins.postings} postings</span>
              <span>{ins.fact_ids.map((f) => <a key={f} href={`#${f}`} className="mr-1 underline decoration-rule underline-offset-2 hover:decoration-ink">{f}</a>)}</span>
            </p>
          </li>
        ))}
      </ul>

      <H2>Market figures</H2>
      <div className="grid gap-10 lg:grid-cols-2">
        <div>
          <H3>Skills employers ask for</H3>
          <p className="mb-3 text-[13px] text-ink-soft">Counted once per posting, from {st.skills_basis}.</p>
          <ul className="space-y-1.5">
            {st.skills.slice(0, 12).map((k) => (
              <li key={k.name} className="grid grid-cols-[9.5rem_1fr_3rem] items-center gap-3 text-[14px]">
                <span className="truncate font-medium" title={k.name}>{k.name}</span>
                <span className="h-2.5 rounded-sm bg-paper"><span className="block h-full rounded-sm bg-ink" style={{ width: pct(k.share) }} /></span>
                <span className="text-right text-ink-soft tabular-nums">{pct(k.share)}</span>
              </li>
            ))}
          </ul>
        </div>
        <div className="space-y-8">
          <div>
            <H3>Pay ({s.currency}, {s.period})</H3>
            {s.median != null ? (
              <dl className="grid grid-cols-3 gap-4">
                <Figure label="Lower quartile" value={s.p25} />
                <Figure label="Median" value={s.median} strong />
                <Figure label="Upper quartile" value={s.p75} />
              </dl>
            ) : <p className="text-[15px]">Too few postings publish pay to give figures.</p>}
            <p className="mt-2 text-[13px] text-ink-soft">
              {s.disclosed} of {st.relevant} postings ({pct(s.share_disclosed)}) publish pay.
              {s.predicted_excluded ? ` ${s.predicted_excluded} more show only an Adzuna estimate, left out.` : ''}
            </p>
          </div>
          <div>
            <H3>Who is hiring</H3>
            <p className="mb-2 text-[13px] text-ink-soft">{st.distinct_employers} employers in the sample; {pct(st.share_last_7_days)} of postings are from the last 7 days.</p>
            <table className="w-full text-[14px]">
              <tbody>
                {st.top_employers.slice(0, 6).map((e) => (
                  <tr key={e.name} className="border-b border-rule/60 last:border-0">
                    <td className="py-1">{e.name}</td><td className="py-1 text-right text-ink-soft tabular-nums">{e.count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <H2>Facts behind the brief</H2>
      <p className="-mt-2 mb-3 text-[14px] text-ink-soft">Computed directly from the postings. The written text above may only use numbers that appear here.</p>
      <table className="w-full text-left text-[14px]">
        <tbody>
          {b.facts.map((f) => (
            <tr id={f.id} key={f.id} className="border-b border-rule/60 align-top target:bg-highlight/20">
              <td className="py-2 pr-3 font-bold">{f.id}</td>
              <td className="py-2 pr-4">{f.text}</td>
              <td className="py-2 pr-3"><Gauge level={f.confidence} /></td>
              <td className="whitespace-nowrap py-2 text-right text-ink-soft tabular-nums">{f.postings} postings</td>
            </tr>
          ))}
        </tbody>
      </table>

      <H2>The postings</H2>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[40rem] text-left text-[14px]">
          <thead className="text-ink-soft"><tr><th className="py-1 font-medium">Posted</th><th className="font-medium">Title</th><th className="font-medium">Employer</th><th className="font-medium">Pay</th></tr></thead>
          <tbody>
            {shown.map((p) => (
              <tr key={p.id} className="border-t border-rule/60 align-top">
                <td className="whitespace-nowrap py-1.5 pr-3 text-ink-soft">{p.posted ?? 'undated'}</td>
                <td className="py-1.5 pr-3">{safeUrl(p.url) ? <a href={safeUrl(p.url)} target="_blank" rel="noreferrer noopener" className="underline decoration-rule underline-offset-2 hover:decoration-ink">{p.title}</a> : p.title}</td>
                <td className="py-1.5 pr-3">{p.company ?? 'Not given'}</td>
                <td className="whitespace-nowrap py-1.5">{p.pay ?? ''}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {b.sources.length > 25 && (
        <button type="button" onClick={() => setAllSources((v) => !v)} className="no-print mt-3 text-[14px] font-medium underline underline-offset-4">
          {allSources ? 'Show the newest 25' : `Show all ${b.sources.length} postings`}
        </button>
      )}

      <H2>Run notes</H2>
      <div className="grid gap-8 text-[14px] lg:grid-cols-2">
        <div>
          <H3>Questions asked</H3>
          {rn.questions_and_answers.length ? (
            <ul className="space-y-2">{rn.questions_and_answers.map((q) => <li key={q.question}><span className="text-ink-soft">{q.question}</span><br /><span className="font-medium">{q.answer}</span></li>)}</ul>
          ) : <p>None: the request was clear.</p>}
          <H3 className="mt-6">Searches</H3>
          <p className="mb-2 text-ink-soft">{rn.postings_fetched} fetched in {rn.fetch_attempts} attempt{rn.fetch_attempts === 1 ? '' : 's'}, {rn.duplicates_removed} duplicates removed, {rn.postings_relevant} relevant.</p>
          <ul className="space-y-1">{rn.searches.map((c, i) => <li key={i}>Attempt {c.attempt}: “{c.what}” in {c.where || c.country.toUpperCase()}, last {c.max_days_old} days, {c.fetched} fetched{c.error ? `, failed: ${c.error}` : ''}</li>)}</ul>
        </div>
        <div>
          <H3>Assumptions</H3>
          <ul className="list-disc space-y-1 pl-5">{rn.assumptions.map((a) => <li key={a}>{a}</li>)}</ul>
          {rn.errors.length > 0 && (<><H3 className="mt-6">Problems recovered from</H3><ul className="list-disc space-y-1 pl-5 text-ink-soft">{rn.errors.map((e) => <li key={e}>{e}</li>)}</ul></>)}
        </div>
      </div>
    </article>
  )
}

function H2({ children }: { children: React.ReactNode }) {
  return <h2 className="mb-5 mt-14 text-[1.45rem] font-bold tracking-[-0.01em]">{children}</h2>
}
function H3({ children, className = '' }: { children: React.ReactNode; className?: string }) {
  return <h3 className={`mb-2 text-[1.05rem] font-bold ${className}`}>{children}</h3>
}
function Rec({ label, value, note }: { label: string; value: string; note: string }) {
  return (
    <div>
      <p className="text-[14px] text-ink-soft">{label}</p>
      <p className="mt-1 text-[1.2rem] font-bold leading-snug">{value}</p>
      <p className="mt-1.5 text-[13px] leading-snug text-ink-soft">{note}</p>
    </div>
  )
}
function Figure({ label, value, strong }: { label: string; value: number | null; strong?: boolean }) {
  return (
    <div>
      <dt className="text-[13px] text-ink-soft">{label}</dt>
      <dd className={strong ? 'text-[1.6rem] font-bold' : 'text-[1.25rem] font-medium'}>{value != null ? value.toLocaleString() : 'n/a'}</dd>
    </div>
  )
}
