"use client";

import type { AnswerSource, ConflictItem, EvidenceItem } from "@/lib/types";

const severityColors: Record<string, string> = {
  high: "#dc2626",
  medium: "#d97706",
  low: "#2563eb",
};

interface CitationsPanelProps {
  sources: AnswerSource[];
  evidence: EvidenceItem[];
}

export default function CitationsPanel({ sources, evidence }: CitationsPanelProps) {
  if (!sources.length && !evidence.length) return null;

  const evidenceByDoc = new Map<string, EvidenceItem[]>();
  for (const item of evidence) {
    const list = evidenceByDoc.get(item.document_id) ?? [];
    list.push(item);
    evidenceByDoc.set(item.document_id, list);
  }

  return (
    <div style={styles.container}>
      <h4 style={styles.title}>📚 Sources</h4>
      {sources.map((source) => (
        <div key={source.index} style={styles.sourceItem}>
          <span style={styles.sourceBadge}>{source.index}</span>
          <div style={styles.sourceBody}>
            <div style={styles.sourceTitle}>{source.document_title}</div>
            <div style={styles.sourceMeta}>
              {source.section_path && <span>{source.section_path}</span>}
              {source.source_uri && <a style={styles.sourceLink} href={source.source_uri} target="_blank" rel="noreferrer">link</a>}
            </div>
            {source.quote && <div style={styles.quote}>“{source.quote}”</div>}
          </div>
        </div>
      ))}
      {evidence.length > 0 && (
        <details style={styles.evidenceDetails}>
          <summary style={styles.evidenceSummary}>View {evidence.length} evidence chunks</summary>
          {Array.from(evidenceByDoc.entries()).map(([docId, chunks]) => (
            <div key={docId} style={styles.evidenceDoc}>
              <div style={styles.evidenceDocTitle}>{chunks[0].document_title}</div>
              {chunks.map((chunk) => (
                <div key={chunk.chunk_id} style={styles.evidenceChunk}>
                  <div style={styles.evidenceScore}>
                    Evidence score {chunk.evidence_score.toFixed(2)}
                    {chunk.is_superseded && <span style={{ ...styles.superseded, marginLeft: 8 }}>⚠️ superseded</span>}
                    {chunk.is_expired && <span style={{ marginLeft: 8 }}>⏰ expired</span>}
                  </div>
                  <div style={styles.evidenceText}>{chunk.content}</div>
                </div>
              ))}
            </div>
          ))}
        </details>
      )}
    </div>
  );
}

interface ConflictsPanelProps {
  conflicts: ConflictItem[];
}

export function ConflictsPanel({ conflicts }: ConflictsPanelProps) {
  if (!conflicts.length) return null;

  return (
    <div style={styles.conflictsContainer}>
      <h4 style={styles.conflictsTitle}>⚠️ Conflicts detected</h4>
      {conflicts.map((conflict, idx) => (
        <div key={idx} style={styles.conflictItem}>
          <div style={styles.conflictHeader}>
            <span
              style={{
                ...styles.conflictBadge,
                ...{ backgroundColor: severityColors[conflict.severity] ?? "#6b7280" },
              }}
            >
              {conflict.severity}
            </span>
            <span style={styles.conflictType}>{conflict.conflict_type}</span>
          </div>
          <div style={styles.conflictDescription}>{conflict.description}</div>
          <div style={styles.conflictDocs}>
            {conflict.involved_titles.map((title, i) => (
              <span key={i} style={styles.conflictDocChip}>{title}</span>
            ))}
          </div>
          {conflict.suggested_resolution && (
            <div style={styles.conflictResolution}>💡 {conflict.suggested_resolution}</div>
          )}
        </div>
      ))}
    </div>
  );
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  status?: "streaming" | "done" | "error";
  sources?: AnswerSource[];
  evidence?: EvidenceItem[];
  conflicts?: ConflictItem[];
  confidence?: "high" | "medium" | "low";
  confidenceScore?: number;
  knowledgeDate?: string | null;
  unresolvedQuestions?: string[];
  verificationFeedback?: string[];
  error?: string;
}

interface MessageProps {
  message: ChatMessage;
}

