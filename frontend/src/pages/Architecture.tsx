import { FadeUp, SI, Stagger } from "../components/Animated";

const nodes = [
  "FastAPI control plane",
  "Transactional outbox",
  "Redis Streams",
  "Go replay workers",
  "PostgreSQL claim locking",
  "Trace and eval tables",
  "Optional OpenAI / Gemini judge",
  "React dashboard",
];

const lifecycle = [
  "Ingest agent step or generic workflow event through FastAPI",
  "Persist event + outbox row in PostgreSQL in one transaction",
  "Publish to Redis Streams or recover unpublished outbox rows",
  "Claim work in Go workers with database-before-ack ordering",
  "Store trace, eval, and comparison records in PostgreSQL",
  "Compare original and replayed traces with deterministic checks",
  "Render confidence, DLQ, and convergence state in the dashboard",
];

export default function Architecture() {
  return (
    <div className="page-stack">
      <FadeUp>
        <div className="page-toolbar">
          <div>
            <div className="eyebrow">System Architecture</div>
            <h2 className="page-heading">AI workflow recovery platform</h2>
            <p className="page-copy">
              The stack is organized around trace recovery, replay confidence, and convergence checks.
            </p>
          </div>
        </div>
      </FadeUp>

      <div className="panel">
        <div className="panel-head">
          <div>
            <p className="panel-title">Component map</p>
            <p className="panel-copy">Core components behind replay and evaluation.</p>
          </div>
        </div>
        <div className="architecture-grid">
          {nodes.map((node, index) => (
            <div key={node} className="architecture-node">
              <span className="architecture-index">{String(index + 1).padStart(2, "0")}</span>
              <p>{node}</p>
            </div>
          ))}
        </div>
      </div>

      <div className="two-column-grid">
        <div className="panel">
          <div className="panel-head">
            <div>
              <p className="panel-title">Replay lifecycle</p>
            </div>
          </div>
          <Stagger className="stack-list">
            {lifecycle.map((item) => (
              <SI key={item}>
                <div className="note-row">{item}</div>
              </SI>
            ))}
          </Stagger>
        </div>
        <div className="panel">
          <div className="panel-head">
            <div>
              <p className="panel-title">Truth boundaries</p>
            </div>
          </div>
          <div className="stack-list">
            <div className="note-row">Worker processing is simulated, including failures, so the recovery paths can be exercised locally.</div>
            <div className="note-row">External judges are optional; without API keys a deterministic fake judge is used.</div>
            <div className="note-row">Unpublished outbox rows can be republished with POST /api/events/outbox/recover.</div>
          </div>
        </div>
      </div>
    </div>
  );
}
