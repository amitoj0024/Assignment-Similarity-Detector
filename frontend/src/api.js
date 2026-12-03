/**
 * API client linking the React + Vite frontend to the Flask REST backend.
 *
 * Uses VITE_API_BASE_URL if provided (e.g., http://127.0.0.1:5001) or defaults
 * to same-origin `/api` which Vite proxies directly to the Flask backend.
 */

const API_BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '');

async function parseJsonResponse(response) {
  let data = null;
  try {
    data = await response.json();
  } catch {
    throw new Error(`Unexpected response from server (HTTP ${response.status}).`);
  }
  if (!response.ok || data?.success === false) {
    throw new Error(data?.error || `Request failed with status ${response.status}.`);
  }
  return data;
}

export async function checkBackendHealth() {
  const response = await fetch(`${API_BASE}/api/health`);
  return parseJsonResponse(response);
}

/**
 * Upload real PDF, DOCX, or TXT files via multipart/form-data.
 * The backend validates files, extracts text, and stores them in SQLite.
 */
export async function uploadAssignmentFiles(fileList) {
  const formData = new FormData();
  Array.from(fileList).forEach((file) => {
    formData.append('files', file);
  });

  const response = await fetch(`${API_BASE}/api/upload`, {
    method: 'POST',
    body: formData,
  });
  return parseJsonResponse(response);
}

/**
 * Save pasted or edited text tabs to the backend database before analysis.
 */
export async function uploadPastedAssignments(submissions) {
  const response = await fetch(`${API_BASE}/api/upload`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      assignments: submissions.map((item) => ({
        filename: item.filename,
        text: item.text,
      })),
    }),
  });
  return parseJsonResponse(response);
}

/**
 * Trigger pairwise TF-IDF + Cosine + N-gram similarity, passage matching,
 * and ranking on the Flask backend for the provided assignment IDs.
 */
export async function analyzeAssignments(assignmentIds, options = {}) {
  const response = await fetch(`${API_BASE}/api/analyze`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      assignment_ids: assignmentIds,
      min_words: options.minWords ?? 12,
      passage_threshold: options.passageThreshold ?? 0.55,
    }),
  });
  return parseJsonResponse(response);
}

/**
 * Fetch detailed side-by-side comparison report and matching passage spans.
 */
export async function fetchComparisonReport(resultId) {
  const response = await fetch(`${API_BASE}/api/report/${resultId}`);
  return parseJsonResponse(response);
}

/**
 * Clear stored assignments, similarity results, matched passages, and uploaded files.
 */
export async function clearAllLogs() {
  const response = await fetch(`${API_BASE}/api/clear`, {
    method: 'DELETE',
  });
  return parseJsonResponse(response);
}
