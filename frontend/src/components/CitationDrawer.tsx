import React from 'react';
import { X, ExternalLink, Bookmark, Scale } from 'lucide-react';

interface OfficialText {
  citation_anchor: string;
  title: string;
  as_on: string;
  source_url: string;
  content: string;
}

export interface RetrievedChunk {
  kind: 'summary' | 'official';
  official?: OfficialText[];
  /** The exact words that prove the answer. */
  quotes?: string[];
  as_on?: string;
  chunk_id: string;
  citation_anchor: string;
  jurisdiction: string;
  regime: string;
  title: string;
  status: 'in_force' | 'replaced' | 'not_in_force';
  last_checked: string | null;
  source_url: string | null;
  role: 'cited' | 'related';
  content: string;
}

interface Props {
  isOpen: boolean;
  onClose: () => void;
  chunk: RetrievedChunk | null;
}

/** Marks the words that prove the answer. */
const Marked: React.FC<{ text: string; quotes: string[] }> = ({ text, quotes }) => {
  const quote = quotes.find((q) => q && text.includes(q));
  if (!quote) return <>{text}</>;
  const start = text.indexOf(quote);
  return (
    <>
      <Marked text={text.slice(0, start)} quotes={quotes} />
      <mark className="bg-emerald-500/25 text-emerald-50 rounded px-0.5">{quote}</mark>
      <Marked text={text.slice(start + quote.length)} quotes={quotes} />
    </>
  );
};

/** Shows law text, and turns lines such as "Up to 5 crore | Nil" into a table. */
const LawBody: React.FC<{ text: string; quotes: string[] }> = ({ text, quotes }) => {
  const blocks: { table: boolean; lines: string[] }[] = [];
  for (const line of text.split('\n')) {
    const table = line.includes(' | ');
    const last = blocks[blocks.length - 1];
    if (last?.table === table) last.lines.push(line);
    else blocks.push({ table, lines: [line] });
  }
  return (
    <>
      {blocks.map(({ table, lines }, n) => {
        if (!table) return <p key={n} className="whitespace-pre-wrap"><Marked text={lines.join('\n')} quotes={quotes} /></p>;
        const [head, ...rows] = lines.map((line) => line.split(' | '));
        return (
          <div key={n} className="my-3 overflow-x-auto">
            <table className="w-full text-xs text-left border border-slate-700">
              <thead className="bg-slate-800 text-slate-200">
                <tr>{head.map((cell, c) => <th key={c} className="p-2 font-semibold align-top border border-slate-700">{cell}</th>)}</tr>
              </thead>
              <tbody>
                {rows.map((row, r) => (
                  <tr key={r}>{row.map((cell, c) => <td key={c} className="p-2 align-top border border-slate-700">{cell}</td>)}</tr>
                ))}
              </tbody>
            </table>
          </div>
        );
      })}
    </>
  );
};

const LawText: React.FC<{ law: OfficialText; quotes: string[] }> = ({ law, quotes }) => (
  <div className="rounded-xl bg-slate-950 border border-emerald-900 p-4">
    <p className="text-sm font-semibold text-slate-100">{law.citation_anchor}</p>
    <p className="text-xs text-slate-400 mt-0.5">{law.title}</p>
    <div className="mt-3 text-sm leading-relaxed text-slate-200 max-h-96 overflow-y-auto"><LawBody text={law.content} quotes={quotes} /></div>
    <p className="mt-3 text-xs text-slate-400">
      Law as on {law.as_on}.{' '}
      <a href={law.source_url} target="_blank" rel="noopener noreferrer" className="text-emerald-400 hover:underline">
        Compare with the official source
      </a>
    </p>
  </div>
);

