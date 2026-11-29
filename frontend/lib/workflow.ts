import { z } from "zod";

export const chartDataSchema = z.object({
  title: z.string(),
  days: z.number().int().positive(),
  total: z.number().int().nonnegative(),
  points: z.array(
    z.object({
      label: z.string(),
      value: z.number().int().nonnegative(),
    })
  ),
});

export const emailDraftSchema = z.object({
  subject: z.string(),
  body: z.string(),
  to: z.string().nullable(),
});

export const workflowResponseSchema = z.object({
  thread_id: z.string(),
  status: z.enum([
    "completed",
    "pending_approval",
    "approved",
    "rejected",
  ]),
  reply: z.string(),
  agents_used: z.array(z.string()),
  tools_used: z.array(z.string()),
  sources: z.array(z.string()),
  chart: chartDataSchema.nullable(),
  email_draft: emailDraftSchema.nullable(),
});

export type ChartData = z.infer<typeof chartDataSchema>;
export type EmailDraft = z.infer<typeof emailDraftSchema>;
export type WorkflowResponse = z.infer<
  typeof workflowResponseSchema
>;
