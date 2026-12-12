import { useEffect, useState } from 'react'
import type { Brief as BriefT, Confidence } from '../api'
import { BRIEF_TABS, type BriefTab, OUTLOOK } from '../briefMeta'
import { chip, primary, secondary } from '../ui'
import { Rays, Star } from './Doodles'

const TAB_LABELS: Record<BriefTab, string> = { '': 'Overview', market: 'Market data', evidence: 'Evidence' }

const pct = (share: number) => `${Math.round(share * 100)}%`
// Posting links come from the jobs API: only http(s) links become clickable, never javascript: or data: URLs.
const safeUrl = (url: string | null) => (url && /^https?:\/\//i.test(url) ? url : undefined)
const tabHref = (tab: BriefTab) => `#/brief${tab ? `/${tab}` : ''}`

const sheet = 'sheet relative rounded-[2.5rem] bg-sheet px-6 py-10 shadow-[0_2px_0_var(--color-rule),0_30px_60px_-40px_rgba(30,30,30,0.45)] sm:px-14 sm:py-14'
// Recommendation cards: thick marker borders, each tilted a little differently, like cards dropped on a desk.
const CARDS = ['border-marigold -rotate-1', 'border-lavender rotate-1', 'border-coral -rotate-[0.6deg]']

function download(name: string, text: string, type: string) {
  const url = URL.createObjectURL(new Blob([text], { type }))
  const a = Object.assign(document.createElement('a'), { href: url, download: name })
  a.click()
  URL.revokeObjectURL(url)
}

/** The brief a CSM hands to the client: one tab on screen at a time, all three when printed. */
export default function Brief({ brief: b, markdown, tab, focus }: { brief: BriefT; markdown: string; tab: BriefTab; focus?: string }) {
  const [allSources, setAllSources] = useState(false)
  const { stats: st, recommendations: rec } = b
  const s = st.salary
  const slug = `${b.role} ${b.location}`.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '')
  const out = OUTLOOK[b.outlook.label]
  const shown = allSources ? b.sources : b.sources.slice(0, 25)

  useEffect(() => {
    if (focus) document.getElementById(focus)?.scrollIntoView({ block: 'center' })
  }, [focus])

  return (
    <div className="mx-auto max-w-[62rem]">
      <div className="no-print mb-8 flex flex-wrap items-center gap-2.5">
        <a href="#/" className={`mr-auto ${chip}`}>Back to research</a>
        <a href="#/brief/notes" className={chip}>Run notes</a>
        <span className="mx-1 hidden h-7 w-px bg-rule sm:block" aria-hidden />
        <button type="button" onClick={() => download(`${slug}.md`, markdown, 'text/markdown')} className={primary}>Download Markdown</button>
        <button type="button" onClick={() => download(`${slug}.json`, JSON.stringify(b, null, 2), 'application/json')} className={secondary}>Download JSON</button>
        <button type="button" onClick={() => window.print()} className={secondary}>Print</button>
      </div>

      <article className={sheet}>
        <Star className="absolute -top-7 right-10 w-16 rotate-12 sm:w-20" />
        <header>
          <p className="text-sm font-semibold text-ink-soft">Hiring market brief, {b.generated_on}</p>
          <h1 className="display inked mt-3 max-w-[16ch] text-5xl sm:text-6xl">{b.role} in {b.location}</h1>
          <p className="mt-4 text-ink-soft">
            From {st.relevant} live job postings analysed{st.market_postings > st.relevant ? `, out of about ${st.market_postings} listed` : ''}, last {st.window_days} days.
          </p>
        </header>

        <nav aria-label="Brief sections" className="no-print mt-8 flex flex-wrap gap-2">
          {BRIEF_TABS.map((t) => (
            <a key={t} href={tabHref(t)} aria-current={tab === t ? 'page' : undefined}
              className={`${chip} aria-[current=page]:bg-ink aria-[current=page]:text-sheet`}>
              {TAB_LABELS[t]}
            </a>
          ))}
        </nav>

        <Panel show={tab === ''}>
          <section className={`relative mt-10 -rotate-[0.5deg] rounded-[2rem] border-[5px] bg-paper p-6 sm:p-8 ${out.border}`} aria-label="Hiring outlook">
            <Rays className="absolute -top-10 -right-5 w-14 rotate-12" />
            <p className="text-sm font-semibold text-ink-soft">Hiring outlook</p>
            <p className="display inked mt-2 text-5xl sm:text-6xl">{b.outlook.label}</p>
            <p className="mt-3 max-w-[60ch] text-lg">{b.outlook.reason}</p>
            <p className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-ink-soft">
              <Gauge level={b.outlook.confidence} />
              <span>{out.meaning} Based on demand signals only: the jobs data has no candidate counts.</span>
            </p>
          </section>

          <p className="mt-12 max-w-[64ch] text-xl leading-relaxed">{b.summary}</p>

          <H2>What to do</H2>
          <section className="grid gap-5 sm:grid-cols-3" aria-label="Recommendations">
            <Rec card={CARDS[0]} label="Advertise as" value={rec.job_title} note={rec.title_reason} />
            <Rec card={CARDS[1]} label="Pay band" value={rec.salary_band ? rec.salary_band.replace(/ \(middle.*$/, '') : 'Not enough data'}
              note={rec.salary_band ? `Middle 50% of ${s.n} published salaries.` : `Only ${s.n} postings publish usable pay, so no band is suggested.`} />
            <Rec card={CARDS[2]} label="Lead the ad with" value={rec.top_skills.join(', ') || 'No skills found'} note={`Most-asked skills, from ${st.skills_basis}.`} />
          </section>

          <H2>What the postings say</H2>
          <ul className="divide-y-2 divide-dashed divide-rule">
            {b.insights.map((ins) => (
              <li key={ins.statement} className="grid gap-x-6 gap-y-2 py-4 sm:grid-cols-[1fr_auto]">
                <p className="max-w-[66ch] text-lg leading-relaxed">{ins.statement}</p>
                <p className="flex items-center gap-3 text-sm text-ink-soft sm:justify-end">
                  <Gauge level={ins.confidence} />
                  <span>{ins.postings} postings</span>
                  <span className="no-print">
                    {ins.fact_ids.map((f) => (
                      <a key={f} href={`#/brief/evidence/${f}`} title={`See fact ${f} in the evidence`}
                        className="mr-1 rounded-full bg-chip px-2 py-0.5 font-semibold text-ink hover:bg-marigold">{f}</a>
                    ))}
                  </span>
                </p>
              </li>
            ))}
          </ul>
        </Panel>

        <Panel show={tab === 'market'}>
          <div className="mt-10 grid gap-12 lg:grid-cols-2">
            <div>
              <H3>Skills employers ask for</H3>
              <p className="mb-4 text-sm text-ink-soft">Counted once per posting, from {st.skills_basis}.</p>
              <ul className="space-y-2">
                {st.skills.slice(0, 12).map((k) => (
                  <li key={k.name} className="grid grid-cols-[9.5rem_1fr_3rem] items-center gap-3 text-sm">
                    <span className="truncate font-semibold" title={k.name}>{k.name}</span>
                    <span className="h-3 rounded-full bg-chip"><span className="block h-full rounded-full bg-ink" style={{ width: pct(k.share) }} /></span>
                    <span className="text-right text-ink-soft tabular-nums">{pct(k.share)}</span>
                  </li>
                ))}
              </ul>
            </div>
            <div className="space-y-10">
              <div>
                <H3>Pay ({s.currency}, {s.period})</H3>
                {s.median != null ? (
                  <dl className="mt-3 grid grid-cols-3 items-end gap-4">
                    <Figure label="Lower quartile" value={s.p25} />
                    <Figure label="Median" value={s.median} strong />
                    <Figure label="Upper quartile" value={s.p75} />
                  </dl>
                ) : <p>Too few postings publish pay to give figures.</p>}
                <p className="mt-3 text-sm text-ink-soft">
                  {s.disclosed} of {st.relevant} postings ({pct(s.share_disclosed)}) publish pay.
                  {s.predicted_excluded ? ` ${s.predicted_excluded} more show only an Adzuna estimate, left out.` : ''}
                </p>
              </div>
              <div>
                <H3>Who is hiring</H3>
                <p className="mb-3 text-sm text-ink-soft">{st.distinct_employers} employers in the sample; {pct(st.share_last_7_days)} of postings are from the last 7 days.</p>
                <table className="w-full text-sm">
                  <tbody>
                    {st.top_employers.slice(0, 8).map((e) => (
                      <tr key={e.name} className="border-b border-rule/60 last:border-0">
                        <td className="py-1.5">{e.name}</td><td className="py-1.5 text-right text-ink-soft tabular-nums">{e.count}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </Panel>

        <Panel show={tab === 'evidence'}>
          <H2>Facts behind the brief</H2>
          <p className="-mt-2 mb-4 text-sm text-ink-soft">Computed directly from the postings. The written text in the overview may only use numbers that appear here.</p>
          <table className="w-full text-left text-sm">
            <tbody>
              {b.facts.map((f) => (
                <tr id={f.id} key={f.id} className={`border-b border-rule/60 align-top ${f.id === focus ? 'bg-marigold/30' : ''}`}>
                  <td className="py-2 pl-1 pr-3 font-bold">{f.id}</td>
                  <td className="py-2 pr-4">{f.text}</td>
                  <td className="py-2 pr-3"><Gauge level={f.confidence} /></td>
                  <td className="whitespace-nowrap py-2 pr-1 text-right text-ink-soft tabular-nums">{f.postings} postings</td>
                </tr>
              ))}
            </tbody>
          </table>

          <H2>The postings</H2>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[40rem] text-left text-sm">
              <thead className="text-ink-soft"><tr><th className="py-1.5 font-medium">Posted</th><th className="font-medium">Title</th><th className="font-medium">Employer</th><th className="font-medium">Pay</th></tr></thead>
              <tbody>
                {shown.map((p) => (
                  <tr key={p.id} className="border-t border-rule/60 align-top">
                    <td className="whitespace-nowrap py-2 pr-3 text-ink-soft">{p.posted ?? 'undated'}</td>
                    <td className="py-2 pr-3">{safeUrl(p.url) ? <a href={safeUrl(p.url)} target="_blank" rel="noreferrer noopener" className="underline decoration-rule underline-offset-2 hover:decoration-ink">{p.title}</a> : p.title}</td>
                    <td className="py-2 pr-3">{p.company ?? 'Not given'}</td>
                    <td className="whitespace-nowrap py-2">{p.pay ?? ''}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {b.sources.length > 25 && (
            <button type="button" onClick={() => setAllSources((v) => !v)} className="no-print mt-4 text-sm font-medium underline underline-offset-4">
              {allSources ? 'Show the newest 25' : `Show all ${b.sources.length} postings`}
            </button>
          )}
        </Panel>
      </article>
    </div>
  )
}

/** How the run went: questions, searches, assumptions and recovered errors. For the CSM, not the client. */
export function RunNotes({ brief: b }: { brief: BriefT }) {
  const rn = b.run_notes
  return (
    <div className="mx-auto max-w-[62rem]">
      <div className="no-print mb-6">
        <a href="#/brief" className={chip}>Back to the brief</a>
      </div>
      <article className={sheet}>
        <p className="inline-block -rotate-2 rounded-full bg-lavender px-4 py-1.5 text-sm font-bold">For you, not the client</p>
        <h1 className="display inked mt-4 text-5xl sm:text-6xl">Run notes</h1>
        <p className="mt-4 max-w-[64ch] text-lg text-ink-soft">How the agent reached the brief for {b.role} in {b.location}: what it asked, what it searched for, and what it assumed.</p>

        <div className="mt-10 grid gap-10 lg:grid-cols-2">
          <section>
            <H3>Questions asked</H3>
            {rn.questions_and_answers.length ? (
              <ul className="space-y-3">
                {rn.questions_and_answers.map((q) => (
                  <li key={q.question}><span className="block text-sm text-ink-soft">{q.question}</span><span className="font-medium">{q.answer}</span></li>
                ))}
              </ul>
            ) : <p>None: the request was clear.</p>}
          </section>
          <section>
            <H3>Searches</H3>
            <p className="mb-3 text-sm text-ink-soft">
              {rn.postings_fetched} fetched in {rn.fetch_attempts} attempt{rn.fetch_attempts === 1 ? '' : 's'}, {rn.duplicates_removed} duplicates removed, {rn.postings_relevant} relevant.
            </p>
            <ul className="space-y-1.5 text-sm">
              {rn.searches.map((c, i) => (
                <li key={i}>Attempt {c.attempt}: “{c.what}” in {c.where || c.country.toUpperCase()}, last {c.max_days_old} days, {c.fetched} fetched{c.error ? `, failed: ${c.error}` : ''}</li>
              ))}
            </ul>
          </section>
          <section>
            <H3>Assumptions</H3>
            <ul className="list-disc space-y-1.5 pl-5 text-sm">{rn.assumptions.map((a) => <li key={a}>{a}</li>)}</ul>
          </section>
          {rn.errors.length > 0 && (
            <section>
              <H3>Problems recovered from</H3>
              <ul className="list-disc space-y-1.5 pl-5 text-sm text-ink-soft">{rn.errors.map((e) => <li key={e}>{e}</li>)}</ul>
            </section>
          )}
        </div>
      </article>
    </div>
  )
}

// Hidden tabs stay in the page so that printing gives the whole brief, not just the tab on screen.
function Panel({ show, children }: { show: boolean; children: React.ReactNode }) {
  return <div className={show ? '' : 'hidden print:block'}>{children}</div>
}
function Gauge({ level }: { level: Confidence }) {
  const filled = { High: 3, Medium: 2, Low: 1 }[level]
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap font-sans text-sm text-ink-soft" title={`${level} confidence`}>
      <span className="flex gap-[3px]" aria-hidden>
        {[1, 2, 3].map((i) => <span key={i} className={`h-3 w-1.5 rounded-sm ${i <= filled ? 'bg-ink' : 'bg-rule'}`} />)}
      </span>
      {level}
    </span>
  )
}
function H2({ children }: { children: React.ReactNode }) {
  return <h2 className="display inked mb-6 mt-14 text-4xl">{children}</h2>
}
function H3({ children }: { children: React.ReactNode }) {
  return <h3 className="display mb-2 text-2xl">{children}</h3>
}
function Rec({ card, label, value, note }: { card: string; label: string; value: string; note: string }) {
  return (
    <div className={`rounded-[1.75rem] border-[5px] bg-sheet p-5 ${card}`}>
      <p className="text-sm font-semibold text-ink-soft">{label}</p>
      <p className="mt-2 text-xl font-bold leading-snug">{value}</p>
      <p className="mt-2 text-sm leading-snug text-ink-soft">{note}</p>
    </div>
  )
}
function Figure({ label, value, strong }: { label: string; value: number | null; strong?: boolean }) {
  return (
    <div className={strong ? 'rotate-1 rounded-[1.5rem] bg-marigold p-4' : 'p-4'}>
      <dt className={`text-sm font-semibold ${strong ? 'text-ink' : 'text-ink-soft'}`}>{label}</dt>
      <dd className={strong ? 'display mt-1 text-3xl' : 'mt-1 text-xl font-bold'}>{value != null ? value.toLocaleString() : 'n/a'}</dd>
    </div>
  )
}