export const CitationDrawer: React.FC<Props> = ({ isOpen, onClose, chunk }) => {
  if (!isOpen || !chunk) return null;

  const status = {
    in_force: { label: 'In force', style: 'bg-emerald-950/60 text-emerald-300 border-emerald-800' },
    replaced: { label: 'Replaced: do not use', style: 'bg-amber-500/10 text-amber-200 border-amber-500/40' },
    not_in_force: { label: 'Not in force yet', style: 'bg-amber-500/10 text-amber-200 border-amber-500/40' },
  }[chunk.status];

  return (
    <div className="fixed inset-0 z-50 overflow-hidden bg-black/60 backdrop-blur-sm transition-opacity">
      <div className="fixed inset-y-0 right-0 max-w-xl w-full bg-slate-900 border-l border-slate-800 shadow-2xl p-6 flex flex-col justify-between">
        <div className="min-h-0 overflow-y-auto pr-1">
          <div className="flex items-center justify-between pb-4 border-b border-slate-800">
            <div className="flex items-center gap-2">
              <Scale className="w-5 h-5 text-emerald-400" />
              <h3 className="text-base font-bold text-slate-100">Source</h3>
            </div>
            <button
              onClick={onClose}
              aria-label="Close" className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800"
            >
              <X className="w-5 h-5" />
            </button>
          </div>

          <div className="mt-5 space-y-4">
            <div>
              <span className="text-xs font-semibold text-emerald-400">
                {chunk.title}
              </span>
              <h4 className="text-lg font-bold text-slate-100 mt-0.5">{chunk.citation_anchor}</h4>
            </div>

            {(chunk.quotes?.length ?? 0) > 0 && (
              <p className="text-xs text-emerald-300">The green words are the proof for this answer.</p>
            )}

            <div className="flex flex-wrap gap-2">
              <span className="px-2.5 py-1 rounded-md text-xs font-medium bg-slate-800 text-slate-300 border border-slate-700">
                {chunk.jurisdiction === 'IN' ? 'India' : 'International'}
              </span>
              <span className={`px-2.5 py-1 rounded-md text-xs font-medium border ${status.style}`}>{status.label}</span>
            </div>

            {chunk.kind === 'official' && <LawText law={{ ...chunk, as_on: chunk.as_on ?? '', source_url: chunk.source_url ?? '' }} quotes={chunk.quotes ?? []} />}

            {chunk.kind === 'summary' && <div className="mt-4">
              <span className="text-xs font-semibold text-slate-400">Our summary (not the official text):</span>
              <div className="mt-2 p-4 rounded-xl bg-slate-950 border border-slate-800 text-sm leading-relaxed text-slate-200 max-h-96 overflow-y-auto whitespace-pre-wrap">
                <Marked text={chunk.content} quotes={chunk.quotes ?? []} />
              </div>
            </div>}

            {chunk.kind === 'summary' && (chunk.official?.length ? (
              <div className="space-y-3">
                <span className="text-xs font-semibold text-emerald-400">Text of the law:</span>
                {chunk.official.map((law) => <LawText key={law.citation_anchor} law={law} quotes={chunk.quotes ?? []} />)}
              </div>
            ) : (
              <p className="text-xs text-slate-400">The law text for this rule is not in the app yet. Use the source link where one is shown.</p>
            ))}
          </div>
        </div>

        <div className="pt-4 border-t border-slate-800 flex items-center justify-between">
          <div className="flex items-center gap-2 text-xs text-slate-400">
            <Bookmark className="w-4 h-4 text-slate-500" />
            <span>{chunk.kind === 'official' ? `Law as on ${chunk.as_on}` : chunk.last_checked ? `Summary checked on ${chunk.last_checked}` : 'Summary not rechecked yet'}</span>
          </div>
          {chunk.source_url && (
          <a
            href={chunk.source_url}
            target="_blank"
            rel="noopener noreferrer"
            className="flex items-center gap-2 px-4 py-2 bg-emerald-600 hover:bg-emerald-500 text-white rounded-lg text-xs font-semibold transition"
          >
            <span>Open the source</span>
            <ExternalLink className="w-3.5 h-3.5" />
          </a>
          )}
        </div>
      </div>
    </div>
  );
};