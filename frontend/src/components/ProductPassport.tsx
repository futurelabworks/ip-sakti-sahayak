import React, { useEffect, useRef, useState } from 'react';
import { AlertTriangle, Download, Loader2, RotateCcw, Sparkles } from 'lucide-react';
import { RetrievedChunk } from './CitationDrawer';

interface Question {
  key: string;
  question: string;
  help: string;
  when: Record<string, string[]>;
  options: { value: string; label: string }[];
}
interface Point { id: string; text: string; sources: string[]; open?: boolean }
interface Section { id: string; title: string; verdict: string; level: 'go' | 'care' | 'stop' | 'none'; points: Point[] }
interface Passport {
  type: string | null;
  sections: Section[];
  sources: Record<string, RetrievedChunk>;
  forms: { form: string; purpose: string; where: string }[];
  missing: { key: string; question: string; why: string }[];
  unchecked: string[];
}
interface Props { apiBaseUrl: string; lang: string; onInspect: (chunk: RetrievedChunk) => void }

const EXAMPLES = [
  { label: 'Extract capsule', text: 'Ashwagandha capsule for joint disease. It is my own recipe with known Ayurvedic herbs, extracted with water and alcohol. We are an Indian startup, we buy the roots from farmers, and we want a patent.' },
  { label: 'Classical churna', text: 'Triphala Churna made as a powder exactly as in Sharangadhara Samhita, sold as a medicine for the same use as in the book. We are an Indian company and buy the herbs from a trader. No patent.' },
  { label: 'Herbal food', text: 'Ayurvedic millet and amla laddu sold as a healthy food. My own recipe with ingredients from the old books. Indian company, no patent.' },
];
const LEVEL = {
  go: 'bg-emerald-500/15 text-emerald-200 border-emerald-500/40',
  care: 'bg-amber-500/10 text-amber-200 border-amber-500/40',
  stop: 'bg-rose-500/10 text-rose-200 border-rose-500/40',
  none: 'bg-slate-500/10 text-slate-300 border-slate-500/40',
};
const asNumber = (text: string) => (text.trim() === '' || Number.isNaN(Number(text)) ? null : Number(text));

