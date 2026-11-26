import { Link } from "react-router-dom";
import { motion } from "framer-motion";
import {
  ArrowRight,
  ExternalLink,
  ShieldCheck,
} from "lucide-react";
import {
  appRoutes,
  architectureNodes,
  featureCards,
  lifecycleSteps,
  productProblems,
} from "../data/recoveryProduct";
import { FadeUp, SI, Stagger } from "../components/Animated";

function SectionTitle({
  eyebrow,
  title,
  copy,
}: {
  eyebrow: string;
  title: string;
  copy: string;
}) {
  return (
    <div style={{ maxWidth: 760 }}>
      <div className="eyebrow">{eyebrow}</div>
      <h2 className="section-title">{title}</h2>
      <p className="section-copy">{copy}</p>
    </div>
  );
}

export default function Landing() {
  return (
    <div className="landing-page">
      <section className="hero-shell">
        <FadeUp>
          <div className="hero-badge">
            <ShieldCheck size={12} />
            AI workflow recovery and agent-execution reliability
          </div>
          <div className="hero-copy">
            <h1>Replay failed agent workflows until the system converges.</h1>
            <p className="hero-subtitle">
              Converge follows events from FastAPI into Redis Streams, Go workers, and PostgreSQL claim state.
              The console shows retries, dead-letter replay, worker heartbeats, and convergence checks.
            </p>

            <div className="hero-actions">
              <Link className="btn-amber hero-cta" to="/app">
                Open AI Console
                <ArrowRight size={13} />
              </Link>
              <Link className="btn-outline hero-cta" to="/app/convergence">
                Check Convergence
                <ArrowRight size={13} />
              </Link>
              <a className="hero-link" href="https://github.com/sushildalavi/converge" target="_blank" rel="noreferrer">
                <ExternalLink size={13} />
                GitHub
              </a>
            </div>
          </div>
        </FadeUp>
      </section>

      <section className="section-shell">
        <SectionTitle
          eyebrow="Why it exists"
          title="Operators need proof of recovery, not a dashboard full of green lights."
          copy="Converge is built for the failure modes that matter in distributed systems: partial commits, stuck pending entries, retries that duplicate work, and DLQ items that need a traceable replay path."
        />

        <div className="problem-grid">
          <div className="problem-card">
            <p className="eyebrow">Operational pain points</p>
            <ul className="problem-list">
              {productProblems.map((problem) => (
                <li key={problem}>{problem}</li>
              ))}
            </ul>
          </div>

          <div className="lifecycle-card">
            <div className="lifecycle-head">
              <p className="eyebrow">Event lifecycle</p>
              <p className="lifecycle-title">A clean recovery path from ingest to convergence</p>
            </div>
            <div className="lifecycle-flow">
              {lifecycleSteps.map((step, index) => (
                <motion.div
                  key={step}
                  className="lifecycle-step"
                  initial={{ opacity: 0, y: 10 }}
                  whileInView={{ opacity: 1, y: 0 }}
                  viewport={{ once: true, amount: 0.6 }}
                  transition={{ delay: index * 0.05 }}
                >
                  <span className="lifecycle-index">{String(index + 1).padStart(2, "0")}</span>
                  <span>{step}</span>
                </motion.div>
              ))}
            </div>
          </div>
        </div>
      </section>

      <section className="section-shell">
        <SectionTitle
          eyebrow="How it works"
          title="A recovery engine with a clear lifecycle, explicit checkpoints, and no chatbot detour."
          copy="The app is organised around operator tasks: inspect the worker fleet, check stream backlog, replay dead letters, and verify convergence."
        />

        <Stagger className="feature-grid">
          {featureCards.map((card) => (
            <SI key={card.title}>
              <div className="feature-card">
                <p className="feature-title">{card.title}</p>
                <p className="feature-copy">{card.description}</p>
              </div>
            </SI>
          ))}
        </Stagger>
      </section>

      <section className="section-shell">
        <SectionTitle
          eyebrow="Console preview"
          title="The app surface is split by operational job, not by generic AI features."
          copy="Each route is focused on a single question: what is the worker fleet doing, what is stuck in Redis, what should be replayed, and did the system converge?"
        />

        <div className="route-grid">
          {appRoutes.map((route) => (
            <Link key={route.to} to={route.to} className="route-card">
              <p className="route-label">{route.label}</p>
              <p className="route-copy">{route.description}</p>
              <span className="route-arrow">
                Open
                <ArrowRight size={12} />
              </span>
            </Link>
          ))}
        </div>
      </section>

      <section className="section-shell">
        <SectionTitle
          eyebrow="Architecture"
          title="A clean recovery stack with no unnecessary platform bloat."
          copy="FastAPI orchestrates the control plane, Redis Streams buffers work, Go workers process events, PostgreSQL stores runtime state, and the React console gives operators a readable view of the system."
        />

        <div className="architecture-card">
          <div className="architecture-flow">
            <div className="architecture-node">FastAPI Control Plane</div>
            <div className="architecture-node">Redis Streams</div>
            <div className="architecture-node">Go Workers</div>
            <div className="architecture-node">PostgreSQL</div>
            <div className="architecture-node">React Console</div>
            <div className="architecture-node">Docker Compose</div>
          </div>
          <div className="architecture-links">
            {architectureNodes.map((node) => (
              <span key={node}>{node}</span>
            ))}
          </div>
        </div>
      </section>

      <footer className="landing-footer">
        <div>
          <p className="footer-title">Converge</p>
          <p className="footer-copy">Recovery Intelligence & Crash-Safe Replay Platform</p>
        </div>
        <div className="footer-links">
          <Link to="/app">AI Console</Link>
          <Link to="/app/convergence">Convergence</Link>
          <a href="https://github.com/sushildalavi/converge" target="_blank" rel="noreferrer">GitHub</a>
        </div>
      </footer>
    </div>
  );
}
