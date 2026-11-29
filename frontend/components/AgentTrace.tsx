"use client";

import { useEffect, useState } from "react";
import { getTrace } from "../lib/api";
import type { TraceEvent } from "../lib/workflow";

type AgentTraceProps = {
  threadId: string;
  status: string;
  agents: string[];
  tools: string[];
  sources: string[];
};

export function AgentTrace({
  threadId,
  status,
  agents,
  tools,
  sources,
}: AgentTraceProps) {
  const [events, setEvents] = useState<TraceEvent[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [refresh, setRefresh] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    getTrace(threadId, controller.signal)
      .then((data) => { setEvents(data); setError(""); })
      .catch((caught) => {
        if (!controller.signal.aborted) setError(caught instanceof Error ? caught.message : "Trace nicht verfügbar");
      })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [threadId, status, refresh]);

  const duration = events.filter((event) => ["workflow_interrupted", "workflow_completed", "workflow_failed"].includes(event.event_type))
    .reduce((total, event) => total + (event.duration_ms ?? 0), 0);
  const tokens = events.reduce((total, event) => total + Number(event.metadata.input_tokens ?? 0) + Number(event.metadata.output_tokens ?? 0), 0);

  return (
    <section className="mt-4 space-y-3 rounded-xl border border-white/10 bg-slate-950/60 p-4">
      <h3 className="text-sm font-semibold text-slate-200">
        Agent-Ausführung
      </h3>

      <details open className="text-xs text-slate-300" data-testid="workflow-trace">
        <summary className="cursor-pointer font-semibold">Ausführungstrace · {status}</summary>
        <p className="mt-2 break-all text-slate-400">Thread: {threadId}</p>
        <p className="mt-2">Aktive Gesamtdauer: {(duration / 1000).toFixed(2)} s · Retries: {events.filter((event) => event.event_type === "retry_scheduled").length}
          {tokens > 0 ? ` · Tokens: ${tokens}` : " · Tokenverbrauch nicht verfügbar"}</p>
        {loading && <p role="status" className="mt-3">Trace wird geladen...</p>}
        {error && <p role="alert" className="mt-3 text-red-300">{error}</p>}
        {!loading && !error && events.length === 0 && <p className="mt-3">Noch keine Trace-Ereignisse.</p>}
        <ol className="mt-3 space-y-2 border-l border-cyan-500/30 pl-4" aria-label="Workflow-Ereignisse">
          {events.map((event) => (
            <li key={event.event_id} className={event.status === "failed" ? "text-red-300" : "text-slate-300"}>
              <span className="text-slate-500">{new Date(event.timestamp).toLocaleTimeString("de-DE")} · </span>
              <strong>{event.event_type}</strong>
              {event.agent && ` · ${event.agent}`}{event.tool && ` · ${event.tool}`}
              {event.duration_ms !== null && ` · ${event.duration_ms.toFixed(0)} ms`}
              {event.metadata.next_agent && ` → ${event.metadata.next_agent}`}
              {event.metadata.attempt && ` · Versuch ${event.metadata.attempt}`}
              {event.metadata.error_type && ` · ${event.metadata.error_type}`}
              {typeof event.metadata.approved === "boolean" && (event.metadata.approved ? " · freigegeben" : " · abgelehnt")}
              {event.metadata.input_tokens !== undefined && ` · Input ${event.metadata.input_tokens} / Output ${event.metadata.output_tokens ?? "?"} Tokens`}
            </li>
          ))}
        </ol>
        <button type="button" onClick={() => { setLoading(true); setRefresh((value) => value + 1); }} className="mt-3 text-cyan-300 underline">Trace aktualisieren</button>
      </details>

      <div>
        <p className="mb-2 text-xs text-slate-400">
          Ausgeführte Agents
        </p>

        <div className="flex flex-wrap gap-2">
          {agents.map((agent, index) => (
            <span
              key={`${agent}-${index}`}
              className="rounded-full bg-cyan-500/10 px-3 py-1 text-xs text-cyan-300"
            >
              {agent}
            </span>
          ))}
        </div>
      </div>

      <div>
        <p className="mb-2 text-xs text-slate-400">
          Verwendete Tools
        </p>

        <div className="flex flex-wrap gap-2">
          {tools.length === 0 && (
            <span className="text-xs text-slate-500">
              Keine Tools aufgerufen
            </span>
          )}

          {tools.map((tool, index) => (
            <code
              key={`${tool}-${index}`}
              className="rounded bg-slate-800 px-2 py-1 text-xs text-emerald-300"
            >
              {tool}
            </code>
          ))}
        </div>
      </div>

      {sources.length > 0 && (
        <div>
          <p className="mb-2 text-xs text-slate-400">
            Abgerufene Quellen
          </p>

          {sources.map((source) => (
            <p
              key={source}
              className="break-all text-xs text-violet-300"
            >
              {source}
            </p>
          ))}
        </div>
      )}
    </section>
  );
}