export const ProductPassport: React.FC<Props> = ({ apiBaseUrl, lang, onInspect }) => {
  const [questions, setQuestions] = useState<Question[]>([]);
  const [description, setDescription] = useState('');
  const [name, setName] = useState('');
  const [facts, setFacts] = useState<Record<string, string> | null>(null);
  const [turnover, setTurnover] = useState('');
  const [sales, setSales] = useState('');
  const [passport, setPassport] = useState<Passport | null>(null);
  const [changed, setChanged] = useState<{ ids: Set<string>; gone: string[] } | null>(null);
  const [translated, setTranslated] = useState<Record<string, string[]>>({});
  const [busy, setBusy] = useState<'read' | 'build' | null>(null);
  const [error, setError] = useState<string | null>(null);
  const latest = useRef(0);

  const call = async (path: string, body?: unknown) => {
    const response = await fetch(`${apiBaseUrl}/api/${path}`, body === undefined ? undefined : {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Something went wrong. Please try again.');
    return data;
  };
  const explain = (e: unknown) =>
    setError(e instanceof TypeError ? 'The server did not answer. It may be waking up. Please try again in a minute.' : (e as Error).message);

  const loadQuestions = async (): Promise<Question[]> => {
    if (questions.length) return questions;
    const list = (await call('passport/questions')).questions;
    setQuestions(list);
    return list;
  };

  const start = async (text: string | null) => {
    setError(null);
    setBusy('read');
    setPassport(null);
    setChanged(null);
    try {
      const list = await loadQuestions();
      const blank = Object.fromEntries(list.map((q) => [q.key, 'unknown']));
      const read = text ? await call('passport/read', { description: text }) : { name: '', facts: {} };
      setName(read.name);
      setFacts({ ...blank, ...read.facts });
    } catch (e) {
      explain(e);
    } finally {
      setBusy(null);
    }
  };

  const build = async (next: Record<string, string>, turnoverText = turnover, salesText = sales) => {
    const request = ++latest.current;
    setError(null);
    setBusy('build');
    try {
      const result: Passport = await call('passport', {
        facts: next, turnover_crore: asNumber(turnoverText), sales_crore: asNumber(salesText),
      });
      if (request !== latest.current) return;
      if (passport) {
        const flat = (p: Passport) => new Map(p.sections.flatMap((s) => [[`verdict.${s.id}`, s.verdict] as const, ...s.points.map((x) => [x.id, x.text] as const)]));
        const before = flat(passport), after = flat(result);
        const ids = new Set([...after].filter(([id, text]) => before.get(id) !== text).map(([id]) => id));
        const gone = [...before].filter(([id]) => !after.has(id)).map(([, text]) => text);
        if (ids.size || gone.length) setChanged({ ids, gone });
      }
      setPassport(result);
    } catch (e) {
      if (request === latest.current) explain(e);
    } finally {
      if (request === latest.current) setBusy(null);
    }
  };

  const change = (key: string, value: string) => {
    const next = { ...facts!, [key]: value };
    setFacts(next);
    if (passport) build(next);
  };

  // Translation is for display only. A section that can't be translated safely stays in English.
  useEffect(() => {
    setTranslated({});
    if (!passport || lang === 'en') return;
    let cancelled = false;
    passport.sections.forEach(async (s) => {
      if (!s.points.length) return;
      try {
        const data = await call('translate', { text: s.points.map((p) => p.text).join('\n'), target_language: lang });
        const lines = String(data.translated_text).split('\n');
        if (!cancelled && data.translated && lines.length === s.points.length) setTranslated((t) => ({ ...t, [s.id]: lines }));
      } catch { /* stays in English */ }
    });
    return () => { cancelled = true; };
  }, [passport, lang]);

  const savePdf = () => {
    const title = document.title;
    document.title = `Product Passport ${name || 'product'}`.replace(/[^\p{L}\p{N} ._-]/gu, '');
    window.print();
    document.title = title;
  };

  const shown = questions.filter((q) => facts && Object.entries(q.when).every(([k, allowed]) => allowed.includes(facts[k])));
  const button = 'px-4 py-2.5 rounded-xl text-sm font-semibold flex items-center justify-center gap-2 transition disabled:opacity-50';
  const field = 'w-full rounded-lg bg-[#0d1710] border border-[#24402c] px-3 py-2 text-sm text-slate-100';

  return (
    <div className="w-full space-y-6">
      <div className="no-print text-center space-y-2">
        <h1 className="text-3xl font-bold tracking-tight text-white">Product Passport</h1>
        <p className="text-sm text-slate-300 max-w-xl mx-auto">
          Describe your product once. Get one page with its type, patent chance, biodiversity forms, licence and ad limits. Every rule shows its source.
        </p>
      </div>

      {error && <div role="alert" className="no-print max-w-3xl mx-auto p-4 rounded-xl bg-rose-500/10 border border-rose-500/40 text-sm text-rose-100">{error}</div>}

      {!facts && (
        <div className="no-print max-w-3xl mx-auto p-5 rounded-2xl bg-[#0c160f] border border-[#17291c] space-y-4">
          <label className="block text-sm font-semibold text-slate-100" htmlFor="description">Describe your product</label>
          <textarea id="description" rows={4} maxLength={1500} value={description} onChange={(e) => setDescription(e.target.value)}
            className={field} placeholder="What is it, how do people use it, how do you make it, and where do the plants come from?" />
          <p className="text-xs text-slate-300">
            Do not type quantities, your secret recipe or personal details. The text goes to our server and to Groq, whose AI fills in the form. This app does not save it.
          </p>
          <div className="flex flex-wrap items-center gap-2">
            <button type="button" disabled={busy !== null || description.trim().length < 3} onClick={() => start(description)} className={`${button} bg-emerald-600 hover:bg-emerald-500 text-white`}>
              {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4" />} {busy ? 'Reading...' : 'Read my product'}
            </button>
            <button type="button" disabled={busy !== null} onClick={() => start(null)} className={`${button} border border-[#24402c] text-emerald-200 hover:bg-[#142318]`}>
              Fill in the form myself
            </button>
          </div>
          <div className="flex flex-wrap items-center gap-2 text-xs text-slate-300">
            Examples:
            {EXAMPLES.map((x) => (
              <button key={x.label} type="button" onClick={() => setDescription(x.text)} className="px-2.5 py-1.5 rounded-lg bg-[#0e1711] border border-[#24402c] hover:bg-[#152319]">{x.label}</button>
            ))}
          </div>
        </div>
      )}

      {facts && (
        <div className="grid lg:grid-cols-[340px_minmax(0,1fr)] gap-6 items-start print:block">
          <form className="no-print p-5 rounded-2xl bg-[#0c160f] border border-[#17291c] space-y-4" onSubmit={(e) => { e.preventDefault(); build(facts); }}>
            <div>
              <h2 className="text-base font-semibold text-white">Check the facts</h2>
              <p className="text-xs text-slate-300 mt-1">The rules follow these answers, so correct anything that is wrong.</p>
            </div>
            <label className="block text-sm text-slate-200 space-y-1.5">
              <span>Product name</span>
              <input className={field} value={name} maxLength={80} onChange={(e) => setName(e.target.value)} />
            </label>
            {shown.map((q) => (
              <label key={q.key} className="block text-sm text-slate-200 space-y-1.5">
                <span>{q.question}</span>
                <select className={`${field} ${facts[q.key] === 'unknown' ? 'border-amber-500/60' : ''}`} value={facts[q.key]} onChange={(e) => change(q.key, e.target.value)}>
                  {q.options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
                </select>
                {q.help && <span className="block text-xs text-slate-400">{q.help}</span>}
              </label>
            ))}
            {([['Yearly turnover of your business, in crore ₹', turnover, setTurnover], ['Yearly sales of this product at the factory price, in crore ₹', sales, setSales]] as const).map(([label, value, set]) => (
              <label key={label} className="block text-sm text-slate-200 space-y-1.5">
                <span>{label} <span className="text-slate-400">(optional)</span></span>
                <input className={field} type="number" min="0" step="any" inputMode="decimal" value={value} onChange={(e) => set(e.target.value)} onBlur={() => passport && build(facts)} />
              </label>
            ))}
            {!passport && (
              <button type="submit" disabled={busy !== null} className={`${button} w-full bg-emerald-600 hover:bg-emerald-500 text-white`}>
                {busy && <Loader2 className="w-4 h-4 animate-spin" />} Make my Passport
              </button>
            )}
            <button type="button" onClick={() => { setFacts(null); setPassport(null); setChanged(null); setTurnover(''); setSales(''); setName(''); }} className="flex items-center gap-1.5 text-xs text-slate-300 hover:text-white">
              <RotateCcw className="w-3.5 h-3.5" /> Start again
            </button>
          </form>

          {!passport && <p className="no-print text-sm text-slate-300 lg:pt-6">Check the answers, then press “Make my Passport”.</p>}

          {passport && (
            <article className="passport space-y-4 min-w-0" aria-busy={busy === 'build'}>
              <header className="p-5 rounded-2xl bg-[#0c160f] border border-[#17291c] flex flex-wrap items-start justify-between gap-3">
                <div>
                  <p className="text-xs text-slate-300">Product Passport, India, {new Date().toLocaleDateString('en-IN', { day: 'numeric', month: 'long', year: 'numeric' })}</p>
                  <h2 className="text-xl font-bold text-white mt-1 break-words">{name || 'Your product'}</h2>
                </div>
                <button type="button" onClick={savePdf} className={`no-print ${button} bg-emerald-600 hover:bg-emerald-500 text-white`}><Download className="w-4 h-4" /> Save as PDF</button>
              </header>

              <dl className="print-only text-sm">
                {shown.map((q) => <div key={q.key}><dt className="inline font-semibold">{q.question} </dt><dd className="inline">{q.options.find((o) => o.value === facts[q.key])?.label}</dd></div>)}
                {turnover && <div><dt className="inline font-semibold">Yearly turnover: </dt><dd className="inline">₹{turnover} crore</dd></div>}
                {sales && <div><dt className="inline font-semibold">Yearly sales of this product: </dt><dd className="inline">₹{sales} crore</dd></div>}
              </dl>

              {changed && (
                <div role="status" className="no-print p-4 rounded-xl bg-sky-500/10 border border-sky-500/40 text-sm text-sky-100 space-y-2">
                  <p><strong>Your change updated this page.</strong> New or different points are marked “Changed”.</p>
                  {changed.gone.length > 0 && <div>No longer applies:<ul className="list-disc ml-5 mt-1 space-y-1">{changed.gone.map((t) => <li key={t} className="line-through">{t}</li>)}</ul></div>}
                </div>
              )}

              {passport.missing.length > 0 && (
                <div className="p-4 rounded-xl bg-amber-500/10 border border-amber-500/40 text-sm text-amber-100">
                  <p className="font-semibold">Answer these to make the Passport exact:</p>
                  <ul className="list-disc ml-5 mt-1 space-y-1">{passport.missing.map((m) => <li key={m.key}>{m.question} <span className="text-amber-200/90">{m.why}</span></li>)}</ul>
                </div>
              )}

              {lang !== 'en' && Object.keys(translated).length > 0 && (
                <p className="p-3 rounded-lg bg-sky-500/10 border border-sky-500/30 text-sm text-sky-100">Machine translation by Bhashini. It can contain mistakes. The English text and the law are the reference.</p>
              )}

              {passport.sections.map((s) => (
                <section key={s.id} className="p-5 rounded-2xl bg-[#0c160f] border border-[#17291c]">
                  <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-[#1b2f21]">
                    <h3 className="text-base font-semibold text-white">{s.title}</h3>
                    <span className={`px-2.5 py-1 rounded-md border text-sm font-semibold ${LEVEL[s.level]}`}>{s.verdict}{changed?.ids.has(`verdict.${s.id}`) && <span className="no-print"> (changed)</span>}</span>
                  </div>
                  <ul className="mt-3 space-y-3 text-sm leading-relaxed text-slate-200">
                    {s.points.map((p, n) => (
                      <li key={p.id} className={`pl-3 border-l-2 ${changed?.ids.has(p.id) ? 'border-sky-400 bg-sky-500/10 py-2 pr-2 rounded-r' : p.open ? 'border-amber-500/60' : 'border-emerald-700'}`}>
                        {changed?.ids.has(p.id) && <span className="no-print mr-2 text-xs font-semibold text-sky-200">Changed</span>}
                        {p.open && <AlertTriangle className="inline w-4 h-4 mr-1.5 text-amber-300" aria-label="Not in our law files" />}
                        {translated[s.id]?.[n] ?? p.text}
                        {p.sources.length > 0 && (
                          <span className="block mt-1">
                            {p.sources.map((a) => (
                              <button key={a} type="button" onClick={() => onInspect(passport.sources[a])} className="mr-3 text-left text-xs text-emerald-300 underline underline-offset-2 hover:text-emerald-200">{a}</button>
                            ))}
                          </span>
                        )}
                      </li>
                    ))}
                    {!s.points.length && <li className="text-slate-300">Answer the open questions first.</li>}
                  </ul>
                </section>
              ))}

              {passport.forms.length > 0 && (
                <section className="p-5 rounded-2xl bg-[#0c160f] border border-[#17291c]">
                  <h3 className="text-base font-semibold text-white pb-3 border-b border-[#1b2f21]">Your forms</h3>
                  <div className="overflow-x-auto">
                    <table className="w-full mt-2 text-sm text-left text-slate-200">
                      <thead className="text-xs text-slate-300"><tr><th className="py-2 pr-4">Form</th><th className="py-2 pr-4">What for</th><th className="py-2">Where</th></tr></thead>
                      <tbody>{passport.forms.map((f) => <tr key={f.form} className="border-t border-[#1b2f21] align-top"><td className="py-2 pr-4 font-semibold whitespace-nowrap">{f.form}</td><td className="py-2 pr-4">{f.purpose}</td><td className="py-2">{f.where}</td></tr>)}</tbody>
                    </table>
                  </div>
                </section>
              )}

              <div className="text-xs text-slate-300 space-y-1">
                {passport.unchecked.length > 0 && <p>Not rechecked against a current source yet: {passport.unchecked.join('; ')}.</p>}
                <p>Information only, not legal advice. Please confirm with a registered patent agent or the authority before you act.</p>
              </div>
            </article>
          )}
        </div>
      )}
    </div>
  );
};
