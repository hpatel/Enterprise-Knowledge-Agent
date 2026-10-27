/**
 * Shared API types for the frontend.
 *
 * Mirrors the backend Pydantic schemas (schemas/query.py, schemas/retrieval.py,
 * schemas/ingestion.py).
 */

// --- Evidence (schemas/retrieval.py) ---

export interface EvidenceItem {
  chunk_id: string;
  document_id: string;
  document_title: string;
  source_uri: string;
  source_type: string;
  doc_type: string;
  department: string | null;
  authority: string;
  version: string | null;
  effective_date: string | null;
  expiration_date: string | null;
  modified_date: string | null;
  section_path: string | null;
  content: string;
  vector_score: number;
  authority_score: number;
  freshness_score: number;
  relevance_score: number;
  specificity_score: number;
  corroboration_score: number;
  version_validity_score: number;
  evidence_score: number;
  is_superseded: boolean;
  is_expired: boolean;
  superseded_by: string | null;
}

// --- Conflicts (schemas/retrieval.py) ---

export interface ConflictItem {
  conflict_type: string;
  severity: "high" | "medium" | "low";
  description: string;
  involved_document_ids: string[];
  involved_titles: string[];
  suggested_resolution: string;
}

// --- Answer (schemas/query.py) ---

export interface AnswerSource {
  index: number;
  document_id: string;
  document_title: string;
  source_uri: string;
  chunk_id: string | null;
  section_path: string | null;
  quote: string | null;
}

export interface AnswerResponse {
  answer: string;
  confidence: "high" | "medium" | "low";
  confidence_score: number;
  knowledge_date: string;
  sources: AnswerSource[];
  conflicts: ConflictItem[];
  evidence: EvidenceItem[];
  unresolved_questions: string[];
  verification_iterations: number;
  verification_feedback: string[];
}

// --- Query request ---

export interface QueryRequest {
  question: string;
  doc_types?: string[] | null;
  departments?: string[] | null;
  authorities?: string[] | null;
  date_range?: { start?: string; end?: string } | null;
  top_k?: number;
}

// --- Agent SSE events ---

export interface QueryEvent {
  event: string;
  message: string;
  data: Record<string, unknown>;
}

// --- Documents (schemas/ingestion.py) ---

export interface DocumentRead {
  id: string;
  tenant_id: string;
  connector_id: string | null;
  title: string;
  source_uri: string;
  source_type: string;
  doc_type: string;
  department: string | null;
  author: string | null;
  version: string | null;
  created_date: string | null;
  modified_date: string | null;
  effective_date: string | null;
  expiration_date: string | null;
  authority: string;
  content_hash: string;
  file_size: number | null;
  mime_type: string | null;
  status: string;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface DocumentListResponse {
  documents: DocumentRead[];
  total: number;
  page: number;
  page_size: number;
}

// --- Connectors (schemas/ingestion.py) ---

export interface ConnectorRead {
  id: string;
  tenant_id: string;
  name: string;
  connector_type: string;
  config: Record<string, unknown>;
  is_enabled: boolean;
  last_sync_at: string | null;
  created_at: string;
  updated_at: string;
}

// --- Ingestion jobs (schemas/ingestion.py) ---

export interface IngestionJobRead {
  id: string;
  tenant_id: string;
  connector_id: string | null;
  status: string;
  total_documents: number;
  processed_documents: number;
  failed_documents: number;
  error_message: string | null;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
}