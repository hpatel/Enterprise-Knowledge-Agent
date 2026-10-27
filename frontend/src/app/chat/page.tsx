"use client";

import { useRef, useState } from "react";
import Link from "next/link";
import ProtectedRoute from "@/components/ProtectedRoute";
import { Message, type ChatMessage } from "@/components/chat/Message";
import { useAuth } from "@/context/AuthProvider";
import { api, ApiError } from "@/lib/api";

let messageCounter = 0;
const nextId = () => `msg-${++messageCounter}-${Date.now()}`;

export default function ChatPage() {
  const { user, logout } = useAuth();
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [isStreaming, setIsStreaming] = useState(false);
  const [lastEvent, setLastEvent] = useState<string>("");
  const abortRef = useRef<AbortController | null>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const completedRef = useRef(false);

  const updateMessage = (id: string, patch: Partial<ChatMessage>) => {
    setMessages((prev) =>
      prev.map((m) => (m.id === id ? { ...m, ...patch } : m))
    );
  };

  const handleSubmit = async () => {
    const question = input.trim();
    if (!question || isStreaming) return;

    setInput("");
    setLastEvent("");
    completedRef.current = false;

    const userMessage: ChatMessage = {
      id: nextId(),
      role: "user",
      content: question,
      status: "done",
    };
    const assistantMessage: ChatMessage = {
      id: nextId(),
      role: "assistant",
      content: "",
      status: "streaming",
    };

    setMessages((prev) => [...prev, userMessage, assistantMessage]);
    setIsStreaming(true);

    const abortController = new AbortController();
    abortRef.current = abortController;

    try {
      await api.streamQuery(
        { question },
        (event) => {
          setLastEvent(event.event);

          // The "complete" event carries the full AnswerResponse in event.data.
          if (event.event === "complete" && event.data) {
            completedRef.current = true;
            const d = event.data as unknown as {
              answer?: string;
              confidence?: ChatMessage["confidence"];
              confidence_score?: number;
              knowledge_date?: string | null;
              sources?: ChatMessage["sources"];
              evidence?: ChatMessage["evidence"];
              conflicts?: ChatMessage["conflicts"];
              unresolved_questions?: string[];
              verification_feedback?: string[];
            };
            updateMessage(assistantMessage.id, {
              status: "done",
              content: d.answer || event.message || "",
              confidence: d.confidence,
              confidenceScore: d.confidence_score,
              knowledgeDate: d.knowledge_date,
              sources: d.sources,
              evidence: d.evidence,
              conflicts: d.conflicts,
              unresolvedQuestions: d.unresolved_questions,
              verificationFeedback: d.verification_feedback,
            });
            return;
          }

          // Progressive status updates: intermediate events carry a message.
          updateMessage(assistantMessage.id, {
            content: event.message || "",
            status: "streaming",
          });
        },
        abortController.signal
      );

      // If the stream ended without a "complete" event carrying data
      // (e.g. fallback path), do a sync query to finalize the answer.
      if (!completedRef.current) {
        const result = await api.querySync({ question });
        updateMessage(assistantMessage.id, {
          status: "done",
          content: result.answer,
          confidence: result.confidence,
          confidenceScore: result.confidence_score,
          knowledgeDate: result.knowledge_date,
          sources: result.sources,
          evidence: result.evidence,
          conflicts: result.conflicts,
          unresolvedQuestions: result.unresolved_questions,
          verificationFeedback: result.verification_feedback,
        });
      }
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") {
        // User pressed Stop — keep whatever partial content we have.
        const partial = messages.find((m) => m.id === assistantMessage.id)?.content;
        updateMessage(assistantMessage.id, {
          status: "done",
          content: partial || "Stopped.",
        });
        return;
      }
      const message =
        error instanceof ApiError
          ? error.message
          : "Something went wrong while querying the agent.";
      updateMessage(assistantMessage.id, { status: "error", error: message });
    } finally {
      setIsStreaming(false);
      abortRef.current = null;
      inputRef.current?.focus();
    }
  };

  const stopStreaming = () => {
    abortRef.current?.abort();
  };

  const resetChat = () => {
    setMessages([]);
    setLastEvent("");
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  const streamStages: Array<[string, string]> = [
    ["understanding", "Understanding"],
    ["retrieving", "Retrieving"],
    ["ranking", "Ranking"],
    ["conflicts", "Conflicts"],
    ["generating", "Generating"],
    ["verifying", "Verifying"],
    ["complete", "Done"],
  ];

  return (
    <ProtectedRoute>
      <div style={styles.container}>
        <header style={styles.header}>
          <div style={styles.headerContent}>
            <h1 style={styles.title}>Enterprise Knowledge Agent</h1>
            <nav style={styles.nav}>
              <Link href="/chat" style={styles.navLinkActive}>
                Chat
              </Link>
              <Link href="/documents" style={styles.navLink}>
                Documents
              </Link>
            </nav>
            <div style={styles.userInfo}>
              <span style={styles.userEmail}>{user?.email}</span>
              <span style={styles.userRole}>{user?.role}</span>
              <button onClick={logout} style={styles.logoutButton}>
                Logout
              </button>
            </div>
          </div>
        </header>

        <main style={styles.main}>
          <div style={styles.sidebar}>
            <h2 style={styles.sidebarTitle}>Chat Session</h2>
            <div style={styles.sessionInfo}>
              <div style={styles.sessionMeta}>In-memory session</div>
              <div style={styles.sessionTime}>
                {messages.filter((m) => m.role === "user").length} question
                {messages.filter((m) => m.role === "user").length === 1 ? "" : "s"}
              </div>
            </div>
            <button style={styles.newChatButton} onClick={resetChat}>
              + New Chat
            </button>
          </div>

          <div style={styles.chatArea}>
            <div style={styles.chatHeader}>
              <h2 style={styles.chatTitle}>Ask your knowledge base</h2>
              {isStreaming && (
                <div style={styles.streamStatus}>
                  {streamStages.map(([key, label]) => (
                    <span
                      key={key}
                      style={{
                        ...styles.stagePill,
                        ...(lastEvent === key ? styles.stagePillActive : {}),
                      }}
                    >
                      {label}
                    </span>
                  ))}
                </div>
              )}
            </div>

            <div style={styles.messagesContainer}>
              {messages.length === 0 ? (
                <div style={styles.emptyState}>
                  <div style={styles.emptyIcon}>🧠</div>
                  <h3 style={styles.emptyTitle}>
                    Ask your organization&apos;s knowledge base
                  </h3>
                  <p style={styles.emptyText}>
                    The agent retrieves evidence, evaluates source authority and
                    freshness, detects conflicts, and produces evidence-backed
                    answers with citations.
                  </p>
                  <div style={styles.suggestions}>
                    {[
                      "How many remote days per week are full-time employees allowed?",
                      "What is the approval process for travel expenses?",
                      "What is the vacation accrual policy?",
                    ].map((suggestion) => (
                      <button
                        key={suggestion}
                        style={styles.suggestionChip}
                        onClick={() => setInput(suggestion)}
                        disabled={isStreaming}
                      >
                        {suggestion}
                      </button>
                    ))}
                  </div>
                </div>
              ) : (
                <div style={styles.messageList}>
                  {messages.map((message) => (
                    <Message key={message.id} message={message} />
                  ))}
                </div>
              )}
            </div>

            <div style={styles.inputArea}>
              <textarea
                ref={inputRef}
                style={styles.input}
                placeholder={"Ask me anything about your organization's knowledge..."}
                rows={3}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={handleKeyDown}
                disabled={isStreaming}
              />
              <div style={styles.inputActions}>
                {isStreaming ? (
                  <button onClick={stopStreaming} style={styles.stopButton}>
                    ⏹ Stop
                  </button>
                ) : (
                  <button
                    onClick={handleSubmit}
                    style={styles.sendButton}
                    disabled={!input.trim()}
                  >
                    Send
                  </button>
                )}
              </div>
            </div>
          </div>
        </main>
      </div>
    </ProtectedRoute>
  );
}

