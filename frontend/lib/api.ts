import {
  workflowResponseSchema,
  traceResponseSchema,
  type WorkflowResponse,
} from "./workflow";

export const API_URL = "/ui-api";

export async function getWorkflow(threadId: string): Promise<WorkflowResponse> {
  const response = await fetch(`${API_URL}/workflow/${encodeURIComponent(threadId)}`, {
    cache: "no-store",
  });
  if (!response.ok) throw new Error(`Workflow konnte nicht geladen werden (HTTP ${response.status}).`);
  return workflowResponseSchema.parse(await response.json());
}

export async function getTrace(threadId: string, signal?: AbortSignal) {
  const events = [];
  let cursor = 0;
  for (;;) {
    const response = await fetch(`${API_URL}/workflow/${encodeURIComponent(threadId)}/trace?after=${cursor}`, {
      cache: "no-store", signal,
    });
    if (!response.ok) throw new Error(`Trace konnte nicht geladen werden (HTTP ${response.status}).`);
    const data = traceResponseSchema.parse(await response.json());
    events.push(...data.events);
    if (data.events.length < 1000) return events;
    cursor = data.next_cursor;
  }
}

export async function postWorkflow(
  endpoint: "/workflow/run" | "/workflow/approve",
  payload: unknown
): Promise<WorkflowResponse> {
  const response = await fetch(`${API_URL}${endpoint}`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });

  const data: unknown = await response.json();

  if (!response.ok) {
    let detail = `HTTP ${response.status}`;

    if (
      typeof data === "object" &&
      data !== null &&
      "detail" in data &&
      typeof data.detail === "string"
    ) {
      detail = data.detail;
    }

    if (typeof data === "object" && data !== null && "detail" in data &&
        typeof data.detail === "object" && data.detail !== null && "thread_id" in data.detail) {
      detail = "Workflow fehlgeschlagen. Bitte erneut versuchen.";
    }

    throw new Error(detail);
  }

  return workflowResponseSchema.parse(data);
}
