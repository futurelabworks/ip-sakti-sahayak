import React, { useState, useEffect, useRef } from 'react';
import { JurisdictionSwitch, JurisdictionMode } from './components/JurisdictionSwitch';
import { CitationDrawer, RetrievedChunk } from './components/CitationDrawer';
import { DiagnosticModal } from './components/DiagnosticModal';
import { EscalationModal } from './components/EscalationModal';
import { AgentReasoningTrace } from './components/AgentReasoningTrace';
import { PrivacyNote } from './components/PrivacyNote';
import { ProductPassport } from './components/ProductPassport';
import { AnswerPanel, AnalysisResult } from './components/AnswerPanel';
import {
  Search, Sparkles, Languages, Mic, MicOff, Loader2, Leaf, Plus, LayoutDashboard, Users,
  ExternalLink, IdCard, ShieldCheck, Globe, FileSearch, Landmark, FileText,
} from 'lucide-react';

export default function App() {
  const [page, setPage] = useState<'ask' | 'passport'>('ask');
  const [jurisdiction, setJurisdiction] = useState<JurisdictionMode>('IN');
  const [inputQuery, setInputQuery] = useState('');
  const [loading, setLoading] = useState(false);
  const [analysisResult, setAnalysisResult] = useState<AnalysisResult | null>(null);
  const [askedQuery, setAskedQuery] = useState('');
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [translated, setTranslated] = useState<Record<string, string> | null>(null);
  const [translationNote, setTranslationNote] = useState<string | null>(null);

  // Vernacular Translation & Voice State
  const [selectedLang, setSelectedLang] = useState('en');
  const [translating, setTranslating] = useState(false);
  const [isListening, setIsListening] = useState(false);
  const recognitionRef = useRef<any>(null);

  // Modals & Drawers
  const [diagnosticOpen, setDiagnosticOpen] = useState(false);
  const [selectedChunk, setSelectedChunk] = useState<RetrievedChunk | null>(null);
  const [escalationOpen, setEscalationOpen] = useState(false);
  const [clarifyingQuestions, setClarifyingQuestions] = useState<any[]>([]);
  const [activeNode, setActiveNode] = useState<string | null>(null);
  const [completedNodes, setCompletedNodes] = useState<string[]>([]);
  const [pipelineData, setPipelineData] = useState<any>(null);

  // Vercel gives every test branch its own address with "-git-". That copy talks to the test server, never to the live one.
  const API_BASE_URL = window.location.hostname.includes('-git-')
    ? 'https://ip-sakti-test.onrender.com'
    : import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000';

  // Initialize Speech Recognition for Indic Languages
  useEffect(() => {
    const SpeechRecognition =
      (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;

    if (SpeechRecognition) {
      const recognition = new SpeechRecognition();
      recognition.continuous = false;
      recognition.interimResults = false;

      const langMap: Record<string, string> = {
        en: 'en-IN',
        hi: 'hi-IN',
        ta: 'ta-IN',
        te: 'te-IN',
        mr: 'mr-IN',
        bn: 'bn-IN',
      };
      recognition.lang = langMap[selectedLang] || 'en-IN';

      recognition.onstart = () => setIsListening(true);
      recognition.onend = () => setIsListening(false);
      recognition.onerror = () => setIsListening(false);

      recognition.onresult = (event: any) => {
        const transcript = event.results[0][0].transcript;
        setInputQuery((prev) => (prev ? `${prev} ${transcript}` : transcript));
      };

      recognitionRef.current = recognition;
    }
  }, [selectedLang]);

  const toggleListening = () => {
    if (!recognitionRef.current) {
      setErrorMessage('Voice input does not work in this browser. Please use Chrome or Edge.');
      return;
    }

    if (isListening) {
      recognitionRef.current.stop();
    } else {
      recognitionRef.current.start();
    }
  };

  const executeAnalysis = async (queryText: string, answers: Record<string, string> | null = null) => {
    if (!queryText.trim()) return;
    setLoading(true);
    setErrorMessage(null);
    setAskedQuery(queryText);

    // If answers are already provided, we know we are running the full multi-agent pipeline
    if (answers) {
      setActiveNode('scope');
      setCompletedNodes([]);
    } else {
      // For initial queries, wait for the backend to tell us if clarification is needed
      setActiveNode(null);
      setCompletedNodes([]);
      setAnalysisResult(null);
    }

    try {
      setPipelineData(null);

      const response = await fetch(`${API_BASE_URL}/api/analyze/stream`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          query: queryText,
          user_answers: answers,
          forced_jurisdiction: jurisdiction,
        }),
      });

      if (!response.ok || !response.body) {
        const errData = await response.json().catch(() => ({}));
        throw new Error(errData.detail || `Server returned error status ${response.status}`);
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder('utf-8');
      let buffer = '';

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n\n');
        buffer = lines.pop() || '';

        for (const line of lines) {
          const cleanLine = line.trim();
          if (!cleanLine.startsWith('data: ')) continue;

          const rawData = cleanLine.replace(/^data:\s*/, '');
          const payload = JSON.parse(rawData);

            if (payload.event === 'clarification') {
              setClarifyingQuestions(payload.questions || []);
              setDiagnosticOpen(true);
              setAnalysisResult(null);

              if (payload.pipeline) {
                setPipelineData(payload.pipeline);
              }

              setLoading(false);
              setActiveNode(null);
              return;

            } else if (payload.event === 'node_complete') {
              // 1. Mark node as finished
              setCompletedNodes((prev) => [...new Set([...prev, payload.node])]);

              // 2. Update pipeline metadata independently
              if (payload.target_agents) {
                setPipelineData((prev: any) => ({
                  ...prev,
                  target_agents: payload.target_agents,
                  reasoning_trace: payload.reasoning_trace || prev?.reasoning_trace || [],
                }));
              }

              // 3. Show the next step that will run
              const order = ['scope', 'classify', 'route', ...(payload.target_agents || []), 'synthesis'];
              setActiveNode(order[order.indexOf(payload.node) + 1] ?? null);

            } else if (payload.event === 'complete') {
              if (payload.result?.pipeline) {
                setPipelineData(payload.result.pipeline);
              }
              setAnalysisResult(payload.result);
              // Someone who asks in Hindi should read the answer in Hindi.
              if (selectedLang === 'en' && ['hi', 'ta', 'te', 'mr', 'bn'].includes(payload.result?.question_language)) {
                setSelectedLang(payload.result.question_language);
              }
              setClarifyingQuestions([]);
              setActiveNode(null);

            } else if (payload.event === 'error') {
              throw new Error(payload.message || 'Stream processing failure');
            }
        } // closes: for (const line of lines)
      } // closes: while (true)
    } catch (err: any) { // closes: try (line 118)
      setErrorMessage(
        err instanceof TypeError
          ? `Cannot reach the backend at ${API_BASE_URL}. Please check that it is running.`
          : err.message,
      );
    } finally {
      setLoading(false);
      setActiveNode(null);
    }
  }

  // Translate for display only. The English answer is kept, so switching back restores it.
  useEffect(() => {
    setTranslated(null);
    setTranslationNote(null);
    if (!analysisResult || selectedLang === 'en') return;

    let cancelled = false;
    const parts: Record<string, string> = analysisResult.refusal
      ? { title: analysisResult.refusal.title, message: analysisResult.refusal.message }
      : (analysisResult.sections as Record<string, string>);

    (async () => {
      setTranslating(true);
      try {
        const entries = await Promise.all(
          Object.entries(parts).map(async ([key, text]) => {
            const res = await fetch(`${API_BASE_URL}/api/translate`, {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ text, target_language: selectedLang }),
            });
            if (!res.ok) throw new Error('Translation failed');
            const data = await res.json();
            if (!data.translated) throw new Error('Translation unavailable');
            return [key, data.translated_text];
          }),
        );
        if (!cancelled) setTranslated(Object.fromEntries(entries));
      } catch {
        if (!cancelled) setTranslationNote('Translation is not available right now, so the answer is shown in English.');
      } finally {
        if (!cancelled) setTranslating(false);
      }
    })();

    return () => {
      cancelled = true;
      setTranslating(false);
    };
  }, [analysisResult, selectedLang]);

  const handleDiagnosticSubmit = (answers: Record<string, string>) => {
    setDiagnosticOpen(false);
    executeAnalysis(inputQuery, answers);
  };

  const handleDiagnosticClose = () => {
    setDiagnosticOpen(false);
    setClarifyingQuestions([]);
  };

  const handleScenarioClick = (queryText: string) => {
    setInputQuery(queryText);
    executeAnalysis(queryText);
  };

  const navStyle = (active: boolean) => `w-full flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-left transition border ${
    active ? 'bg-[#111e14] text-emerald-400 font-semibold border-emerald-900/30' : 'border-transparent text-slate-400 hover:text-slate-200 hover:bg-[#0e1810]'}`;

  return (
    <div className="flex min-h-screen bg-[#070d09] text-slate-100 font-sans selection:bg-emerald-500/30 selection:text-emerald-200">
      {/* 1. Sidebar Navigation */}
      <aside className="hidden lg:flex w-64 border-r border-[#142318] bg-[#0a120c] flex-col justify-between shrink-0 select-none z-20">
        <div>
          {/* Logo Brand Header */}
          <div className="p-6 flex items-center gap-3 border-b border-[#142318]">
            <div className="w-10 h-10 rounded-2xl bg-emerald-500/15 border border-emerald-500/30 flex items-center justify-center text-emerald-400 shadow-inner">
              <Leaf className="w-5 h-5 fill-emerald-500/20" />
            </div>
            <div>
              <div className="text-sm font-bold tracking-wide text-white">IP-SAKTI</div>
              <div className="text-[11px] text-emerald-500/80 font-medium tracking-tight">Sahayak AI</div>
            </div>
          </div>

          {/* New Query Trigger */}
          <div className="p-4">
            <button
              onClick={() => {
                setPage('ask');
                setAnalysisResult(null);
                setInputQuery('');
              }}
              className="w-full flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl bg-emerald-950/40 border border-emerald-700/40 text-emerald-300 hover:bg-emerald-900/50 text-xs font-semibold transition shadow-sm"
            >
              <Plus className="w-4 h-4" />
              <span>New question</span>
            </button>
          </div>

          {/* Core Navigation Items */}
          <nav className="px-3 space-y-1 text-xs">
            <button 
              onClick={() => setPage('ask')}
              className={navStyle(page === 'ask')}
            >
              <LayoutDashboard className="w-4 h-4" />
              <span>Ask a question</span>
            </button>
            <button onClick={() => setPage('passport')} className={navStyle(page === 'passport')}>
              <IdCard className="w-4 h-4" />
              <span>Product Passport</span>
            </button>
            <button 
              onClick={() => setEscalationOpen(true)}
              className="w-full flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-slate-400 hover:text-slate-200 hover:bg-[#0e1810] transition text-left"
            >
              <Users className="w-4 h-4" />
              <span>Summary for an expert</span>
            </button>
          </nav>

          {/* Official Registries & Portals */}
          <div className="mt-6 px-4">
            <div className="text-[10px] font-bold text-slate-500 uppercase tracking-wider mb-2 px-2">
              Official websites
            </div>
            <div className="space-y-1 text-xs">
              <a
                href="https://ipindia.gov.in"
                target="_blank"
                rel="noreferrer"
                className="flex items-center justify-between px-3 py-2 rounded-lg text-slate-400 hover:text-emerald-300 hover:bg-[#0e1810] transition group"
              >
                <div className="flex items-center gap-2.5">
                  <Landmark className="w-3.5 h-3.5 text-slate-500 group-hover:text-emerald-400 transition" />
                  <span>IP India (IPO)</span>
                </div>
                <ExternalLink className="w-3 h-3 text-slate-600 group-hover:text-slate-400" />
              </a>

              <a
                href="https://nbaindia.nic.in"
                target="_blank"
                rel="noreferrer"
                className="flex items-center justify-between px-3 py-2 rounded-lg text-slate-400 hover:text-emerald-300 hover:bg-[#0e1810] transition group"
              >
                <div className="flex items-center gap-2.5">
                  <ShieldCheck className="w-3.5 h-3.5 text-slate-500 group-hover:text-emerald-400 transition" />
                  <span>Biodiversity Authority</span>
                </div>
                <ExternalLink className="w-3 h-3 text-slate-600 group-hover:text-slate-400" />
              </a>

              <a
                href="https://www.tkdl.res.in"
                target="_blank"
                rel="noreferrer"
                className="flex items-center justify-between px-3 py-2 rounded-lg text-slate-400 hover:text-emerald-300 hover:bg-[#0e1810] transition group"
              >
                <div className="flex items-center gap-2.5">
                  <FileSearch className="w-3.5 h-3.5 text-slate-500 group-hover:text-emerald-400 transition" />
                  <span>TKDL</span>
                </div>
                <ExternalLink className="w-3 h-3 text-slate-600 group-hover:text-slate-400" />
              </a>

              <a
                href="https://www.wipo.int"
                target="_blank"
                rel="noreferrer"
                className="flex items-center justify-between px-3 py-2 rounded-lg text-slate-400 hover:text-emerald-300 hover:bg-[#0e1810] transition group"
              >
                <div className="flex items-center gap-2.5">
                  <Globe className="w-3.5 h-3.5 text-slate-500 group-hover:text-emerald-400 transition" />
                  <span>WIPO</span>
                </div>
                <ExternalLink className="w-3 h-3 text-slate-600 group-hover:text-slate-400" />
              </a>
            </div>
          </div>
        </div>

        {/* Sidebar Footer */}
        <div className="p-4 border-t border-[#142318] space-y-2">
          <div className="px-2 text-[10px] text-slate-600 leading-tight">
            Answers come only from the law files loaded in this app.
          </div>
        </div>
      </aside>

      {/* 2. Main Canvas Viewport */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Top Navbar */}
        <header className="app-bar h-16 gap-3 border-b border-[#142318] bg-[#0a120c]/90 backdrop-blur-md px-4 lg:px-8 flex items-center justify-between sticky top-0 z-30">
          <nav className="flex lg:hidden gap-1 text-xs font-semibold">
            {([['ask', 'Ask'], ['passport', 'Passport']] as const).map(([id, label]) => (
              <button key={id} onClick={() => setPage(id)} aria-current={page === id ? 'page' : undefined}
                className={`px-3 py-2 rounded-lg ${page === id ? 'bg-[#142318] text-emerald-300' : 'text-slate-300'}`}>{label}</button>
            ))}
          </nav>
          <div className="hidden lg:flex items-center gap-2 text-xs text-slate-400">
            <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
            <span className="font-mono text-emerald-400/90 font-semibold">IP and rules for Ayurveda</span>
          </div>

          <div className="flex items-center gap-4">
            {/* Vernacular Language Selector */}
            <div className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-[#101b12] border border-[#1b2d1f] text-xs">
              <Languages className="w-3.5 h-3.5 text-emerald-400" />
              <select
                value={selectedLang}
                onChange={(e) => setSelectedLang(e.target.value)}
                className="bg-transparent text-slate-300 font-medium outline-none cursor-pointer text-xs"
              >
                <option value="en" className="bg-[#0a120c]">English</option>
                <option value="hi" className="bg-[#0a120c]">हिन्दी (Hindi)</option>
                <option value="ta" className="bg-[#0a120c]">தமிழ் (Tamil)</option>
                <option value="te" className="bg-[#0a120c]">తెలుగు (Telugu)</option>
                <option value="mr" className="bg-[#0a120c]">मराठी (Marathi)</option>
                <option value="bn" className="bg-[#0a120c]">বাংলা (Bengali)</option>
              </select>
            </div>
          </div>
        </header>

        {/* Translation Banner */}
        {translating && (
          <div className="bg-emerald-950/40 border-b border-emerald-900/40 py-2 px-8 flex items-center justify-center gap-2 text-xs text-emerald-400 animate-pulse">
            <Loader2 className="w-3.5 h-3.5 animate-spin" />
            <span>Translating with Bhashini...</span>
          </div>
        )}

        {/* Main Stage Content */}
        <main className="flex-1 p-4 lg:p-8 max-w-6xl mx-auto w-full flex flex-col justify-start">
          {/* Both pages stay mounted, so switching does not lose any work. */}
          <div className={page === 'passport' ? '' : 'hidden'}>
            <ProductPassport apiBaseUrl={API_BASE_URL} lang={selectedLang} onInspect={setSelectedChunk} />
          </div>

          <div className={page === 'ask' ? 'contents' : 'hidden'}>
          {/* Centered Hero Stage (Always visible, expands when empty) */}
          <div className={`transition-all duration-300 w-full flex flex-col items-center ${analysisResult ? 'mb-8' : 'my-auto py-12'}`}>
  {/* Header Identity */}
  <div className="text-center space-y-2 mb-6">
    <h1 className="text-3xl font-bold tracking-tight text-white">
      IP-SAKTI Sahayak
    </h1>
    <p className="text-sm text-slate-400 max-w-lg mx-auto">
      Ask about patents, biodiversity approvals, licensing, advertising and export rules for Ayurvedic products. Every point shows its source.
    </p>
  </div>

  {/* Centered Primary Search Bar Console */}
  <div className="w-full max-w-3xl space-y-4">
    <div className="p-2.5 rounded-2xl bg-[#0d1710] border border-[#1a2e20] shadow-2xl focus-within:border-emerald-500/60 transition flex items-center gap-3">
      <Search className="w-5 h-5 text-slate-500 ml-2 shrink-0" />

      <input
        type="text"
        value={inputQuery}
        onChange={(e) => setInputQuery(e.target.value)}
        onKeyDown={(e) => e.key === 'Enter' && executeAnalysis(inputQuery)}
        placeholder={
          isListening
            ? 'Listening. Please speak now.'
            : 'Example: Can I patent my new ashwagandha extract?'
        }
        className="flex-1 min-w-0 bg-transparent py-2 text-sm text-slate-100 placeholder-slate-500 outline-none"
      />

      {/* Speech Input */}
      <button
        type="button"
        onClick={toggleListening}
        title={isListening ? 'Stop Recording' : 'Speak your question'}
        className={`p-2.5 rounded-xl border transition flex items-center justify-center ${
          isListening
            ? 'bg-rose-600 border-rose-500 text-white animate-pulse shadow-lg shadow-rose-950/50'
            : 'bg-[#122016] border-[#1c3323] text-slate-400 hover:text-emerald-400 hover:border-emerald-500/40'
        }`}
      >
        {isListening ? <MicOff className="w-4 h-4" /> : <Mic className="w-4 h-4" />}
      </button>

      {/* Analysis Action */}
      <button
        onClick={() => executeAnalysis(inputQuery)}
        disabled={loading || translating}
        className="px-5 py-2.5 bg-emerald-600 hover:bg-emerald-500 text-white rounded-xl text-xs font-semibold flex items-center gap-2 shadow-lg shadow-emerald-950 transition shrink-0 disabled:opacity-50"
      >
        {loading ? (
          <>
            <Loader2 className="w-3.5 h-3.5 animate-spin" />
            <span>Checking...</span>
          </>
        ) : (
          <>
            <Sparkles className="w-3.5 h-3.5" />
            <span>Ask</span>
          </>
        )}
      </button>
    </div>

    <PrivacyNote />

    {/* In-stream Clarification Stepper */}
    <DiagnosticModal
      isOpen={diagnosticOpen}
      questions={clarifyingQuestions}
      onSubmit={handleDiagnosticSubmit}
      onClose={handleDiagnosticClose}
      lang={selectedLang}
    />

    {/* Jurisdiction Mode Switch + Preset Prompts (Hidden while answering questions) */}
    {!diagnosticOpen && (
      <div className="flex flex-wrap items-center justify-between gap-4 pt-1">
        {/* 2-Way Jurisdiction Switch Component */}
        <JurisdictionSwitch selected={jurisdiction} onChange={setJurisdiction} />

        {/* Quick Demo Scenario Chips */}
        <div className="flex items-center gap-2 text-xs">
          <span className="text-[11px] font-medium text-slate-500">Try:</span>
          <button
            onClick={() => handleScenarioClick('Can I patent an ashwagandha standardized root extract with 5% withanolides?')}
            className="px-2.5 py-1 rounded-lg bg-[#0e1711] hover:bg-[#152319] text-slate-300 border border-[#192b1e] text-[11px] transition"
          >
            Standardised extract
          </button>
          <button
            onClick={() => handleScenarioClick('Can I patent classical Triphala Churna from Sharangadhara Samhita?')}
            className="px-2.5 py-1 rounded-lg bg-[#0e1711] hover:bg-[#152319] text-slate-300 border border-[#192b1e] text-[11px] transition"
          >
            Classical recipe
          </button>
          <button
            onClick={() => handleScenarioClick('Can I advertise that my churna cures diabetes?')}
            className="px-2.5 py-1 rounded-lg bg-[#0e1711] hover:bg-[#152319] text-slate-300 border border-[#192b1e] text-[11px] transition"
          >
            Advertising claim
          </button>
        </div>
      </div>
    )}

    {/* In-stream Agent Reasoning Trace (Hidden during questions, docks inside search container) */}
    {!diagnosticOpen && (
      <AgentReasoningTrace 
        isActive={loading} 
        activeNode={activeNode}
        completedNodes={completedNodes}
        jurisdiction={jurisdiction} 
        pipeline={pipelineData}
      />
    )}
  </div>
</div>

          {errorMessage && (
            <div role="alert" className="w-full max-w-3xl mx-auto mb-6 p-4 rounded-xl bg-rose-500/10 border border-rose-500/40 text-sm text-rose-100">
              {errorMessage}
            </div>
          )}
          {translationNote && (
            <div role="status" className="w-full max-w-3xl mx-auto mb-4 p-3 rounded-lg bg-amber-500/10 border border-amber-500/30 text-sm text-amber-100">
              {translationNote}
            </div>
          )}

          {analysisResult && (
            <AnswerPanel
              result={analysisResult}
              translated={translated}
              onInspect={setSelectedChunk}
              onPrepareSummary={() => setEscalationOpen(true)}
            />
          )}

          {!analysisResult && !loading && (
            <div className="p-4 rounded-xl bg-[#0a120c] border border-[#142318] flex items-center gap-2 text-xs text-slate-300 w-full max-w-3xl mx-auto">
              <FileText className="w-4 h-4 text-emerald-400 shrink-0" />
              <span>For Indian applicants, NBA Form III has been replaced by Form 8. This app uses the new forms.</span>
            </div>
          )}
          </div>
        </main>

        {/* Persistent Legal Disclaimer Footer */}
        <footer className="app-bar py-3 px-6 border-t border-[#142318] bg-[#070d09] text-center text-xs text-slate-400">
          IP-SAKTI Sahayak gives information with sources. It is not legal advice.
        </footer>
      </div>

      {/* Slide-out Statutory Citation Inspector Drawer */}
      <CitationDrawer
        isOpen={!!selectedChunk}
        onClose={() => setSelectedChunk(null)}
        chunk={selectedChunk}
      />

      {/* Facilitator Escalation Modal */}
      <EscalationModal
        isOpen={escalationOpen}
        onClose={() => setEscalationOpen(false)}
        category={analysisResult?.category || 'Not specified'}
        query={askedQuery || inputQuery}
        citations={analysisResult?.citations || []}
        apiBaseUrl={API_BASE_URL}
      />
    </div>
  );
}