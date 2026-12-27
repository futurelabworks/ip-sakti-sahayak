import React from 'react';
import { AlertTriangle, ExternalLink, FileText } from 'lucide-react';
import { RetrievedChunk } from './CitationDrawer';

export interface AnalysisResult {
  status: 'completed' | 'refused' | 'clarification_required';
  question_language?: string;
  category: string;
  refusal: { kind: string; title: string; message: string; links: string[] } | null;
  sections: Partial<Record<'IN' | 'INT', string>>;
  evidence: { cited?: number; rechecked?: number; label?: string; notes?: string[] };
  retrieved_chunks: RetrievedChunk[];
  escalate_to_human: boolean;
  citations: string[];
  pipeline?: any;
}

interface Props {
  result: AnalysisResult;
  translated: Record<string, string> | null;
  onInspect: (chunk: RetrievedChunk) => void;
  onPrepareSummary: () => void;
}

const TITLES = { IN: 'India', INT: 'International' } as const;

const STATUS_MARK: Record<string, string> = { replaced: ' (replaced)', not_in_force: ' (not in force)' };

const SourceButton: React.FC<{ chunk: RetrievedChunk; onClick: () => void }> = ({ chunk, onClick }) => (
  <button
    type="button"
    onClick={onClick}
    className={`px-2.5 py-1 rounded-md text-xs text-left border transition ${
      chunk.status === 'in_force'
        ? 'bg-[#142318] hover:bg-[#1b3121] text-emerald-300 border-[#203a28]'
        : 'bg-amber-500/10 hover:bg-amber-500/20 text-amber-200 border-amber-500/30'
    }`}
  >
    {chunk.citation_anchor}
    {STATUS_MARK[chunk.status] || ''}
  </button>
);

export const AnswerPanel: React.FC<Props> = ({ result, translated, onInspect, onPrepareSummary }) => {
  const summaryButton = (
    <button
      type="button"
      onClick={onPrepareSummary}
      className="flex items-center gap-2 px-3.5 py-2 rounded-lg bg-amber-500/10 border border-amber-500/30 text-amber-200 text-xs font-medium hover:bg-amber-500/20 transition"
    >
      <FileText className="w-3.5 h-3.5" />
      <span>Prepare a summary for an expert</span>
    </button>
  );

  const translationNote = translated && (
    <p className="p-3 rounded-lg bg-sky-500/10 border border-sky-500/30 text-sm text-sky-100">
      Machine translation by Bhashini. It can contain mistakes. The English answer and the text of the law are the reference.
    </p>
  );

  if (result.refusal) {
    return (
      <div role="status" className="w-full max-w-3xl mx-auto p-6 rounded-2xl bg-[#14110a] border border-amber-500/30 space-y-4">
        <div className="flex items-start gap-3">
          <AlertTriangle className="w-5 h-5 text-amber-300 shrink-0 mt-0.5" />
          <div className="space-y-2">
            <h2 className="text-base font-semibold text-slate-100">{translated?.title ?? result.refusal.title}</h2>
            <p className="text-sm leading-relaxed text-slate-300">{translated?.message ?? result.refusal.message}</p>
            {result.refusal.links?.map((link) => (
              <a key={link} href={link} target="_blank" rel="noopener noreferrer"
                className="flex items-center gap-1.5 text-sm text-emerald-300 hover:text-emerald-200">
                {link.replace('https://', '')} <ExternalLink className="w-3.5 h-3.5" />
              </a>
            ))}
          </div>
        </div>
        {translationNote}
        {result.escalate_to_human && summaryButton}
      </div>
    );
  }

  return (
    <div className="space-y-5 w-full max-w-3xl mx-auto">
      <div className="flex flex-wrap items-center justify-between gap-3 p-4 rounded-xl bg-[#0c160f] border border-[#17291c]">
        <div className="space-y-1 text-xs">
          <div className="text-slate-400">
            Product type: <span className="font-semibold text-emerald-300">{result.category}</span>
          </div>
          <div className="text-slate-300">{result.evidence.label}</div>
        </div>
        {result.escalate_to_human && summaryButton}
      </div>

      {translationNote}

      {(['IN', 'INT'] as const).map((side) => {
        const text = translated?.[side] ?? result.sections[side];
        if (!text) return null;
        const chunks = result.retrieved_chunks.filter((c) => c.jurisdiction === side);
        const cited = chunks.filter((c) => c.role === 'cited');
        const related = chunks.filter((c) => c.role === 'related');
        return (
          <section key={side} className="p-6 rounded-2xl bg-[#0c160f] border border-[#17291c]">
            <h2 className={`text-base font-semibold pb-3 border-b border-[#1b2f21] ${side === 'IN' ? 'text-emerald-300' : 'text-sky-300'}`}>
              {TITLES[side]}
            </h2>
            <ul className="mt-4 space-y-3 text-sm leading-relaxed text-slate-200">
              {text.split('\n').filter(Boolean).map((line) => {
                const [, body, sources] = line.match(/^•?\s*(.*?)(?:\s*\[([^\]]+)\])?\s*$/) || [null, line, ''];
                return (
                  <li key={line} className="flex gap-2.5">
                    <span className="text-emerald-500 select-none">•</span>
                    <span>
                      {body}
                      {sources && <span className="block text-xs text-slate-400 mt-0.5">{sources}</span>}
                    </span>
                  </li>
                );
              })}
            </ul>
            <div className="mt-6 pt-4 border-t border-[#1b2f21] space-y-3">
              <div>
                <h3 className="text-xs font-semibold text-slate-300 mb-2">Sources used</h3>
                <div className="flex flex-wrap gap-2">
                  {cited.map((c) => <SourceButton key={c.chunk_id} chunk={c} onClick={() => onInspect(c)} />)}
                </div>
              </div>
              {related.length > 0 && (
                <div>
                  <h3 className="text-xs font-semibold text-slate-400 mb-2">Related, not used in this answer</h3>
                  <div className="flex flex-wrap gap-2">
                    {related.map((c) => <SourceButton key={c.chunk_id} chunk={c} onClick={() => onInspect(c)} />)}
                  </div>
                </div>
              )}
            </div>
          </section>
        );
      })}

      {result.evidence.notes?.map((note) => (
        <p key={note} className="p-3 rounded-lg bg-amber-500/10 border border-amber-500/30 text-sm text-amber-100">{note}</p>
      ))}
      <p className="text-xs text-slate-400">
        Information only, not legal advice. Please confirm with a registered patent agent or the authority before you act.
      </p>
    </div>
  );
};