const styles = {
  container: {
    display: "flex",
    flexDirection: "column" as const,
    minHeight: "100vh",
    backgroundColor: "#f5f7fa",
  },
  header: {
    backgroundColor: "white",
    borderBottom: "1px solid #e5e7eb",
    padding: "16px 24px",
  },
  headerContent: {
    display: "flex",
    justifyContent: "space-between",
    alignItems: "center",
    maxWidth: "1400px",
    margin: "0 auto",
    width: "100%",
  },
  title: {
    margin: "0",
    fontSize: "24px",
    fontWeight: "600",
    color: "#1f2933",
  },
  nav: {
    display: "flex",
    gap: "8px",
  },
  navLink: {
    padding: "8px 16px",
    fontSize: "14px",
    fontWeight: "500",
    color: "#6b7280",
    textDecoration: "none",
    borderRadius: "6px",
  },
  navLinkActive: {
    padding: "8px 16px",
    fontSize: "14px",
    fontWeight: "600",
    color: "#2563eb",
    textDecoration: "none",
    borderRadius: "6px",
    backgroundColor: "#eff6ff",
  },
  userInfo: {
    display: "flex",
    alignItems: "center",
    gap: "16px",
  },
  userEmail: {
    fontSize: "14px",
    color: "#6b7280",
  },
  userRole: {
    fontSize: "12px",
    fontWeight: "500",
    color: "white",
    backgroundColor: "#3b82f6",
    padding: "4px 10px",
    borderRadius: "4px",
  },
  logoutButton: {
    padding: "8px 16px",
    fontSize: "14px",
    fontWeight: "500",
    color: "#dc2626",
    backgroundColor: "transparent",
    border: "1px solid #dc2626",
    borderRadius: "6px",
    cursor: "pointer",
  },
  main: {
    display: "flex",
    flex: 1,
    maxWidth: "1400px",
    margin: "0 auto",
    width: "100%",
    padding: "24px",
    gap: "24px",
  },
  sidebar: {
    width: "280px",
    backgroundColor: "white",
    borderRadius: "12px",
    padding: "20px",
    border: "1px solid #e5e7eb",
    display: "flex",
    flexDirection: "column" as const,
    alignSelf: "flex-start",
  },
  sidebarTitle: {
    margin: "0 0 16px 0",
    fontSize: "18px",
    fontWeight: "600",
    color: "#1f2933",
  },
  sessionInfo: {
    marginBottom: "16px",
  },
  sessionMeta: {
    fontSize: "14px",
    fontWeight: "500",
    color: "#374151",
  },
  sessionTime: {
    fontSize: "12px",
    color: "#9ca3af",
    marginTop: "4px",
  },
  newChatButton: {
    padding: "12px",
    fontSize: "14px",
    fontWeight: "600",
    color: "white",
    backgroundColor: "#3b82f6",
    border: "none",
    borderRadius: "8px",
    cursor: "pointer",
  },
  chatArea: {
    flex: 1,
    display: "flex",
    flexDirection: "column" as const,
    backgroundColor: "white",
    borderRadius: "12px",
    border: "1px solid #e5e7eb",
    overflow: "hidden",
    minHeight: "calc(100vh - 160px)",
  },
  chatHeader: {
    display: "flex",
    justifyContent: "space-between",
    alignItems: "center",
    padding: "16px 24px",
    borderBottom: "1px solid #e5e7eb",
    flexDirection: "row" as const,
    flexWrap: "wrap" as const,
    gap: "8px",
  },
  chatTitle: {
    margin: "0",
    fontSize: "18px",
    fontWeight: "600",
    color: "#1f2933",
  },
  streamStatus: {
    display: "flex",
    gap: "6px",
    flexWrap: "wrap" as const,
  },
  stagePill: {
    fontSize: "11px",
    color: "#9ca3af",
    padding: "4px 10px",
    borderRadius: "999px",
    border: "1px solid #e5e7eb",
    backgroundColor: "#f9fafb",
  },
  stagePillActive: {
    color: "#2563eb",
    backgroundColor: "#eff6ff",
    borderColor: "#bfdbfe",
    fontWeight: "600",
  },
  messagesContainer: {
    flex: 1,
    overflowY: "auto" as const,
    padding: "24px",
    display: "flex",
    flexDirection: "column" as const,
  },
  messageList: {
    display: "flex",
    flexDirection: "column" as const,
    gap: "4px",
    maxWidth: "860px",
    width: "100%",
    margin: "0 auto",
  },
  emptyState: {
    margin: "auto",
    textAlign: "center" as const,
    maxWidth: "520px",
    padding: "40px 20px",
  },
  emptyIcon: {
    fontSize: "48px",
    marginBottom: "12px",
  },
  emptyTitle: {
    fontSize: "20px",
    fontWeight: "600",
    color: "#1f2933",
    margin: "0 0 8px",
  },
  emptyText: {
    fontSize: "14px",
    color: "#6b7280",
    lineHeight: 1.6,
    margin: "0 0 24px",
  },
  suggestions: {
    display: "flex",
    flexDirection: "column" as const,
    gap: "8px",
    alignItems: "center",
  },
  suggestionChip: {
    padding: "10px 16px",
    fontSize: "13px",
    color: "#374151",
    backgroundColor: "#f9fafb",
    border: "1px solid #e5e7eb",
    borderRadius: "8px",
    cursor: "pointer",
    maxWidth: "100%",
    textAlign: "left" as const,
  },
  inputArea: {
    borderTop: "1px solid #e5e7eb",
    padding: "16px 24px",
    backgroundColor: "#f9fafb",
  },
  input: {
    width: "100%",
    resize: "none" as const,
    border: "1px solid #d1d5db",
    borderRadius: "8px",
    padding: "12px",
    fontSize: "14px",
    fontFamily: "inherit",
    lineHeight: 1.5,
    boxSizing: "border-box" as const,
  },
  inputActions: {
    display: "flex",
    justifyContent: "flex-end",
    marginTop: "8px",
  },
  sendButton: {
    padding: "10px 24px",
    fontSize: "14px",
    fontWeight: "600",
    color: "white",
    backgroundColor: "#2563eb",
    border: "none",
    borderRadius: "8px",
    cursor: "pointer",
  },
  stopButton: {
    padding: "10px 24px",
    fontSize: "14px",
    fontWeight: "600",
    color: "#dc2626",
    backgroundColor: "white",
    border: "1px solid #dc2626",
    borderRadius: "8px",
    cursor: "pointer",
  },
};
