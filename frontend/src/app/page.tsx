"use client";

import { useEffect, useState } from "react";

import { api, ApiError, type HealthResponse } from "@/lib/api";

type StatusState =
  | { kind: "loading" }
  | { kind: "ok"; health: HealthResponse }
  | { kind: "error"; message: string };

export default function StatusPage() {
  const [state, setState] = useState<StatusState>({ kind: "loading" });

  useEffect(() => {
    let cancelled = false;

    async function load() {
      try {
        const health = await api.getHealth();
        if (!cancelled) {
          setState({ kind: "ok", health });
        }
      } catch (err) {
        if (!cancelled) {
          const message =
            err instanceof ApiError ? err.message : "Unexpected error.";
          setState({ kind: "error", message });
        }
      }
    }

    void load();

    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <main style={mainStyles}>
      <h1 style={titleStyles}>Enterprise Knowledge Agent</h1>
      <section style={cardStyles}>
        <h2 style={headingStyles}>System Status</h2>
        {state.kind === "loading" && <p>Checking backend status…</p>}
        {state.kind === "ok" && (
          <dl style={dlStyles}>
            <StatusRow label="Status" value={state.health.status} />
            <StatusRow label="Application" value={state.health.app_name} />
            <StatusRow label="Environment" value={state.health.environment} />
            <StatusRow label="Version" value={state.health.version} />
          </dl>
        )}
        {state.kind === "error" && (
          <p role="alert" style={errorStyles}>
            Backend unavailable: {state.message}
          </p>
        )}
      </section>
    </main>
  );
}

function StatusRow({ label, value }: { label: string; value: string }) {
  return (
    <div style={rowStyles}>
      <dt style={dtStyles}>{label}</dt>
      <dd style={ddStyles}>{value}</dd>
    </div>
  );
}

const mainStyles = {
  minHeight: "100vh",
  display: "flex",
  flexDirection: "column",
  alignItems: "center",
  justifyContent: "center",
  padding: "2rem",
} as const;

const titleStyles = {
  fontSize: "1.5rem",
  fontWeight: 600,
  marginBottom: "1.5rem",
} as const;

const cardStyles = {
  width: "100%",
  maxWidth: "420px",
  backgroundColor: "#ffffff",
  border: "1px solid #e4e7eb",
  borderRadius: "8px",
  padding: "1.5rem",
  boxShadow: "0 1px 3px rgba(0,0,0,0.06)",
} as const;

const headingStyles = {
  fontSize: "1.125rem",
  fontWeight: 600,
  marginTop: 0,
  marginBottom: "1rem",
} as const;

const dlStyles = {
  margin: 0,
} as const;

const rowStyles = {
  display: "flex",
  justifyContent: "space-between",
  padding: "0.5rem 0",
  borderBottom: "1px solid #f0f2f5",
} as const;

const dtStyles = {
  fontWeight: 500,
  color: "#52606d",
} as const;

const ddStyles = {
  margin: 0,
  fontWeight: 600,
} as const;

const errorStyles = {
  color: "#b00020",
  fontWeight: 500,
} as const;