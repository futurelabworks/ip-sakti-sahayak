import React, { useState, useEffect } from 'react';
import {
  CheckCircle2,
  Loader2,
  ChevronDown,
  ChevronUp,
  Bot,
  Scale,
  ShieldCheck,
  FileCheck2,
  Globe2,
  Sparkles,
  MinusCircle,
  Terminal,
} from 'lucide-react';

export interface StepStatus {
  id: string;
  agent: string;
  action: string;
  icon: React.ReactNode;
  isSubAgent?: boolean;
}

export interface PipelineData {
  target_agents?: string[];
  reasoning_trace?: string[];
  classification?: {
    category?: string;
    is_definitive?: boolean;
  };
  routing?: {
    selected_track?: string;
    target_filter?: string;
  };
}

interface AgentReasoningTraceProps {
  isActive?: boolean;
  activeNode?: string | null;
  completedNodes?: string[];
  jurisdiction?: 'IN' | 'INT' | 'DUAL';
  targetAgents?: string[];
  pipeline?: PipelineData;
}

export const AgentReasoningTrace: React.FC<AgentReasoningTraceProps> = ({
  isActive = false,
  activeNode = null,
  completedNodes = [],
  jurisdiction = 'IN',
  targetAgents: propTargetAgents,
  pipeline,
}) => {
  const [isOpen, setIsOpen] = useState(false);
  const [showTraceLogs, setShowTraceLogs] = useState(false);

  // Open while running, closed once the answer is shown
  useEffect(() => {
    setIsOpen(isActive);
  }, [isActive]);

  // Merge target agents from direct props or pipeline payload
  const effectiveTargetAgents =
    propTargetAgents || pipeline?.target_agents || [];

  const reasoningTraces = pipeline?.reasoning_trace || [];

  const productType = pipeline?.classification?.is_definitive ? pipeline.classification.category : null;
  const steps: StepStatus[] = [
    {
      id: 'scope',
      agent: 'Scope check',
      action: 'Checks that the question is about Ayurveda IP or rules, and hides personal data',
      icon: <ShieldCheck className="w-3.5 h-3.5 text-emerald-400" />,
    },
    {
      id: 'classify',
      agent: 'Product type',
      action: productType ? `Product type: ${productType}` : 'Finds the product type when the answer depends on it',
      icon: <Bot className="w-3.5 h-3.5 text-emerald-400" />,
    },
    {
      id: 'route',
      agent: 'Jurisdiction',
      action: `Rules used: ${pipeline?.routing?.selected_track || (jurisdiction === 'INT' ? 'International' : 'India')}`,
      icon: <Scale className="w-3.5 h-3.5 text-emerald-400" />,
    },
    {
      id: 'ip_agent',
      agent: 'Patent agent',
      action: 'Checks patent exclusions and eligibility',
      icon: <FileCheck2 className="w-3.5 h-3.5 text-emerald-400" />,
      isSubAgent: true,
    },
    {
      id: 'abs_agent',
      agent: 'Biodiversity agent',
      action: 'Checks NBA forms, State Board notice and benefit sharing',
      icon: <FileCheck2 className="w-3.5 h-3.5 text-emerald-400" />,
      isSubAgent: true,
    },
    {
      id: 'regulatory_agent',
      agent: 'Licensing and advertising agent',
      action: 'Checks licence route and disease claims',
      icon: <FileCheck2 className="w-3.5 h-3.5 text-emerald-400" />,
      isSubAgent: true,
    },
    {
      id: 'export_agent',
      agent: 'International agent',
      action: 'Checks WIPO, TRIPS, Nagoya and US rules',
      icon: <Globe2 className="w-3.5 h-3.5 text-emerald-400" />,
      isSubAgent: true,
    },
    {
      id: 'synthesis',
      agent: 'Answer and sources',
      action: 'Writes the answer, then checks each point against the words of the law',
      icon: <Sparkles className="w-3.5 h-3.5 text-emerald-400" />,
    },
  ];

  const isNodeComplete = (nodeId: string) => completedNodes.includes(nodeId);
  const isNodeActive = (nodeId: string) => activeNode === nodeId;

  // If component has no data and isn't active, don't show
  if (!activeNode && completedNodes.length === 0 && !pipeline) return null;

  // Active steps count excluding explicitly bypassed agents
  const relevantSteps = steps.filter(
    (s) => !s.isSubAgent || effectiveTargetAgents.includes(s.id)
  );
  const completedCount = relevantSteps.filter((s) => isNodeComplete(s.id)).length;
  
  return (
    <div className="w-full max-w-3xl mx-auto my-3 animate-in fade-in duration-200">
      {/* 1. Sleek Expandable Trigger Bar */}
      <button
        type="button"
        onClick={() => setIsOpen(!isOpen)}
        className="w-full flex items-center justify-between px-3.5 py-2.5 rounded-xl bg-[#0c160f] hover:bg-[#101e15] border border-[#182c1e] text-xs transition shadow-sm"
      >
        <div className="flex items-center gap-2">
          {isActive ? (
            <Loader2 className="w-3.5 h-3.5 text-emerald-400 animate-spin" />
          ) : (
            <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
          )}
          <span className="text-slate-300 font-medium">
            {isActive
              ? 'Checking...'
              : 'How this answer was made'}
          </span>
          <span className="text-slate-500">
            {isOpen ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
          </span>
        </div>

        <div className="flex items-center gap-2">
          <span className="text-[10px] px-2 py-0.5 rounded-full bg-emerald-500/10 text-emerald-400 font-mono border border-emerald-500/20">
            {effectiveTargetAgents.length} specialist{effectiveTargetAgents.length === 1 ? '' : 's'}
          </span>
          <span className="text-[11px] font-mono text-emerald-400/90 font-semibold">
            {completedCount} of {relevantSteps.length} steps
          </span>
        </div>
      </button>

      {/* 2. Collapsible Reasoning Tray */}
      {isOpen && (
        <div className="mt-2 p-3.5 rounded-xl bg-[#09110c] border border-[#16271a] space-y-2">
          {steps.map((step) => {
            const isSub = step.isSubAgent;
            const isTargeted = !isSub || effectiveTargetAgents.includes(step.id);
            const isBypassed = isSub && !isTargeted;
            const isDone = isNodeComplete(step.id);
            const isCurrent = isActive && isNodeActive(step.id);

            return (
              <div
                key={step.id}
                className={`flex items-start justify-between p-2 rounded-lg text-xs transition ${
                  isBypassed
                    ? 'opacity-35 bg-black/20 text-slate-500'
                    : isCurrent
                    ? 'bg-[#102216] border border-emerald-500/30 text-slate-100'
                    : isDone
                    ? 'text-slate-300 bg-slate-950/40'
                    : 'opacity-50 text-slate-500'
                }`}
              >
                <div className="flex items-center gap-2.5">
                  <div className="mt-0.5">
                    {isDone && <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />}
                    {isCurrent && <Loader2 className="w-3.5 h-3.5 text-amber-400 animate-spin" />}
                    {isBypassed && <MinusCircle className="w-3.5 h-3.5 text-slate-600" />}
                    {!isDone && !isCurrent && !isBypassed && (
                      <div className="w-3.5 h-3.5 rounded-full border border-slate-700" />
                    )}
                  </div>

                  <div>
                    <div className="flex items-center gap-1.5 font-semibold text-slate-200">
                      {step.icon}
                      <span className={isBypassed ? 'line-through text-slate-500' : ''}>
                        {step.agent}
                      </span>
                    </div>
                    <div className="text-xs text-slate-400 mt-0.5">
                      {isBypassed
                        ? 'Not needed for this question'
                        : step.action}
                    </div>
                  </div>
                </div>

                <span className="text-[10px] font-mono shrink-0 ml-2">
                  {isBypassed && <span className="text-slate-600 font-semibold">SKIPPED</span>}
                  {!isBypassed && isDone && <span className="text-emerald-500 font-bold">DONE</span>}
                  {!isBypassed && isCurrent && (
                    <span className="text-amber-400 font-bold animate-pulse">RUNNING</span>
                  )}
                  {!isBypassed && !isDone && !isCurrent && (
                    <span className="text-slate-600">NOT RUN</span>
                  )}
                </span>
              </div>
            );
          })}

          {/* 3. Optional Reasoning Trace Log Terminal Drawer */}
          {reasoningTraces.length > 0 && (
            <div className="mt-3 pt-2.5 border-t border-[#16271a]">
              <button
                type="button"
                onClick={() => setShowTraceLogs(!showTraceLogs)}
                className="w-full flex items-center justify-between text-[11px] font-mono text-slate-400 hover:text-slate-200 transition py-1"
              >
                <div className="flex items-center gap-1.5">
                  <Terminal className="w-3 h-3 text-emerald-400" />
                  <span>Step log ({reasoningTraces.length} steps)</span>
                </div>
                <span>{showTraceLogs ? 'Hide' : 'Inspect'}</span>
              </button>

              {showTraceLogs && (
                <div className="mt-2 p-2.5 rounded-lg bg-black/60 border border-slate-800/80 font-mono text-[11px] space-y-1 text-slate-300 max-h-40 overflow-y-auto">
                  {reasoningTraces.map((trace, idx) => (
                    <div key={idx} className="flex items-start gap-1.5">
                      <span className="text-emerald-500 select-none">›</span>
                      <span>{trace}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
};