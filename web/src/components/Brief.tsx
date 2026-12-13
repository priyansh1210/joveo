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

const sheet = 'sheet relative bg-sheet px-6 py-10 shadow-[0_2px_0_var(--color-rule),0_30px_60px_-40px_rgba(30,30,30,0.45)] sm:px-14 sm:py-14'
// Recommendation cards: thick marker borders, each tilted a little differently, like cards dropped on a desk.
const CARDS = ['border-marigold -rotate-1', 'border-lavender rotate-1', 'border-coral -rotate-[0.6deg]']

function download(name: string, text: string, type: string) {
  const url = URL.createObjectURL(new Blob([text], { type }))
  const a = Object.assign(document.createElement('a'), { href: url, download: name })
  a.click()
  URL.revokeObjectURL(url)
}

/** The brief a CSM hands to the client: one tab on screen at a time, all three when printed. */
export default function Brief({ brief: b, markdown, tab, focus, example }: { brief: BriefT; markdown: string; tab: BriefTab; focus?: string; example?: boolean }) {
  const [allSources, setAllSources] = useState(false)
  const { stats: st, recommendations: rec } = b
  const s = st.salary
  const points = s.points ?? [] // absent in briefs saved before it existed
  const slug = `${b.role} ${b.location}`.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '')
  const out = OUTLOOK[b.outlook.label]
  const shown = allSources ? b.sources : b.sources.slice(0, 25)
  const byId = new Map(b.sources.map((src) => [src.id, src]))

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
          {example && (
            <p className="no-print mb-4 w-fit bg-chip px-4 py-2 text-sm font-semibold">
              Example: a saved run from {b.generated_on}, opened without calling the model or the jobs API. Run notes show how it went.
            </p>
          )}
          <p className="text-sm font-semibold text-ink-soft">Hiring market brief, {b.generated_on}</p>
          <h1 className="display inked mt-3 max-w-[16ch] text-5xl sm:text-6xl">{b.role} in {b.location}</h1>
          <p className="mt-4 text-ink-soft">
            From {st.relevant} live job postings analysed{st.market_postings > st.relevant ? `, out of about ${st.market_postings} listed` : ''}, last {st.window_days} days.
          </p>
          {b.facts[0]?.id === 'F0' && (
            <p className="mt-5 max-w-[70ch] border-l-[5px] border-marigold bg-paper p-4">
              <strong>Search widened.</strong> {b.facts[0].text}{' '}
              <a href="#/brief/evidence/F0" className="underline underline-offset-2">F0</a>
            </p>
          )}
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
          <section className={`relative mt-10 -rotate-[0.5deg] border-[5px] bg-paper p-6 sm:p-8 ${out.border}`} aria-label="Hiring outlook">
            <Rays className="absolute -top-10 -right-5 w-14 rotate-12" />
            <p className="text-sm font-semibold text-ink-soft">Hiring outlook</p>
            <p className="display inked mt-2 text-5xl sm:text-6xl">{b.outlook.label}</p>
            <p className="mt-3 max-w-[60ch] text-lg">{b.outlook.reason}</p>
            {b.outlook.demand && (
              <dl className="mt-4 flex flex-wrap gap-x-8 gap-y-2">
                <div><dt className="text-sm font-semibold text-ink-soft">Employer demand</dt><dd className="text-xl font-bold">{b.outlook.demand}</dd></div>
                <div><dt className="text-sm font-semibold text-ink-soft">Evidence</dt><dd className="text-xl font-bold">{b.outlook.evidence}</dd></div>
              </dl>
            )}
            <p className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-ink-soft">
              <Gauge level={b.outlook.confidence} />
              <span>Demand signals only: the jobs data has no candidate counts.</span>
            </p>
          </section>

          <p className="mt-12 max-w-[64ch] text-xl leading-relaxed">{b.summary}</p>

          <H2>What to do</H2>
          <section className="grid gap-5 md:grid-cols-3" aria-label="Recommendations">
            <Rec card={CARDS[0]} label="Advertise as" value={rec.job_title} note={rec.title_reason} />
            <Rec card={CARDS[1]} label="Pay band" value={rec.salary_band ? rec.salary_band.replace(/ \(middle.*$/, '') : 'Not enough data'}
              note={rec.salary_band ? `Middle 50% of ${s.n} published salaries.` : `${s.n ? `Only ${s.n}` : 'No'} postings publish usable pay, so no band is suggested.`} />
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
                    <span className="h-3 bg-chip"><span className="block h-full bg-ink" style={{ width: pct(k.share) }} /></span>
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
                ) : <p>{s.disclosed ? 'The published pay could not be read reliably; the run notes say why.' : 'Too few postings publish pay to give figures.'}</p>}
                <p className="mt-3 text-sm text-ink-soft">
                  {s.disclosed} of {st.relevant} postings ({pct(s.share_disclosed)}) publish pay.
                  {s.predicted_excluded ? ` ${s.predicted_excluded} more show only an Adzuna estimate, left out.` : ''}
                </p>
                {points.length > 0 && (
                  <details className="mt-3 text-sm">
                    <summary className="cursor-pointer font-medium underline underline-offset-4">The {points.length} salaries behind these figures</summary>
                    <ul className="mt-2">
                      {points.map((pt) => {
                        const src = byId.get(pt.posting_id)
                        const title = src?.title ?? pt.posting_id
                        return (
                          <li key={pt.posting_id} className="grid grid-cols-[1fr_auto] gap-x-3 border-b border-rule/60 py-1.5 last:border-0">
                            <span>
                              {src?.url ? <a href={src.url} target="_blank" rel="noreferrer" className="underline underline-offset-4">{title}</a> : title}
                              {src?.company ? `, ${src.company}` : ''}
                              <span className="block text-ink-soft">published {src?.pay ?? 'n/a'}{pt.read_as !== 'annual' ? `, read as ${pt.read_as}` : ''}</span>
                            </span>
                            {/* hourly pay keeps its cents: $22.50 must not show as 23 */}
                            <span className="tabular-nums">{pt.value.toLocaleString(undefined, { maximumFractionDigits: s.period === 'hourly' ? 2 : 0 })}</span>
                          </li>
                        )
                      })}
                    </ul>
                  </details>
                )}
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
          {/* Rows rather than a table, so a narrow screen stacks them instead of scrolling sideways. */}
          <ul className="text-sm">
            {b.facts.map((f) => (
              <li id={f.id} key={f.id} className={`grid grid-cols-[2.5rem_1fr] gap-x-3 gap-y-1 border-b border-rule/60 py-2 md:grid-cols-[2.5rem_1fr_auto] ${f.id === focus ? 'bg-marigold/30' : ''}`}>
                <span className="pl-1 font-bold">{f.id}</span>
                <span>
                  {f.text}
                  {f.evidence.length > 0 && (() => {
                    const known = f.evidence.flatMap((id) => byId.get(id) ?? [])
                    const elsewhere = f.evidence.length - known.length
                    return (
                      <details className="mt-1 text-ink-soft">
                        <summary className="cursor-pointer underline underline-offset-4">
                          {f.evidence.length < f.postings ? `First ${f.evidence.length} of ${f.postings} postings` : `The ${f.evidence.length} postings`}
                        </summary>
                        <ul className="mt-1 list-disc pl-5">
                          {known.map((src) => <li key={src.id}>{src.title}{src.company ? `, ${src.company}` : ''}{src.pay ? ` (${src.pay})` : ''}</li>)}
                          {elsewhere > 0 && <li>{elsewhere} counted by the jobs API in its full index, outside the fetched sample</li>}
                        </ul>
                      </details>
                    )
                  })()}
                </span>
                <span className="col-start-2 flex items-start gap-4 whitespace-nowrap text-ink-soft md:col-start-auto md:justify-end">
                  <Gauge level={f.confidence} /><span className="tabular-nums">{f.postings} postings</span>
                </span>
              </li>
            ))}
          </ul>

          <H2>The postings</H2>
          {/* Four columns on wide screens; on narrow ones each posting is its title with the details underneath. */}
          <div className="hidden grid-cols-[6rem_1fr_11rem_9rem] gap-x-3 pb-1.5 text-sm text-ink-soft lg:grid" aria-hidden>
            <span>Posted</span><span>Title</span><span>Employer</span><span>Pay</span>
          </div>
          <ul className="text-sm">
            {shown.map((p) => (
              <li key={p.id} className="grid gap-x-3 gap-y-0.5 border-t border-rule/60 py-2 lg:grid-cols-[6rem_1fr_11rem_9rem]">
                <span className="hidden text-ink-soft lg:block">{p.posted ?? 'undated'}</span>
                <span>{safeUrl(p.url) ? <a href={safeUrl(p.url)} target="_blank" rel="noreferrer noopener" className="underline decoration-rule underline-offset-2 hover:decoration-ink">{p.title}</a> : p.title}</span>
                <span className="flex flex-wrap gap-x-4 text-ink-soft lg:contents">
                  <span className="lg:text-ink">{p.company ?? 'Employer not given'}</span>
                  <span className="lg:hidden">Posted {p.posted ?? 'undated'}</span>
                  {p.pay && <span className="lg:text-ink">{p.pay}</span>}
                </span>
              </li>
            ))}
          </ul>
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
        <p className="text-sm font-semibold text-ink-soft">{b.role} in {b.location}</p>
        <h1 className="display inked mt-3 text-5xl sm:text-6xl">Run notes</h1>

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
        {[1, 2, 3].map((i) => <span key={i} className={`h-3 w-1.5 ${i <= filled ? 'bg-ink' : 'bg-rule'}`} />)}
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
    <div className={`border-[5px] bg-sheet p-5 ${card}`}>
      <p className="text-sm font-semibold text-ink-soft">{label}</p>
      <p className="mt-2 text-xl font-bold leading-snug">{value}</p>
      <p className="mt-2 text-sm leading-snug text-ink-soft">{note}</p>
    </div>
  )
}
function Figure({ label, value, strong }: { label: string; value: number | null; strong?: boolean }) {
  return (
    <div className={strong ? 'rotate-1 bg-marigold p-4' : 'p-4'}>
      <dt className={`text-sm font-semibold ${strong ? 'text-ink' : 'text-ink-soft'}`}>{label}</dt>
      <dd className={strong ? 'display mt-1 text-3xl' : 'mt-1 text-xl font-bold'}>{value != null ? value.toLocaleString() : 'n/a'}</dd>
    </div>
  )
}
