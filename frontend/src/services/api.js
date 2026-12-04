/**
 * Centralized Axios API client connecting the React + Vite frontend
 * to the Flask + SQLite Assignment Similarity Detector backend.
 *
 * Uses VITE_API_BASE_URL if explicitly set, or falls back to same-origin `/api`
 * which Vite proxies directly to http://127.0.0.1:5001 (preserving session cookies).
 */

import axios from 'axios';

const DEFAULT_PROD_API_BASE = 'https://assignment-similarity-detector-2zcf.vercel.app';
const ACCOUNT_TOKEN_STORAGE_KEY = 'similix_account_token';

function resolveApiBase() {
  if (import.meta.env.VITE_API_BASE_URL) {
    return import.meta.env.VITE_API_BASE_URL.replace(/\/$/, '');
  }
  if (typeof window !== 'undefined') {
    const host = window.location.hostname;
    // Use same-origin `/api` on localhost (Vite proxy) and Vercel (vercel.json rewrite)
    // so cookies stay 100% first-party in Safari and Chrome.
    if (host === 'localhost' || host === '127.0.0.1' || host.endsWith('.vercel.app')) {
      return '';
    }
  }
  return import.meta.env.PROD ? DEFAULT_PROD_API_BASE : '';
}

const API_BASE = resolveApiBase();

const apiClient = axios.create({
  baseURL: API_BASE,
  withCredentials: true,
  timeout: 60000,
});

function getStoredAccountToken() {
  try {
    return window.localStorage.getItem(ACCOUNT_TOKEN_STORAGE_KEY) || '';
  } catch {
    return '';
  }
}

function saveAccountToken(token) {
  if (!token) return;
  try {
    window.localStorage.setItem(ACCOUNT_TOKEN_STORAGE_KEY, token);
  } catch {
    // Ignore storage quota / private-mode errors
  }
}

apiClient.interceptors.request.use((config) => {
  const token = getStoredAccountToken();
  if (token) {
    config.headers = config.headers || {};
    config.headers['X-Similix-Account'] = token;
  }
  return config;
});

async function extractErrorMessage(error) {
  if (error?.response?.data) {
    const data = error.response.data;
    if (typeof Blob !== 'undefined' && data instanceof Blob) {
      try {
        const text = await data.text();
        if (text.trim()) {
          try {
            const parsed = JSON.parse(text);
            if (parsed?.error) return parsed.error;
          } catch {
            return text.trim();
          }
        }
      } catch {
        // Fall through to status message
      }
      return `Request failed with status ${error.response.status}.`;
    }
    if (typeof data === 'object' && data.error) {
      return data.error;
    }
    if (typeof data === 'string' && data.trim()) {
      const trimmed = data.trim();
      if (trimmed.startsWith('<')) {
        return `Backend API error (HTTP ${error.response.status}). Check that the backend server is reachable.`;
      }
      return trimmed;
    }
    return `Request failed with status ${error.response.status}.`;
  }
  if (error?.code === 'ECONNABORTED') {
    return 'Request timed out while waiting for the backend server.';
  }
  if (error?.request) {
    return 'Unable to reach the backend server. Ensure Flask is running on port 5001.';
  }
  return error?.message || 'An unexpected network error occurred.';
}

apiClient.interceptors.response.use(
  (response) => {
    if (response.data && typeof response.data === 'object' && response.data.success === false) {
      return Promise.reject(new Error(response.data.error || 'Request failed.'));
    }
    return response;
  },
  async (error) => Promise.reject(new Error(await extractErrorMessage(error)))
);

function triggerBlobDownload(blobData, filename) {
  const blob = new Blob([blobData], { type: 'application/pdf' });
  const url = window.URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.setAttribute('download', filename);
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(url);
}

// ---------------------------------------------------------------------------
// Health
// ---------------------------------------------------------------------------

export async function checkBackendHealth() {
  const { data } = await apiClient.get('/api/health');
  return data;
}

// ---------------------------------------------------------------------------
// Authentication & Teacher Profile
// ---------------------------------------------------------------------------

export async function registerTeacher({ name, email, password }) {
  const { data } = await apiClient.post('/api/auth/register', {
    name,
    email,
    password,
  });
  saveAccountToken(data?.account_token);
  return data;
}

export async function loginTeacher({ email, password }) {
  const { data } = await apiClient.post('/api/auth/login', {
    email,
    password,
  });
  saveAccountToken(data?.account_token);
  return data;
}

