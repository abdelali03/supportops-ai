"use client";

import ReactMarkdown from "react-markdown";

import type { EmailDraft } from "../lib/workflow";

type EmailApprovalProps = {
  draft: EmailDraft;
  busy: boolean;
  onDecision: (approved: boolean) => void;
};

export function EmailApproval({
  draft,
  busy,
  onDecision,
}: EmailApprovalProps) {
  return (
    <section className="mt-4 rounded-xl border border-amber-500/30 bg-amber-500/5 p-4">
      <h3 className="font-semibold text-amber-200">
        E-Mail-Entwurf – Freigabe erforderlich
      </h3>

      <div className="mt-4 space-y-3 text-sm">
        <p>
          <span className="text-slate-400">Empfänger: </span>
          {draft.to ?? "Noch nicht festgelegt"}
        </p>

        <p>
          <span className="text-slate-400">Betreff: </span>
          <strong>{draft.subject}</strong>
        </p>

        <div className="rounded-lg bg-slate-950 p-4 leading-7 text-slate-200 [&_p]:mb-2 [&_ul]:list-disc [&_ul]:pl-5">
          <ReactMarkdown>{draft.body}</ReactMarkdown>
        </div>
      </div>

      <p className="mt-3 text-xs text-amber-200/80">
        Eine Freigabe bestätigt nur den Entwurf.
        Es wird keine E-Mail versendet.
      </p>

      <div className="mt-4 flex flex-wrap gap-3">
        <button
          type="button"
          disabled={busy}
          onClick={() => onDecision(true)}
          className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-500 disabled:opacity-50"
        >
          {busy ? "Verarbeite..." : "Entwurf freigeben"}
        </button>

        <button
          type="button"
          disabled={busy}
          onClick={() => onDecision(false)}
          className="rounded-lg border border-red-500/40 px-4 py-2 text-sm font-semibold text-red-300 hover:bg-red-500/10 disabled:opacity-50"
        >
          Ablehnen
        </button>
      </div>
    </section>
  );
}
