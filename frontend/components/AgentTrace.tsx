type AgentTraceProps = {
  agents: string[];
  tools: string[];
  sources: string[];
};

export function AgentTrace({
  agents,
  tools,
  sources,
}: AgentTraceProps) {
  return (
    <section className="mt-4 space-y-3 rounded-xl border border-white/10 bg-slate-950/60 p-4">
      <h3 className="text-sm font-semibold text-slate-200">
        Agent-Ausführung
      </h3>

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