export async function logoutTeacher() {
  const { data } = await apiClient.post('/api/auth/logout');
  return data;
}

export async function fetchCurrentUser() {
  const { data } = await apiClient.get('/api/auth/me');
  return data;
}

export async function updateTeacherProfile(payload) {
  const { data } = await apiClient.put('/api/auth/profile', payload);
  saveAccountToken(data?.account_token);
  return data;
}

// ---------------------------------------------------------------------------
// Dashboard Analytics
// ---------------------------------------------------------------------------

export async function fetchDashboardOverview() {
  const { data } = await apiClient.get('/api/dashboard');
  return data;
}

// ---------------------------------------------------------------------------
// Assignments & Uploads
// ---------------------------------------------------------------------------

export async function fetchAssignments() {
  const { data } = await apiClient.get('/api/assignments');
  return data;
}

export async function uploadAssignmentFiles(fileList, onUploadProgress) {
  const formData = new FormData();
  Array.from(fileList).forEach((file) => {
    formData.append('files', file);
  });

  const { data } = await apiClient.post('/api/upload', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
    onUploadProgress: onUploadProgress
      ? (progressEvent) => {
          const total = progressEvent.total || 1;
          const percent = Math.round((progressEvent.loaded * 100) / total);
          onUploadProgress(percent, progressEvent);
        }
      : undefined,
  });
  return data;
}

export async function uploadPastedAssignments(submissions) {
  const { data } = await apiClient.post('/api/upload', {
    assignments: submissions.map((item) => ({
      filename: item.filename,
      text: item.text,
    })),
  });
  return data;
}

export async function deleteAssignment(assignmentId) {
  const { data } = await apiClient.delete(`/api/assignments/${assignmentId}`);
  return data;
}

export async function clearAllLogs() {
  const { data } = await apiClient.delete('/api/clear');
  return data;
}

// ---------------------------------------------------------------------------
// Similarity Analysis & Results
// ---------------------------------------------------------------------------

export async function analyzeAssignments(assignmentIds, options = {}) {
  const payload = {
    min_words: options.minWords ?? options.min_words ?? 12,
    passage_threshold: options.passageThreshold ?? options.passage_threshold ?? 0.55,
  };

  if (Array.isArray(assignmentIds) && assignmentIds.length > 0) {
    payload.assignment_ids = assignmentIds;
  }
  if (options.highThreshold !== undefined || options.high_threshold !== undefined) {
    payload.high_threshold = options.highThreshold ?? options.high_threshold;
  }
  if (options.mediumThreshold !== undefined || options.medium_threshold !== undefined) {
    payload.medium_threshold = options.mediumThreshold ?? options.medium_threshold;
  }

  const { data } = await apiClient.post('/api/analyze', payload);
  return data;
}

export async function fetchAllResults() {
  const { data } = await apiClient.get('/api/results');
  return data;
}

export async function fetchResultById(resultId) {
  const { data } = await apiClient.get(`/api/results/${resultId}`);
  return data;
}

// ---------------------------------------------------------------------------
// History
// ---------------------------------------------------------------------------

export async function fetchAnalysisHistory(params = {}) {
  const { data } = await apiClient.get('/api/history', { params });
  return data;
}

// ---------------------------------------------------------------------------
// Reports & PDF Downloads
// ---------------------------------------------------------------------------

export async function fetchComparisonReport(resultId) {
  const { data } = await apiClient.get(`/api/report/${resultId}`);
  return data;
}

export async function fetchReportsSummary() {
  const { data } = await apiClient.get('/api/reports/summary');
  return data;
}

export async function downloadComparisonReportPdf(resultId) {
  const response = await apiClient.get(`/api/report/${resultId}/pdf`, {
    responseType: 'blob',
  });
  triggerBlobDownload(response.data, `similarity_report_${resultId}.pdf`);
}

export async function downloadSummaryReportPdf() {
  const response = await apiClient.get('/api/reports/summary/pdf', {
    responseType: 'blob',
  });
  triggerBlobDownload(response.data, 'assignment_similarity_summary_report.pdf');
}

// ---------------------------------------------------------------------------
// Settings
// ---------------------------------------------------------------------------

export async function fetchSettings() {
  const { data } = await apiClient.get('/api/settings');
  return data;
}

export async function saveSettings(payload) {
  const { data } = await apiClient.put('/api/settings', payload);
  return data;
}

export default apiClient;
