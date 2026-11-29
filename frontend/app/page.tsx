"use client";

import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import ReactMarkdown from "react-markdown";

import { AgentTrace } from "../components/AgentTrace";
import { EmailApproval } from "../components/EmailApproval";
import { ReturnsChart } from "../components/ReturnsChart";
import { API_URL, getWorkflow, postWorkflow, setApiToken } from "../lib/api";
import type { WorkflowResponse } from "../lib/workflow";


type ChatEntry = {
  id: string;
  role: "user" | "assistant";
  content: string;
  workflow?: WorkflowResponse;
};

type ApiStatus = "checking" | "online" | "offline";


const INITIAL_MESSAGES: ChatEntry[] = [
  {
    id: "welcome",
    role: "assistant",
    content:
      "Willkommen bei **SupportOps AI**! Ich kann " +
      "Geschäftsdaten analysieren, Richtlinien durchsuchen " +
      "und E-Mail-Berichte zur Freigabe vorbereiten.",
  },
];


function getStatusLabel(status: WorkflowResponse["status"]) {
  switch (status) {
    case "pending_approval":
      return "Freigabe erforderlich";
    case "approved":
      return "Entwurf freigegeben";
    case "rejected":
      return "Entwurf abgelehnt";
    case "failed":
      return "Fehlgeschlagen";
    case "unsupported":
      return "Nicht unterstützt";
    case "running":
      return "In Bearbeitung";
    default:
      return "Abgeschlossen";
  }
}


