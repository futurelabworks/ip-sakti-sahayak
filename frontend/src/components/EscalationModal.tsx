import React, { useState, useEffect } from 'react';
import { X, FileText, UserCheck, CheckCircle, Download } from 'lucide-react';

interface Props {
  isOpen: boolean;
  onClose: () => void;
  category: string;
  query: string;
  citations: string[];
  apiBaseUrl: string;
}

export const EscalationModal: React.FC<Props> = ({ isOpen, onClose, category, query, citations, apiBaseUrl }) => {
  const [email, setEmail] = useState('');
  const [name, setName] = useState('');
  const [submittedDocket, setSubmittedDocket] = useState<string | null>(null);
  const [dossierText, setDossierText] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [failed, setFailed] = useState(false);

  // A new question needs a new summary.
  useEffect(() => {
    setSubmittedDocket(null);
    setDossierText(null);
  }, [query]);

  if (!isOpen) return null;

  const handleEscalate = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setFailed(false);
    try {
      const res = await fetch(`${apiBaseUrl}/api/escalate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          user_query: query,
          product_category: category,
          applicant_name: name,
          contact_email: email,
          citations,
        }),
      });
      if (!res.ok) throw new Error('Request failed');
      const data = await res.json();
      setSubmittedDocket(data.docket_id);
      setDossierText(data.briefing_dossier);
    } catch {
      setFailed(true);
    } finally {
      setLoading(false);
    }
  };

  const downloadDossier = () => {
    if (!dossierText) return;
    const blob = new Blob([dossierText], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `${submittedDocket}_summary.txt`;
    link.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm">
      <div className="max-w-md w-full bg-slate-900 border border-slate-800 rounded-2xl shadow-2xl p-6">
        <div className="flex justify-between items-center pb-3 border-b border-slate-800">
          <div className="flex items-center gap-2">
            <UserCheck className="w-5 h-5 text-emerald-400" />
            <h3 className="text-base font-bold text-slate-100">Summary for an expert</h3>
          </div>
          <button onClick={onClose} className="text-slate-400 hover:text-white">
            <X className="w-4 h-4" />
          </button>
        </div>

        {submittedDocket ? (
          <div className="py-6 text-center space-y-4">
            <CheckCircle className="w-12 h-12 text-emerald-400 mx-auto" />
            <div>
              <h4 className="text-sm font-bold text-slate-100">Summary ready</h4>
              <div className="mt-2 p-3 bg-slate-950 rounded-lg border border-slate-800 font-mono text-xs text-emerald-400">
                {submittedDocket}
              </div>
            </div>
            <p className="text-xs text-slate-400 leading-relaxed">
              This has not been sent to anyone. Download it and share it with a patent agent or your institute's IP cell.
            </p>
            <div className="flex gap-2 pt-2">
              <button
                onClick={downloadDossier}
                className="flex-1 py-2.5 bg-emerald-600 hover:bg-emerald-500 text-white rounded-lg text-xs font-semibold flex items-center justify-center gap-2 transition"
              >
                <Download className="w-4 h-4" />
                <span>Download (.txt)</span>
              </button>
              <button
                onClick={onClose}
                className="px-4 py-2.5 bg-slate-800 hover:bg-slate-700 text-slate-300 rounded-lg text-xs font-semibold"
              >
                Close
              </button>
            </div>
          </div>
        ) : (
          <form onSubmit={handleEscalate} className="mt-4 space-y-4">
            <div className="p-3 rounded-lg bg-slate-950 border border-slate-800 text-xs">
              <span className="text-slate-400">Product type: </span>
              <span className="font-semibold text-emerald-400">{category}</span>
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">Your name or organisation</label>
              <input
                type="text"
                required
                placeholder="Name"
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="w-full px-3 py-2 bg-slate-950 border border-slate-800 rounded-lg text-xs text-slate-200 focus:border-emerald-500 outline-none"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">Email</label>
              <input
                type="email"
                required
                placeholder="name@example.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full px-3 py-2 bg-slate-950 border border-slate-800 rounded-lg text-xs text-slate-200 focus:border-emerald-500 outline-none"
              />
            </div>

            {failed && <p role="alert" className="text-xs text-rose-300">Could not create the summary. Please check that the backend is running.</p>}

            <button
              type="submit"
              disabled={loading}
              className="w-full mt-2 py-2.5 bg-emerald-600 hover:bg-emerald-500 text-white rounded-lg text-xs font-semibold flex items-center justify-center gap-2 shadow-lg shadow-emerald-950/50 transition"
            >
              <FileText className="w-3.5 h-3.5" />
              <span>{loading ? 'Creating...' : 'Create summary'}</span>
            </button>
          </form>
        )}
      </div>
    </div>
  );
};