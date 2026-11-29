import {
  workflowResponseSchema,
  type WorkflowResponse,
} from "./workflow";

export const API_URL =
  process.env.NEXT_PUBLIC_API_URL ??
  "http://127.0.0.1:8000";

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

    throw new Error(detail);
  }

  return workflowResponseSchema.parse(data);
}
