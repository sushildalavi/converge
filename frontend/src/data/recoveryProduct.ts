export const lifecycleSteps = [
  "FastAPI ingest",
  "Redis Streams",
  "Go worker",
  "PostgreSQL claim",
  "Trace storage",
  "Process",
  "Ack",
  "Retry / DLQ",
  "Trace compare",
  "AI eval",
  "Replay",
  "Dashboard",
  "Convergence check",
];

export const productProblems = [
  "Async jobs fail mid-processing and need a deterministic replay path.",
  "Retries can create duplicates if the worker dies between claim and ack.",
  "Pending entries in Redis Streams can stall forever without operator visibility.",
  "Dead letters need a safe replay flow and proof that the system converged.",
  "Operators need evidence, not guesses, before resuming traffic.",
];

export const featureCards = [
  {
    title: "AI trace replay",
    description: "Requeue failed agent steps without pretending the original output already converged.",
  },
  {
    title: "Transactional outbox",
    description: "Persist the event and publish intent first, then recover unpublished work if Redis fails.",
  },
  {
    title: "Retry stream handling",
    description: "Track pending entries and delayed retries so operators can see what is stuck.",
  },
  {
    title: "DLQ replay",
    description: "Recover poison messages with a traceable operator action instead of ad hoc scripts.",
  },
  {
    title: "Worker heartbeat",
    description: "Surface stale workers before they turn into invisible recovery gaps.",
  },
  {
    title: "Convergence verification",
    description: "Make the final recovery state explicit: converged, degraded, failed, or insufficient evidence.",
  },
];

export const architectureNodes = [
  "FastAPI control plane",
  "Redis Streams",
  "Go workers",
  "PostgreSQL",
  "Optional OpenAI / Gemini judge",
  "React console",
];

export const appRoutes = [
  { to: "/app", label: "AI Console", description: "Live metrics and recovery summary" },
  { to: "/app/workers", label: "Worker Health", description: "Heartbeats and stale workers" },
  { to: "/app/streams", label: "Stream Backlog", description: "Pending entries and retry state" },
  { to: "/app/replay", label: "Replay / DLQ", description: "Dead letters and replay actions" },
  { to: "/app/convergence", label: "Convergence", description: "Proof that the system drained" },
  { to: "/app/ai-runs", label: "Agent Runs", description: "Trace replay and confidence" },
  { to: "/app/ai-evals", label: "AI Evals", description: "Deterministic and judge-backed evals" },
];
