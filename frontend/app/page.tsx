"use client";
import ReactMarkdown from "react-markdown";


import { useEffect, useState } from "react";
import type { FormEvent } from "react";

type Message = {
  role: "user" | "assistant";
  content: string;
};

type ChatResponse = {
  reply: string;
  mode: string;
};

type ApiStatus = "checking" | "online" | "offline";

const API_URL =
  process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";

const agents = [
  { name: "Analytics Agent", description: "SQL & Charts" },
  { name: "Knowledge Agent", description: "RAG & Policies" },
  { name: "Email Agent", description: "Communication" },
];

export default function Home() {
  const [messages, setMessages] = useState<Message[]>([
    {
      role: "assistant",
      content:
        "Willkommen bei SupportOps AI! Unser Analytics Agent kann bereits PostgreSQL-Daten analysieren. Weitere Agents folgen.",
    },
  ]);

  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [apiStatus, setApiStatus] = useState<ApiStatus>("checking");

  // Prüft beim Laden, ob das Python-Backend erreichbar ist.
  useEffect(() => {
    let active = true;

    fetch(`${API_URL}/health`, { cache: "no-store" })
      .then((response) => {
        if (!response.ok) throw new Error("Health check failed");
        return response.json();
      })
      .then((data) => {
        if (active) {
          setApiStatus(data.status === "ok" ? "online" : "offline");
        }
      })
      .catch(() => {
        if (active) setApiStatus("offline");
      });

    return () => {
      active = false;
    };
  }, []);

  // Sendet eine Chat-Nachricht an FastAPI.
  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    const message = input.trim();
    if (!message || loading) return;

    setMessages((previous) => [
      ...previous,
      { role: "user", content: message },
    ]);

    setInput("");
    setLoading(true);
    setError("");

    try {
      const response = await fetch(`${API_URL}/chat`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ message }),
      });

      if (!response.ok) {
        throw new Error(`HTTP ${response.status}`);
      }

      const data: ChatResponse = await response.json();

      setMessages((previous) => [
        ...previous,
        { role: "assistant", content: data.reply },
      ]);
    } catch {
      setError(
        "Die Nachricht konnte nicht gesendet werden. Prüfe, ob FastAPI läuft."
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      <div className="mx-auto flex min-h-screen max-w-7xl flex-col md:flex-row">

        {/* Sidebar */}
        <aside className="border-b border-white/10 bg-slate-900/70 p-6 md:w-72 md:border-b-0 md:border-r">
          <div className="mb-10">
            <h1 className="text-2xl font-bold tracking-tight">
              SupportOps <span className="text-cyan-400">AI</span>
            </h1>
            <p className="mt-2 text-sm text-slate-400">
              Agentic AI Operations Platform
            </p>
          </div>

          <h2 className="mb-4 text-xs font-semibold uppercase tracking-widest text-slate-500">
            AI Agents
          </h2>

          <div className="space-y-3">
            {agents.map((agent) => (
              <div
                key={agent.name}
                className="rounded-xl border border-white/10 bg-slate-800/50 p-4"
              >
                <div className="flex items-center justify-between gap-2">
                  <p className="text-sm font-semibold">{agent.name}</p>
                  <span className="text-xs text-amber-400">Planned</span>
                </div>
                <p className="mt-1 text-xs text-slate-400">
                  {agent.description}
                </p>
              </div>
            ))}
          </div>

          <div className="mt-10 rounded-xl border border-cyan-500/20 bg-cyan-500/5 p-4">
            <p className="text-sm font-medium text-cyan-300">
              Development Mode
            </p>
            <p className="mt-2 text-xs leading-5 text-slate-400">
              Current milestone: Frontend + FastAPI.
              Gemini integration comes next.
            </p>
          </div>
        </aside>

        {/* Hauptbereich */}
        <main className="flex min-h-[75vh] flex-1 flex-col p-5 md:p-8">

          <header className="mb-6 flex items-center justify-between gap-3 border-b border-white/10 pb-5">
            <div>
              <h2 className="text-xl font-semibold">AI Workspace</h2>
              <p className="mt-1 text-sm text-slate-400">
                Your intelligent operations assistant
              </p>
            </div>

            <div className="flex items-center gap-2 rounded-full border border-white/10 px-3 py-2 text-xs">
              <span
                className={`h-2 w-2 rounded-full ${
                  apiStatus === "online"
                    ? "bg-emerald-400"
                    : apiStatus === "offline"
                      ? "bg-red-400"
                      : "bg-amber-400"
                }`}
              />
              <span>
                API: {apiStatus}
              </span>
            </div>
          </header>

          <div className="flex-1 space-y-5 overflow-y-auto py-4">
            {messages.map((message, index) => (
              <div
                key={index}
                className={`flex ${
                  message.role === "user"
                    ? "justify-end"
                    : "justify-start"
                }`}
              >
                <div
                  className={`max-w-[85%] rounded-2xl p-4 text-sm leading-6 ${
                    message.role === "user"
                      ? "bg-cyan-600 text-white"
                      : "border border-white/10 bg-slate-900 text-slate-200"
                  }`}
                >
                  <p className="mb-1 text-xs font-semibold opacity-70">
                    {message.role === "user" ? "You" : "SupportOps AI"}
                  </p>
                  <ReactMarkdown
  components={{
    p: ({ children }) => (
      <p className="whitespace-pre-wrap">{children}</p>
    ),
    ul: ({ children }) => (
      <ul className="list-disc space-y-1 pl-5">{children}</ul>
    ),
    strong: ({ children }) => (
      <strong className="font-semibold">{children}</strong>
    ),
  }}
>
  {message.content}
</ReactMarkdown>
                </div>
              </div>
            ))}

            {loading && (
              <p className="text-sm text-slate-400">
                Backend verarbeitet die Nachricht ...
              </p>
            )}
          </div>

          {error && (
            <p role="alert" className="mb-3 text-sm text-red-400">
              {error}
            </p>
          )}

          <form
            onSubmit={handleSubmit}
            className="flex gap-3 border-t border-white/10 pt-5"
          >
            <input
              value={input}
              onChange={(event) => setInput(event.target.value)}
              placeholder="Ask SupportOps AI..."
              maxLength={2000}
              aria-label="Chat-Nachricht"
              className="min-w-0 flex-1 rounded-xl border border-white/10 bg-slate-900 px-4 py-3 text-sm outline-none focus:border-cyan-500"
            />

            <button
              type="submit"
              disabled={loading || !input.trim()}
              className="rounded-xl bg-cyan-600 px-5 py-3 text-sm font-semibold text-white transition hover:bg-cyan-500 disabled:cursor-not-allowed disabled:opacity-40"
            >
              Send
            </button>
          </form>

          <p className="mt-3 text-center text-xs text-slate-500">
            M2 · API Demo Mode · AI agents not connected yet
          </p>
        </main>
      </div>
    </div>
  );
}
