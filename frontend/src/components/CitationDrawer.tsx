import React from 'react';
import { X, ExternalLink, Bookmark, Scale } from 'lucide-react';

export interface RetrievedChunk {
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
        <div>
          <div className="flex items-center justify-between pb-4 border-b border-slate-800">
            <div className="flex items-center gap-2">
              <Scale className="w-5 h-5 text-emerald-400" />
              <h3 className="text-base font-bold text-slate-100">Source</h3>
            </div>
            <button
              onClick={onClose}
              className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800"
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

            <div className="flex flex-wrap gap-2">
              <span className="px-2.5 py-1 rounded-md text-xs font-medium bg-slate-800 text-slate-300 border border-slate-700">
                {chunk.jurisdiction === 'IN' ? 'India' : 'International'}
              </span>
              <span className={`px-2.5 py-1 rounded-md text-xs font-medium border ${status.style}`}>{status.label}</span>
            </div>

            <div className="mt-4">
              <span className="text-xs font-semibold text-slate-400">Our summary of this rule (not the official text):</span>
              <div className="mt-2 p-4 rounded-xl bg-slate-950 border border-slate-800 text-sm leading-relaxed text-slate-200 max-h-96 overflow-y-auto whitespace-pre-wrap">
                {chunk.content}
              </div>
            </div>
          </div>
        </div>

        <div className="pt-4 border-t border-slate-800 flex items-center justify-between">
          <div className="flex items-center gap-2 text-xs text-slate-400">
            <Bookmark className="w-4 h-4 text-slate-500" />
            <span>{chunk.last_checked ? `Checked on ${chunk.last_checked}` : 'Not rechecked yet'}</span>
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