export function Message({ message }: MessageProps) {
  const isUser = message.role === "user";

  const confidenceColor = message.confidence === "high" ? "#15803d" : message.confidence === "medium" ? "#b45309" : "#b91c1c";

  return (
    <div style={isUser ? { ...styles.message, ...styles.userMessage } : { ...styles.message, ...styles.assistantMessage }}>
      <div style={isUser ? { ...styles.messageAvatar, ...styles.userAvatar } : { ...styles.messageAvatar, ...styles.assistantAvatar }}>
        {isUser ? "You" : "AI"}
      </div>
      <div style={styles.messageBody}>
        <div style={styles.messageText}>
          {message.error ? (
            <span style={styles.errorText}>{message.error}</span>
          ) : message.content ? (
            message.content
          ) : (
            <span style={styles.thinking}>Thinking…</span>
          )}
          {message.status === "streaming" && <span style={styles.cursor}>▌</span>}
        </div>

        {!isUser && message.confidence && (
          <div style={styles.badges}>
            <span style={styles.confidenceBadge}>
              Confidence <span style={{ color: confidenceColor, fontWeight: 600 }}>{message.confidence}</span>
              {message.confidenceScore !== undefined && (
                <span style={styles.confidenceScore}>({(message.confidenceScore * 100).toFixed(0)}%)</span>
              )}
            </span>
            <span style={styles.knowledgeBadge}>📅 Known to: {message.knowledgeDate ?? "unknown"}</span>
          </div>
        )}

        {!isUser && message.sources && message.sources.length > 0 && (
          <CitationsPanel sources={message.sources} evidence={message.evidence ?? []} />
        )}

        {!isUser && message.conflicts && message.conflicts.length > 0 && (
          <ConflictsPanel conflicts={message.conflicts} />
        )}

        {!isUser && message.verificationFeedback && message.verificationFeedback.length > 0 && (
          <details style={styles.verificationDetails}>
            <summary style={styles.verificationSummary}>
              ✅ Verified ({message.verificationFeedback.length} check{message.verificationFeedback.length === 1 ? "" : "s"})
            </summary>
            <ul style={styles.verificationList}>
              {message.verificationFeedback.map((feedback, i) => (
                <li key={i} style={styles.verificationItem}>{feedback}</li>
              ))}
            </ul>
          </details>
        )}

        {!isUser && message.unresolvedQuestions && message.unresolvedQuestions.length > 0 && (
          <div style={styles.unresolved}>
            <strong>Unresolved questions:</strong>
            <ul style={styles.unresolvedList}>
              {message.unresolvedQuestions.map((q, i) => (
                <li key={i}>{q}</li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </div>
  );
}

const styles = {
  message: {
    display: "flex",
    gap: "12px",
    padding: "12px 0",
  },
  userMessage: {
    justifyContent: "flex-end",
  },
  assistantMessage: {
    justifyContent: "flex-start",
  },
  messageAvatar: {
    width: "32px",
    height: "32px",
    borderRadius: "50%",
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    fontSize: "11px",
    fontWeight: "600",
    color: "white",
    flexShrink: 0,
    marginTop: "4px",
  },
  messageBody: {
    maxWidth: "760px",
    flex: 1,
  },
  messageText: {
    fontSize: "15px",
    lineHeight: "1.7",
    color: "#1f2933",
    whiteSpace: "pre-wrap",
    wordBreak: "break-word" as const,
  },
  thinking: {
    color: "#9ca3af",
    fontStyle: "italic",
  },
  cursor: {
    color: "#3b82f6",
    marginLeft: "2px",
    animation: "blink 1s step-end infinite",
  },
  errorText: {
    color: "#dc2626",
  },
  badges: {
    display: "flex",
    gap: "12px",
    marginTop: "8px",
    flexWrap: "wrap" as const,
  },
  confidenceBadge: {
    fontSize: "12px",
    color: "#374151",
    backgroundColor: "#f3f4f6",
    padding: "4px 10px",
    borderRadius: "999px",
    border: "1px solid #e5e7eb",
  },
  confidenceScore: {
    color: "#6b7280",
    marginLeft: "4px",
  },
  knowledgeBadge: {
    fontSize: "12px",
    color: "#374151",
    backgroundColor: "#f3f4f6",
    padding: "4px 10px",
    borderRadius: "999px",
    border: "1px solid #e5e7eb",
  },
  verificationDetails: {
    marginTop: "12px",
  },
  verificationSummary: {
    fontSize: "13px",
    color: "#15803d",
    cursor: "pointer",
    userSelect: "none" as const,
  },
  verificationList: {
    margin: "8px 0 0 20px",
    padding: 0,
  },
  verificationItem: {
    fontSize: "13px",
    color: "#4b5563",
    marginBottom: "4px",
  },
  unresolved: {
    marginTop: "12px",
    fontSize: "13px",
    color: "#b45309",
  },
  unresolvedList: {
    margin: "4px 0 0 20px",
    padding: 0,
  },
  container: {
    marginTop: "16px",
    backgroundColor: "#f8fafc",
    border: "1px solid #e2e8f0",
    borderRadius: "8px",
    padding: "12px 16px",
  },
  title: {
    margin: "0 0 10px 0",
    fontSize: "13px",
    fontWeight: "600",
    color: "#334155",
  },
  sourceItem: {
    display: "flex",
    gap: "10px",
    marginBottom: "10px",
    alignItems: "flex-start",
  },
  sourceBadge: {
    width: "22px",
    height: "22px",
    borderRadius: "50%",
    backgroundColor: "#2563eb",
    color: "white",
    fontSize: "12px",
    fontWeight: "600",
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    flexShrink: 0,
    marginTop: "2px",
  },
  sourceBody: {
    flex: 1,
    minWidth: 0,
  },
  sourceTitle: {
    fontSize: "14px",
    fontWeight: "600",
    color: "#1f2933",
  },
  sourceMeta: {
    display: "flex",
    gap: "8px",
    fontSize: "12px",
    color: "#6b7280",
    marginTop: "2px",
  },
  sourceLink: {
    color: "#2563eb",
    textDecoration: "none",
  },
  quote: {
    marginTop: "4px",
    fontSize: "13px",
    color: "#475569",
    fontStyle: "italic",
    backgroundColor: "#f1f5f9",
    padding: "6px 10px",
    borderRadius: "6px",
  },
  evidenceDetails: {
    marginTop: "8px",
  },
  evidenceSummary: {
    fontSize: "13px",
    color: "#2563eb",
    cursor: "pointer",
    userSelect: "none" as const,
  },
  evidenceDoc: {
    marginTop: "8px",
  },
  evidenceDocTitle: {
    fontSize: "13px",
    fontWeight: "600",
    color: "#334155",
  },
  evidenceChunk: {
    marginTop: "6px",
    padding: "8px 10px",
    backgroundColor: "#f1f5f9",
    borderRadius: "6px",
  },
  evidenceScore: {
    fontSize: "11px",
    color: "#64748b",
    marginBottom: "4px",
  },
  superseded: {
    fontSize: "11px",
    color: "#b45309",
  },
  evidenceText: {
    fontSize: "13px",
    color: "#475569",
    lineHeight: "1.6",
    maxHeight: "120px",
    overflowY: "auto" as const,
  },
  conflictsContainer: {
    marginTop: "16px",
    backgroundColor: "#fffbeb",
    border: "1px solid #fde68a",
    borderRadius: "8px",
    padding: "12px 16px",
  },
  conflictsTitle: {
    margin: "0 0 10px 0",
    fontSize: "13px",
    fontWeight: "600",
    color: "#92400e",
  },
  conflictItem: {
    marginBottom: "12px",
    padding: "10px",
    backgroundColor: "white",
    border: "1px solid #fef3c7",
    borderRadius: "6px",
  },
  conflictHeader: {
    display: "flex",
    alignItems: "center",
    gap: "8px",
    marginBottom: "4px",
  },
  conflictBadge: {
    fontSize: "11px",
    fontWeight: "700",
    color: "white",
    padding: "2px 8px",
    borderRadius: "999px",
  },
  conflictType: {
    fontSize: "13px",
    fontWeight: "600",
    color: "#374151",
  },
  conflictDescription: {
    fontSize: "13px",
    color: "#4b5563",
  },
  conflictDocs: {
    display: "flex",
    gap: "6px",
    flexWrap: "wrap" as const,
    marginTop: "6px",
  },
  conflictDocChip: {
    fontSize: "11px",
    color: "#78350f",
    backgroundColor: "#fef3c7",
    padding: "2px 8px",
    borderRadius: "999px",
  },
  conflictResolution: {
    marginTop: "6px",
    fontSize: "13px",
    color: "#92400e",
    backgroundColor: "#fffbeb",
    padding: "6px 10px",
    borderRadius: "6px",
  },
  userAvatar: {
    backgroundColor: "#7c3aed",
  },
  assistantAvatar: {
    backgroundColor: "#2563eb",
  },
};