export default function Home() {
  const [token, setToken] = useState("");
  const [restoreId, setRestoreId] = useState("");
  const [messages, setMessages] = useState<ChatEntry[]>(
    INITIAL_MESSAGES
  );

  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [approvingId, setApprovingId] = useState<string | null>(
    null
  );
  const [error, setError] = useState("");
  const [apiStatus, setApiStatus] = useState<ApiStatus>(
    "checking"
  );


  useEffect(() => {
    let active = true;

    fetch(`${API_URL}/ready`, { cache: "no-store" })
      .then((response) => {
        if (!response.ok) {
          throw new Error("Health check failed");
        }
        return response.json();
      })
      .then((data) => {
        if (active) {
          setApiStatus(data.status === "ready" ? "online" : "offline");
        }
      })
      .catch(() => {
        if (active) {
          setApiStatus("offline");
        }
      });

    return () => {
      active = false;
    };
  }, []);

  async function restoreWorkflow() {
    if (loading || !restoreId.trim()) return;
    setLoading(true);
    setError("");
    try {
      const workflow = await getWorkflow(restoreId.trim());
      setMessages((previous) => [...previous, { id: crypto.randomUUID(), role: "assistant", content: workflow.reply || "Workflow wiederhergestellt.", workflow }]);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Workflow nicht verfügbar");
    } finally {
      setLoading(false);
    }
  }


  async function handleSubmit(
    event: FormEvent<HTMLFormElement>
  ) {
    event.preventDefault();

    const question = input.trim();

    if (!question || loading) {
      return;
    }

    const userMessage: ChatEntry = {
      id: crypto.randomUUID(),
      role: "user",
      content: question,
    };

    setMessages((previous) => [
      ...previous,
      userMessage,
    ]);

    setInput("");
    setError("");
    setLoading(true);

    try {
      const result = await postWorkflow(
        "/workflow/run",
        { message: question }
      );

      const assistantMessage: ChatEntry = {
        id: crypto.randomUUID(),
        role: "assistant",
        content:
          result.reply ||
          (
            result.status === "pending_approval"
              ? "Der Workflow wartet auf deine Freigabe."
              : "Der Workflow wurde abgeschlossen."
          ),
        workflow: result,
      };

      setMessages((previous) => [
        ...previous,
        assistantMessage,
      ]);

    } catch (caught) {
      setError(
        caught instanceof Error
          ? caught.message
          : "Der Workflow konnte nicht ausgeführt werden."
      );
    } finally {
      setLoading(false);
    }
  }


  async function handleApproval(
    messageId: string,
    threadId: string,
    approved: boolean
  ) {
    if (approvingId !== null) {
      return;
    }

    setApprovingId(messageId);
    setError("");

    try {
      const updated = await postWorkflow(
        "/workflow/approve",
        {
          thread_id: threadId,
          approved,
        }
      );

      setMessages((previous) =>
        previous.map((entry) =>
          entry.id === messageId
            ? {
                ...entry,
                content: updated.reply || entry.content,
                workflow: updated,
              }
            : entry
        )
      );

    } catch (caught) {
      setError(
        caught instanceof Error
          ? caught.message
          : "Die Freigabe konnte nicht verarbeitet werden."
      );
    } finally {
      setApprovingId(null);
    }
  }


  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      <div className="mx-auto flex min-h-screen max-w-7xl flex-col lg:flex-row">

        <aside className="border-b border-white/10 bg-slate-900/70 p-6 lg:w-72 lg:border-b-0 lg:border-r">
          <div className="mb-8">
            <h1 className="text-2xl font-bold tracking-tight">
              SupportOps <span className="text-cyan-400">AI</span>
            </h1>
            <p className="mt-2 text-sm text-slate-400">
              Agentic AI Operations Platform
            </p>
          </div>

          <h2 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-500">
            Spezialagenten
          </h2>

          <div className="mb-6 space-y-3">
            <label className="block text-xs text-slate-400" htmlFor="api-token">API-Zugangstoken</label>
            <input id="api-token" type="password" autoComplete="off" value={token}
              onChange={(event) => { setToken(event.target.value); setApiToken(event.target.value); }}
              className="w-full rounded border border-white/10 bg-slate-950 p-2 text-sm" />
            <p className="text-xs text-slate-500">Nur für diese Sitzung gespeichert.</p>
            <label className="block text-xs text-slate-400" htmlFor="restore-thread">Workflow-ID wiederherstellen</label>
            <input id="restore-thread" value={restoreId} onChange={(event) => setRestoreId(event.target.value)}
              className="w-full rounded border border-white/10 bg-slate-950 p-2 text-sm" />
            <button type="button" disabled={loading || !token.trim() || !restoreId.trim()} onClick={() => void restoreWorkflow()}
              className="text-sm text-cyan-300 disabled:opacity-50">Workflow laden</button>
          </div>

          <div className="space-y-3">
            {[
              {
                name: "Analytics Agent",
                detail: "SQL · Geschäftsdaten · Charts",
              },
              {
                name: "Knowledge Agent",
                detail: "RAG · pgvector · Richtlinien",
              },
              {
                name: "Email Agent",
                detail: "Berichte · Human Approval",
              },
            ].map((agent) => (
              <div
                key={agent.name}
                className="rounded-xl border border-white/10 bg-slate-800/50 p-4"
              >
                <p className="text-sm font-semibold">
                  {agent.name}
                </p>
                <p className="mt-1 text-xs text-slate-400">
                  {agent.detail}
                </p>
              </div>
            ))}
          </div>

          <div className="mt-8 rounded-xl border border-cyan-500/20 bg-cyan-500/5 p-4">
            <p className="text-xs text-slate-400">
              Backend-Status
            </p>

            <div className="mt-2 flex items-center gap-2">
              <span
                className={
                  "h-2.5 w-2.5 rounded-full " +
                  (
                    apiStatus === "online"
                      ? "bg-emerald-400"
                      : apiStatus === "checking"
                        ? "bg-amber-400"
                        : "bg-red-400"
                  )
                }
              />

              <span className="text-sm font-medium">
                {apiStatus === "online"
                  ? "FastAPI verbunden"
                  : apiStatus === "checking"
                    ? "Prüfe Verbindung..."
                    : "Backend offline"}
              </span>
            </div>
          </div>
        </aside>

        <main className="flex min-h-[80vh] min-w-0 flex-1 flex-col p-5 lg:p-8">

          <header className="mb-6 border-b border-white/10 pb-5">
            <h2 className="text-xl font-bold">
              Multi-Agent Workspace
            </h2>
            <p className="mt-1 text-sm text-slate-400">
              LangGraph Supervisor · Gemini · PostgreSQL
            </p>
          </header>

          <section className="flex-1 space-y-5 overflow-y-auto pb-8">
            {messages.map((entry) => {
              const workflow = entry.workflow;

              return (
                <article
                  key={entry.id}
                  className={
                    "flex " +
                    (
                      entry.role === "user"
                        ? "justify-end"
                        : "justify-start"
                    )
                  }
                >
                  <div
                    className={
                      "w-full max-w-3xl rounded-2xl p-4 " +
                      (
                        entry.role === "user"
                          ? "max-w-[85%] bg-cyan-700/40"
                          : "border border-white/10 bg-slate-900"
                      )
                    }
                  >
                    <p className="mb-3 text-xs font-semibold uppercase tracking-wide text-slate-400">
                      {entry.role === "user"
                        ? "Du"
                        : "SupportOps AI"}
                    </p>

                    <div className="whitespace-pre-wrap text-sm leading-7 text-slate-200 [&_p]:mb-2 [&_ul]:list-disc [&_ul]:pl-5 [&_ol]:list-decimal [&_ol]:pl-5">
                      <ReactMarkdown>
                        {entry.content}
                      </ReactMarkdown>
                    </div>

                    {workflow && (
                      <>
                        <p className="mt-4 text-xs text-slate-400">
                          Workflow: {getStatusLabel(workflow.status)}
                        </p>

                        {workflow.chart && (
                          <ReturnsChart chart={workflow.chart} />
                        )}

                        <AgentTrace
                          threadId={workflow.thread_id}
                          status={workflow.status}
                          agents={workflow.agents_used}
                          tools={workflow.tools_used}
                          sources={workflow.sources}
                        />

                        {workflow.status === "pending_approval" &&
                          workflow.email_draft && (
                            <EmailApproval
                              draft={workflow.email_draft}
                              busy={approvingId === entry.id}
                              onDecision={(approved) => {
                                void handleApproval(
                                  entry.id,
                                  workflow.thread_id,
                                  approved
                                );
                              }}
                            />
                          )}

                        {workflow.status === "approved" && (
                          <p className="mt-4 rounded-lg bg-emerald-500/10 p-3 text-sm text-emerald-300">
                            Entwurf freigegeben. Keine E-Mail versendet.
                          </p>
                        )}

                        {workflow.status === "rejected" && (
                          <p className="mt-4 rounded-lg bg-red-500/10 p-3 text-sm text-red-300">
                            E-Mail-Entwurf abgelehnt.
                          </p>
                        )}
                      </>
                    )}
                  </div>
                </article>
              );
            })}

            {loading && (
              <p className="text-sm text-cyan-300">
                Supervisor und Agents arbeiten...
              </p>
            )}
          </section>

          {error && (
            <div
              role="alert"
              className="mb-4 rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-sm text-red-200"
            >
              {error}
            </div>
          )}

          <form
            onSubmit={handleSubmit}
            className="rounded-xl border border-white/10 bg-slate-900 p-4"
          >
            <label
              htmlFor="question"
              className="mb-2 block text-sm font-medium text-slate-300"
            >
              Neue Anfrage
            </label>

            <textarea
              id="question"
              value={input}
              onChange={(event) => setInput(event.target.value)}
              placeholder="Analysiere die Rückgaben der letzten 30 Tage, prüfe die Richtlinien und erstelle einen E-Mail-Bericht..."
              rows={3}
              maxLength={2000}
              className="w-full resize-none rounded-lg border border-white/10 bg-slate-950 p-3 text-sm text-white outline-none focus:border-cyan-400"
            />

            <div className="mt-3 flex justify-end">
              <button
                type="submit"
                disabled={loading || !token.trim() || input.trim().length < 3}
                className="rounded-lg bg-cyan-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-cyan-500 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {loading ? "Verarbeite..." : "Workflow starten"}
              </button>
            </div>
          </form>
        </main>
      </div>
    </div>
  );
}
