"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import ProtectedRoute from "@/components/ProtectedRoute";
import { useAuth } from "@/context/AuthProvider";
import { api, ApiError } from "@/lib/api";
import type { DocumentRead, IngestionJobRead } from "@/lib/types";

const statusColors: Record<string, string> = {
  processing: "#d97706",
  completed: "#15803d",
  failed: "#dc2626",
  pending: "#6b7280",
};

export default function DocumentsPage() {
  const { user, logout } = useAuth();
  const [documents, setDocuments] = useState<DocumentRead[]>([]);
  const [jobs, setJobs] = useState<IngestionJobRead[]>([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [dragOver, setDragOver] = useState(false);
  const [uploadForm, setUploadForm] = useState({
    title: "",
    doc_type: "general",
    department: "",
    author: "",
    version: "",
    authority: "standard",
  });
  const fileInputRef = useRef<HTMLInputElement>(null);

  const refresh = useCallback(async () => {
    try {
      setError(null);
      const [docRes, jobRes] = await Promise.all([
        api.listDocuments(1, 20),
        api.listIngestJobs(10),
      ]);
      setDocuments(docRes.documents);
      setJobs(jobRes);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load documents.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  // Poll ingestion jobs every 5s while any job is still running.
  useEffect(() => {
    const anyRunning = jobs.some(
      (j) => j.status === "pending" || j.status === "processing"
    );
    if (!anyRunning) return;
    const interval = setInterval(refresh, 5000);
    return () => clearInterval(interval);
  }, [jobs, refresh]);

  const handleUpload = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    setUploading(true);
    setError(null);
    try {
      for (const file of Array.from(files)) {
        const formData = new FormData();
        formData.append("file", file);
        if (uploadForm.title) formData.append("title", uploadForm.title);
        formData.append("doc_type", uploadForm.doc_type || "general");
        if (uploadForm.department) formData.append("department", uploadForm.department);
        if (uploadForm.author) formData.append("author", uploadForm.author);
        if (uploadForm.version) formData.append("version", uploadForm.version);
        formData.append("authority", uploadForm.authority || "standard");
        await api.uploadDocument(formData);
      }
      setUploadForm((f) => ({ ...f, title: "" }));
      await refresh();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Upload failed.");
    } finally {
      setUploading(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  };

  const handleDelete = async (doc: DocumentRead) => {
    const confirmed = window.confirm(
      `Delete "${doc.title}"? This also removes its chunks from the vector store.`
    );
    if (!confirmed) return;
    try {
      setError(null);
      await api.deleteDocument(doc.id);
      await refresh();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Delete failed.");
    }
  };

  const formatDate = (iso: string | null) => {
    if (!iso) return "—";
    return new Date(iso).toLocaleString();
  };

  const formatSize = (bytes: number | null) => {
    if (bytes == null) return "—";
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  };

  return (
    <ProtectedRoute>
      <div style={styles.container}>
        <header style={styles.header}>
          <div style={styles.headerContent}>
            <h1 style={styles.title}>Enterprise Knowledge Agent</h1>
            <nav style={styles.nav}>
              <Link href="/chat" style={styles.navLink}>
                Chat
              </Link>
              <Link href="/documents" style={styles.navLinkActive}>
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
          {error && (
            <div style={styles.errorBanner}>
              <span>{error}</span>
              <button style={styles.errorDismiss} onClick={() => setError(null)}>
                ✕
              </button>
            </div>
          )}

          {/* Upload */}
          <section style={styles.card}>
            <h2 style={styles.cardTitle}>Upload a document</h2>
            <div
              style={{
                ...styles.dropZone,
                ...(dragOver ? styles.dropZoneActive : {}),
              }}
              onDragOver={(e) => {
                e.preventDefault();
                setDragOver(true);
              }}
              onDragLeave={() => setDragOver(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDragOver(false);
                handleUpload(e.dataTransfer.files);
              }}
              onClick={() => fileInputRef.current?.click()}
            >
              <input
                ref={fileInputRef}
                type="file"
                multiple
                style={{ display: "none" }}
                onChange={(e) => handleUpload(e.target.files)}
                disabled={uploading}
              />
              <div style={styles.dropIcon}>📄</div>
              <div style={styles.dropText}>
                {uploading ? "Uploading…" : "Drag & drop files here, or click to browse"}
              </div>
              <div style={styles.dropSubtext}>
                TXT, PDF, MD, HTML, DOCX are processed into chunks and embedded.
              </div>
            </div>

            <div style={styles.metadataGrid}>
              <label style={styles.field}>
                <span style={styles.fieldLabel}>Title (optional)</span>
                <input
                  style={styles.input}
                  value={uploadForm.title}
                  disabled={uploading}
                  onChange={(e) => setUploadForm((f) => ({ ...f, title: e.target.value }))}
                  placeholder="Leave empty to use the file name"
                />
              </label>
              <label style={styles.field}>
                <span style={styles.fieldLabel}>Doc type</span>
                <select
                  style={styles.input}
                  value={uploadForm.doc_type}
                  disabled={uploading}
                  onChange={(e) => setUploadForm((f) => ({ ...f, doc_type: e.target.value }))}
                >
                  {["general", "policy", "procedure", "sop", "manual", "guideline", "contract", "report"].map(
                    (t) => (
                      <option key={t} value={t}>
                        {t}
                      </option>
                    )
                  )}
                </select>
              </label>
              <label style={styles.field}>
                <span style={styles.fieldLabel}>Department</span>
                <input
                  style={styles.input}
                  value={uploadForm.department}
                  disabled={uploading}
                  onChange={(e) => setUploadForm((f) => ({ ...f, department: e.target.value }))}
                  placeholder="e.g. HR"
                />
              </label>
              <label style={styles.field}>
                <span style={styles.fieldLabel}>Author</span>
                <input
                  style={styles.input}
                  value={uploadForm.author}
                  disabled={uploading}
                  onChange={(e) => setUploadForm((f) => ({ ...f, author: e.target.value }))}
                />
              </label>
              <label style={styles.field}>
                <span style={styles.fieldLabel}>Version</span>
                <input
                  style={styles.input}
                  value={uploadForm.version}
                  disabled={uploading}
                  onChange={(e) => setUploadForm((f) => ({ ...f, version: e.target.value }))}
                  placeholder="e.g. 2.1"
                />
              </label>
              <label style={styles.field}>
                <span style={styles.fieldLabel}>Authority</span>
                <select
                  style={styles.input}
                  value={uploadForm.authority}
                  disabled={uploading}
                  onChange={(e) => setUploadForm((f) => ({ ...f, authority: e.target.value }))}
                >
                  {["standard", "official", "approved", "draft", "internal"].map((a) => (
                    <option key={a} value={a}>
                      {a}
                    </option>
                  ))}
                </select>
              </label>
            </div>

            {/* Ingestion jobs */}
            {jobs.length > 0 && (
              <div style={styles.jobs}>
                <h3 style={styles.jobsTitle}>Recent ingestion jobs</h3>
                {jobs.map((job) => (
                  <div key={job.id} style={styles.jobRow}>
                    <span
                      style={{
                        ...styles.jobStatus,
                        color: statusColors[job.status] ?? "#6b7280",
                      }}
                    >
                      ● {job.status}
                    </span>
                    <span style={styles.jobStats}>
                      {job.processed_documents}/{job.total_documents} processed
                      {job.failed_documents > 0
                        ? `, ${job.failed_documents} failed`
                        : ""}
                    </span>
                    <span style={styles.jobTime}>{formatDate(job.created_at)}</span>
                  </div>
                ))}
              </div>
            )}
          </section>

          {/* Document list */}
          <section style={styles.card}>
            <div style={styles.cardHeader}>
              <h2 style={styles.cardTitle}>Documents</h2>
              <button style={styles.refreshButton} onClick={refresh} disabled={loading}>
                {loading ? "Loading…" : "↻ Refresh"}
              </button>
            </div>

            {loading && documents.length === 0 ? (
              <div style={styles.emptyState}>Loading documents…</div>
            ) : documents.length === 0 ? (
              <div style={styles.emptyState}>
                No documents yet. Upload a file above to get started.
              </div>
            ) : (
              <div style={styles.tableWrap}>
                <table style={styles.table}>
                  <thead>
                    <tr>
                      <th style={styles.th}>Title</th>
                      <th style={styles.th}>Type</th>
                      <th style={styles.th}>Department</th>
                      <th style={styles.th}>Version</th>
                      <th style={styles.th}>Status</th>
                      <th style={styles.th}>Size</th>
                      <th style={styles.th}>Uploaded</th>
                      <th style={styles.th}></th>
                    </tr>
                  </thead>
                  <tbody>
                    {documents.map((doc) => (
                      <tr key={doc.id} style={styles.tr}>
                        <td style={styles.td}>
                          <div style={styles.docTitle}>{doc.title}</div>
                          <div style={styles.docUri}>{doc.source_uri}</div>
                        </td>
                        <td style={styles.td}>
                          <span style={styles.typeBadge}>{doc.doc_type}</span>
                        </td>
                        <td style={styles.td}>{doc.department ?? "—"}</td>
                        <td style={styles.td}>{doc.version ?? "—"}</td>
                        <td style={styles.td}>
                          <span
                            style={{
                              ...styles.statusBadge,
                              color: statusColors[doc.status] ?? "#6b7280",
                              backgroundColor:
                                (statusColors[doc.status] ?? "#6b7280") + "1a",
                            }}
                          >
                            {doc.status}
                          </span>
                        </td>
                        <td style={styles.td}>{formatSize(doc.file_size)}</td>
                        <td style={styles.td}>{formatDate(doc.created_at)}</td>
                        <td style={styles.td}>
                          <button
                            style={styles.deleteButton}
                            onClick={() => handleDelete(doc)}
                          >
                            Delete
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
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
  nav: { display: "flex", gap: "8px" },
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
  userInfo: { display: "flex", alignItems: "center", gap: "16px" },
  userEmail: { fontSize: "14px", color: "#6b7280" },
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
    flex: 1,
    maxWidth: "1200px",
    margin: "0 auto",
    width: "100%",
    padding: "24px",
    display: "flex",
    flexDirection: "column" as const,
    gap: "24px",
  },
  errorBanner: {
    display: "flex",
    justifyContent: "space-between",
    alignItems: "center",
    backgroundColor: "#fef2f2",
    border: "1px solid #fecaca",
    color: "#b91c1c",
    padding: "12px 16px",
    borderRadius: "8px",
    fontSize: "14px",
  },
  errorDismiss: {
    background: "none",
    border: "none",
    color: "#b91c1c",
    fontSize: "14px",
    cursor: "pointer",
  },
  card: {
    backgroundColor: "white",
    borderRadius: "12px",
    border: "1px solid #e5e7eb",
    padding: "24px",
  },
  cardHeader: {
    display: "flex",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: "16px",
  },
  cardTitle: { margin: "0", fontSize: "18px", fontWeight: "600", color: "#1f2933" },
  refreshButton: {
    padding: "8px 16px",
    fontSize: "13px",
    fontWeight: "500",
    color: "#374151",
    backgroundColor: "#f9fafb",
    border: "1px solid #d1d5db",
    borderRadius: "6px",
    cursor: "pointer",
  },
  dropZone: {
    border: "2px dashed #d1d5db",
    borderRadius: "10px",
    padding: "32px 20px",
    textAlign: "center" as const,
    cursor: "pointer",
    transition: "all 0.2s",
    marginBottom: "16px",
  },
  dropZoneActive: {
    borderColor: "#2563eb",
    backgroundColor: "#eff6ff",
  },
  dropIcon: { fontSize: "32px", marginBottom: "8px" },
  dropText: { fontSize: "15px", fontWeight: "600", color: "#374151" },
  dropSubtext: { fontSize: "13px", color: "#9ca3af", marginTop: "4px" },
  metadataGrid: {
    display: "grid",
    gridTemplateColumns: "repeat(auto-fill, minmax(200px, 1fr))",
    gap: "12px",
  },
  field: { display: "flex", flexDirection: "column" as const, gap: "4px" },
  fieldLabel: { fontSize: "12px", fontWeight: "500", color: "#6b7280" },
  input: {
    padding: "8px 12px",
    fontSize: "14px",
    border: "1px solid #d1d5db",
    borderRadius: "6px",
    fontFamily: "inherit",
    backgroundColor: "white",
  },
  jobs: {
    marginTop: "24px",
    borderTop: "1px solid #f3f4f6",
    paddingTop: "16px",
  },
  jobsTitle: { margin: "0 0 8px 0", fontSize: "14px", fontWeight: "600", color: "#374151" },
  jobRow: {
    display: "flex",
    alignItems: "center",
    gap: "16px",
    padding: "8px 0",
    fontSize: "13px",
    borderBottom: "1px solid #f9fafb",
  },
  jobStatus: { fontWeight: "600", textTransform: "capitalize" as const },
  jobStats: { color: "#6b7280" },
  jobTime: { color: "#9ca3af", marginLeft: "auto" },
  emptyState: {
    textAlign: "center" as const,
    padding: "40px 20px",
    color: "#6b7280",
    fontSize: "14px",
  },
  tableWrap: { overflowX: "auto" as const },
  table: { width: "100%", borderCollapse: "collapse" as const },
  th: {
    textAlign: "left" as const,
    padding: "10px 12px",
    fontSize: "12px",
    fontWeight: "600",
    color: "#6b7280",
    textTransform: "uppercase" as const,
    borderBottom: "1px solid #e5e7eb",
  },
  tr: { borderBottom: "1px solid #f3f4f6" },
  td: { padding: "12px", fontSize: "14px", color: "#374151", verticalAlign: "top" as const },
  docTitle: { fontWeight: "600", color: "#1f2933" },
  docUri: { fontSize: "12px", color: "#9ca3af", marginTop: "2px", wordBreak: "break-all" as const },
  typeBadge: {
    fontSize: "11px",
    fontWeight: "600",
    color: "#4338ca",
    backgroundColor: "#eef2ff",
    padding: "2px 8px",
    borderRadius: "999px",
  },
  statusBadge: {
    fontSize: "12px",
    fontWeight: "600",
    padding: "2px 10px",
    borderRadius: "999px",
    textTransform: "capitalize" as const,
  },
  deleteButton: {
    fontSize: "13px",
    color: "#dc2626",
    background: "none",
    border: "none",
    cursor: "pointer",
  },
};