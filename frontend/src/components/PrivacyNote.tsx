import React from 'react';
import { Lock } from 'lucide-react';

/** Keep this in step with what the backend really does (backend/app/rag/verifier.py and services/). */
export const PrivacyNote: React.FC = () => (
  <details className="text-xs text-slate-400 px-1">
    <summary className="cursor-pointer hover:text-slate-200">
      <Lock className="inline w-3.5 h-3.5 mr-1.5 text-emerald-400" aria-hidden="true" />
      Please do not type secret formulas or personal details. <span className="underline">How your question is used</span>
    </summary>
    <ul className="mt-2 ml-5 list-disc space-y-1 leading-relaxed text-slate-300">
      <li>Your question goes to our server, hosted by Render. This app does not save it.</li>
      <li>Before the search, the server tries to hide emails, phone numbers, Aadhaar and PAN numbers, and percentages. It can miss some, and it does not hide names.</li>
      <li>The question is then sent to Cloudflare, which helps find the matching law, and to Groq, whose AI models write and check the answer.</li>
      <li>If you choose another language, the answer is sent to Bhashini for translation.</li>
      <li>If you use the microphone, your browser may send your voice to its own speech service.</li>
    </ul>
  </details>
);
