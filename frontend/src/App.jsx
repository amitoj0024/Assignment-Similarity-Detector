import React, { useEffect, useMemo, useRef, useState } from 'react';
import LandingPage from './components/LandingPage';
import PublicUploadPage from './components/PublicUploadPage';
import {
  analyzeAssignments,
  checkBackendHealth,
  clearAllLogs,
  deleteAssignment,
  downloadComparisonReportPdf,
  downloadSummaryReportPdf,
  fetchAllResults,
  fetchAssignments,
  fetchComparisonReport,
  fetchCurrentUser,
  fetchSettings,
  logoutTeacher,
  uploadAssignmentFiles,
  uploadPastedAssignments,
} from './services/api';
import { SAMPLE_ASSIGNMENTS } from './sampleData';

function countWords(text) {
  if (!text || !text.trim()) return 0;
  const matches = text.match(/[a-zA-Z0-9]+/g);
  return matches ? matches.length : 0;
}

/**
 * Render original student text with highlighted character spans returned
 * by the backend passage matcher (difflib + shared N-gram phrases).
 */
function HighlightedText({ text, highlights }) {
  if (!text) {
    return <span style={{ color: '#9ca3af', fontStyle: 'italic' }}>No text submitted.</span>;
  }
  if (!highlights || highlights.length === 0) {
    return <>{text}</>;
  }

  const sorted = [...highlights]
    .filter((h) => typeof h.start === 'number' && typeof h.end === 'number' && h.end > h.start)
    .sort((a, b) => a.start - b.start);

  const pieces = [];
  let cursor = 0;

  sorted.forEach((span, idx) => {
    const start = Math.max(cursor, span.start);
    const end = Math.min(text.length, span.end);
    if (start > cursor) {
      pieces.push(<React.Fragment key={`plain-${idx}`}>{text.slice(cursor, start)}</React.Fragment>);
    }
    if (end > start) {
      pieces.push(
        <mark key={`mark-${idx}`} className="matched-highlight">
          {text.slice(start, end)}
        </mark>
      );
      cursor = end;
    }
  });

  if (cursor < text.length) {
    pieces.push(<React.Fragment key="tail">{text.slice(cursor)}</React.Fragment>);
  }

  return <>{pieces}</>;
}

/**
 * Circular SVG progress ring for the "Similarity report" card.
 */
function SimilarityDonut({ percentage, category }) {
  const radius = 64;
  const circumference = 2 * Math.PI * radius;
  const clamped = Math.max(0, Math.min(100, Number(percentage) || 0));
  const offset = circumference - (clamped / 100) * circumference;

  let strokeColor = '#554ee6';
  if (category === 'High') strokeColor = '#dc2626';
  else if (category === 'Medium') strokeColor = '#f59e0b';
  else if (clamped === 0) strokeColor = '#e5e7eb';

  return (
    <div className="donut-wrapper" aria-label={`Similarity ${Math.round(clamped)} percent`}>
      <svg className="donut-svg" width="156" height="156" viewBox="0 0 156 156">
        <circle className="donut-track" cx="78" cy="78" r={radius} />
        <circle
          className="donut-progress"
          cx="78"
          cy="78"
          r={radius}
          stroke={strokeColor}
          strokeDasharray={circumference}
          strokeDashoffset={offset}
        />
      </svg>
      <div className="donut-label">{Math.round(clamped)}%</div>
    </div>
  );
}

function renumberStudentLabels(list) {
  return list.map((item, index) => {
    const seqLabel = `Student ${index + 1}`;
    const label = item.customLabel ? item.label : seqLabel;
    return {
      ...item,
      label,
      filename: item.originalFilename || `student_${index + 1}.txt`,
    };
  });
}

export default function App() {
  const [submissions, setSubmissions] = useState([
    {
      localId: 'init-1',
      label: 'Student 1',
      customLabel: false,
      filename: 'student_1.txt',
      originalFilename: '',
      text: '',
      backendId: null,
      dirty: true,
    },
    {
      localId: 'init-2',
      label: 'Student 2',
      customLabel: false,
      filename: 'student_2.txt',
      originalFilename: '',
      text: '',
      backendId: null,
      dirty: true,
    },
  ]);
  const [activeLocalId, setActiveLocalId] = useState('init-1');

  const [results, setResults] = useState([]);
  const [unscored, setUnscored] = useState([]);
  const [selectedResultId, setSelectedResultId] = useState(null);
  const [detailedReport, setDetailedReport] = useState(null);

  const [isUploading, setIsUploading] = useState(false);
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [isClearing, setIsClearing] = useState(false);
  const [isLoadingReport, setIsLoadingReport] = useState(false);
  const [isDownloadingPdf, setIsDownloadingPdf] = useState(false);
  const [backendSettings, setBackendSettings] = useState(null);
  const [errorMessage, setErrorMessage] = useState('');
  const [infoMessage, setInfoMessage] = useState('');
  const [backendStatus, setBackendStatus] = useState('checking');
  const [copiedUploadLink, setCopiedUploadLink] = useState(false);
  const [currentUser, setCurrentUser] = useState(null);
  const basePath = (import.meta.env.BASE_URL || '/').replace(/\/+$/, '');

  const stripBase = (pathname) => {
    if (basePath && pathname.startsWith(basePath)) {
      const stripped = pathname.slice(basePath.length);
      return stripped || '/';
    }
    return pathname || '/';
  };

  const [currentPath, setCurrentPath] = useState(() =>
    typeof window !== 'undefined' ? stripBase(window.location.pathname) : '/'
  );

  const fileInputRef = useRef(null);

  useEffect(() => {
    const onPopState = () => setCurrentPath(stripBase(window.location.pathname));
    window.addEventListener('popstate', onPopState);
    return () => window.removeEventListener('popstate', onPopState);
  }, []);

  const navigateTo = (routePath) => {
    const normalized = routePath.startsWith('/') ? routePath : `/${routePath}`;
    const fullUrl = `${basePath}${normalized}` || '/';
    if (typeof window !== 'undefined' && window.location.pathname !== fullUrl) {
      window.history.pushState({}, '', fullUrl);
    }
    setCurrentPath(normalized);
  };

  const isPublicUploadRoute =
    currentPath === '/submit' || currentPath === '/upload';
  const isDetectorRoute =
    currentPath === '/detector' || currentPath === '/app';
  const isLandingRoute = !isPublicUploadRoute && !isDetectorRoute;

  // Check backend health and hydrate persisted assignments, results, and settings from SQLite.
  useEffect(() => {
    let cancelled = false;

    async function hydrateFromBackend() {
      try {
        await checkBackendHealth();
        if (cancelled) return;
        setBackendStatus('online');

        const [assignmentsResp, resultsResp, settingsResp, meResp] = await Promise.all([
          fetchAssignments().catch(() => null),
          fetchAllResults().catch(() => null),
          fetchSettings().catch(() => null),
          fetchCurrentUser().catch(() => null),
        ]);

        if (cancelled) return;

        if (meResp?.authenticated && meResp.user) {
          setCurrentUser(meResp.user);
        }

        if (settingsResp?.settings) {
          setBackendSettings(settingsResp.settings);
        }

        const storedAssignments = assignmentsResp?.assignments || [];
        if (storedAssignments.length > 0) {
          const hydrated = renumberStudentLabels(
            storedAssignments.map((record, idx) => ({
              localId: `db-${record.id}-${idx}`,
              label: '',
              customLabel: false,
              filename: record.filename,
              originalFilename: record.filename,
              text: record.extracted_text || '',
              backendId: record.id,
              dirty: false,
            }))
          );

          // Re-hydration also runs when returning from /submit. Never overwrite
          // tabs the teacher has typed into or pasted but not yet analyzed.
          // Empty placeholder tabs are not real edits and can be replaced safely.
          const unsaved = submissions.filter(
            (item) => item.dirty && (item.text || '').trim().length > 0
          );
          if (unsaved.length > 0) {
            const knownBackendIds = new Set(
              submissions.map((item) => item.backendId).filter(Boolean)
            );
            const fresh = hydrated.filter((item) => !knownBackendIds.has(item.backendId));
            const merged = renumberStudentLabels([...unsaved, ...fresh]);
            setSubmissions(merged);
            setActiveLocalId((currentId) =>
              merged.some((item) => item.localId === currentId)
                ? currentId
                : merged[0].localId
            );
          } else {
            setSubmissions(hydrated);
            setActiveLocalId(hydrated[0].localId);
          }
        }

        const storedResults = resultsResp?.results || [];
        if (storedResults.length > 0) {
          setResults(storedResults);
          setSelectedResultId(storedResults[0].id);
        }
      } catch {
        if (!cancelled) {
          setBackendStatus('offline');
        }
      }
    }

    hydrateFromBackend();
    return () => {
      cancelled = true;
    };
  }, [currentPath]);

  const activeSubmission = useMemo(
    () => submissions.find((s) => s.localId === activeLocalId) || submissions[0],
    [submissions, activeLocalId]
  );

  const labelByBackendId = useMemo(() => {
    const map = {};
    submissions.forEach((item) => {
      if (item.backendId) {
        map[item.backendId] = item.label;
      }
    });
    return map;
  }, [submissions]);

  const getStudentDisplayName = (assignmentId, fallbackFilename) =>
    labelByBackendId[assignmentId] || fallbackFilename;

  const selectedResult = useMemo(
    () => results.find((r) => r.id === selectedResultId) || results[0] || null,
    [results, selectedResultId]
  );

  const selectedResultRef = useRef(selectedResult);
  selectedResultRef.current = selectedResult;

  const effectiveMinWords =
    backendSettings?.min_words > 0 ? backendSettings.min_words : 12;

  // Fetch detailed report from GET /api/report/<id> whenever teacher selects a pair.
  useEffect(() => {
    if (!selectedResultId) {
      setDetailedReport(null);
      return;
    }

    let cancelled = false;
    setDetailedReport(null);
    setIsLoadingReport(true);
    fetchComparisonReport(selectedResultId)
      .then((data) => {
        if (!cancelled) {
          setDetailedReport(data.report);
        }
      })
      .catch(() => {
        // Fallback to inline analyze payload if report request fails momentarily.
        if (!cancelled && selectedResultRef.current) {
          setDetailedReport(selectedResultRef.current);
        }
      })
      .finally(() => {
        if (!cancelled) setIsLoadingReport(false);
      });

    return () => {
      cancelled = true;
    };
  }, [selectedResultId]);

  const handleTextChange = (newText) => {
    setSubmissions((prev) =>
      prev.map((item) =>
        item.localId === activeSubmission.localId
          ? { ...item, text: newText, dirty: true }
          : item
      )
    );
  };

  const handleLabelChange = (newLabel) => {
    setSubmissions((prev) =>
      prev.map((item) =>
        item.localId === activeSubmission.localId
          ? { ...item, label: newLabel, customLabel: newLabel.trim().length > 0 }
          : item
      )
    );
  };

  const handleAddTab = () => {
    const newId = `tab-${Date.now()}`;
    const nextItem = {
      localId: newId,
      label: `Student ${submissions.length + 1}`,
      customLabel: false,
      filename: `student_${submissions.length + 1}.txt`,
      originalFilename: '',
      text: '',
      backendId: null,
      dirty: true,
    };
    setSubmissions((prev) => renumberStudentLabels([...prev, nextItem]));
    setActiveLocalId(newId);
  };

  const handleRemoveTab = async (e, targetLocalId) => {
    e.stopPropagation();
    if (submissions.length <= 1) return;

    const target = submissions.find((s) => s.localId === targetLocalId);
    if (target?.backendId) {
      try {
        await deleteAssignment(target.backendId);
        const refreshed = await fetchAllResults().catch(() => null);
        if (refreshed?.results) {
          setResults(refreshed.results);
          setSelectedResultId(refreshed.results[0]?.id ?? null);
        }
      } catch (err) {
        setErrorMessage(err.message || 'Could not delete assignment from backend.');
        return;
      }
    }

    setSubmissions((prev) => {
      if (prev.length <= 1) return prev;
      const remaining = renumberStudentLabels(
        prev.filter((s) => s.localId !== targetLocalId)
      );
      if (activeLocalId === targetLocalId && remaining.length > 0) {
        setActiveLocalId(remaining[0].localId);
      }
      return remaining;
    });
  };

  /**
   * Upload real .pdf, .docx, or .txt files directly to POST /api/upload.
   */
  const handleFileUpload = async (event) => {
    const files = event.target.files;
    if (!files || files.length === 0) return;

    setErrorMessage('');
    setInfoMessage('');
    setIsUploading(true);

    try {
      const response = await uploadAssignmentFiles(files);
      const uploadedItems = (response.assignments || []).map((record, idx) => ({
        localId: `db-${record.id}-${Date.now()}-${idx}`,
        label: '',
        customLabel: false,
        filename: record.filename,
        originalFilename: record.filename,
        text: record.extracted_text,
        backendId: record.id,
        dirty: false,
      }));

      if (uploadedItems.length > 0) {
        // Keep only non-empty tabs when appending new uploads so tabs start at Student 1, Student 2...
        const nonEmptyExisting = submissions.filter((s) => s.text.trim().length > 0);
        const nextList = renumberStudentLabels([...nonEmptyExisting, ...uploadedItems]);

        setSubmissions(nextList);
        setActiveLocalId(uploadedItems[0].localId);
        setBackendStatus('online');
      }

      if (response.errors && response.errors.length > 0) {
        const failedSummary = response.errors
          .map((err) => `${err.filename}: ${err.error}`)
          .join(' | ');
        setErrorMessage(`Some files were skipped — ${failedSummary}`);
      } else {
        setInfoMessage(
          `Extracted text from ${uploadedItems.length} file(s). Click "Check similarity" to compare.`
        );
      }
    } catch (err) {
      setErrorMessage(err.message || 'File upload failed.');
    } finally {
      setIsUploading(false);
      if (fileInputRef.current) {
        fileInputRef.current.value = '';
      }
    }
  };

  /**
   * Persist any new/edited submissions and run POST /api/analyze on the Flask backend.
   */
  const runAnalysisForList = async (itemsToAnalyze) => {
    if (itemsToAnalyze.length < 2) {
      setErrorMessage('Add or upload at least 2 student assignments to compare.');
      return;
    }

    setErrorMessage('');
    setInfoMessage('');
    setIsAnalyzing(true);
    // Old pairs belong to the previous set of submissions; don't show them
    // while a new analysis is running.
    setResults([]);
    setUnscored([]);
    setSelectedResultId(null);
    setDetailedReport(null);

    try {
      const syncedList = [...itemsToAnalyze];
      const unsyncedIndices = [];
      const unsyncedPayloads = [];

      syncedList.forEach((item, idx) => {
        if (!item.backendId || item.dirty) {
          unsyncedIndices.push(idx);
          unsyncedPayloads.push(item);
        }
      });

      if (unsyncedPayloads.length > 0) {
        // Delete previous backend copies for edited assignments so SQLite never accumulates duplicates.
        const staleIds = unsyncedPayloads
          .map((item) => item.backendId)
          .filter(Boolean);
        if (staleIds.length > 0) {
          await Promise.all(
            staleIds.map((oldId) => deleteAssignment(oldId).catch(() => null))
          );
        }

        const uploadResp = await uploadPastedAssignments(unsyncedPayloads);
        const savedQueue = [...(uploadResp.assignments || [])];
        const failedNames = new Set(
          (uploadResp.errors || []).map((e) => String(e.filename || '').toLowerCase())
        );

        unsyncedIndices.forEach((targetIndex) => {
          const item = syncedList[targetIndex];
          if (failedNames.has(String(item.filename || '').toLowerCase())) {
            syncedList[targetIndex] = { ...item, backendId: null, dirty: true };
            return;
          }
          const matchedIdx = savedQueue.findIndex(
            (saved) => saved.filename.toLowerCase() === String(item.filename || '').toLowerCase()
          );
          const saved =
            matchedIdx !== -1 ? savedQueue.splice(matchedIdx, 1)[0] : savedQueue.shift();
          if (saved) {
            syncedList[targetIndex] = {
              ...item,
              filename: saved.filename,
              backendId: saved.id,
              dirty: false,
            };
          }
        });

        setSubmissions(syncedList);

        if (uploadResp.errors && uploadResp.errors.length > 0) {
          const failedSummary = uploadResp.errors
            .map((err) => `${err.filename || 'item'}: ${err.error}`)
            .join(' | ');
          setErrorMessage(`Some submissions were skipped — ${failedSummary}`);
        }
      }

      const ids = syncedList.map((item) => item.backendId).filter(Boolean);
      const analysisResp = await analyzeAssignments(ids, {
        minWords: effectiveMinWords,
        passageThreshold: backendSettings?.passage_threshold ?? 0.55,
        highThreshold: backendSettings?.high_threshold,
        mediumThreshold: backendSettings?.medium_threshold,
      });

      const ranked = analysisResp.results || [];
      setResults(ranked);
      setUnscored(analysisResp.unscored_assignments || []);
      setBackendStatus('online');

      if (ranked.length > 0) {
        setSelectedResultId(ranked[0].id);
        setDetailedReport(ranked[0]);
      } else {
        setSelectedResultId(null);
        setDetailedReport(null);
        setInfoMessage(
          `At least 2 assignments with ${effectiveMinWords} or more words are needed to compute similarity scores.`
        );
      }
    } catch (err) {
      setErrorMessage(
        err.message || 'Could not reach the backend API. Make sure Flask is running on port 5001.'
      );
    } finally {
      setIsAnalyzing(false);
    }
  };

  const handleCheckSimilarity = () => {
    runAnalysisForList(submissions);
  };

  const handleTrySample = () => {
    const freshSample = SAMPLE_ASSIGNMENTS.map((item) => ({ ...item }));
    setSubmissions(freshSample);
    setActiveLocalId(freshSample[0].localId);
    runAnalysisForList(freshSample);
  };

  /**
   * Clear uploaded assignments, similarity results, and SQLite logs in one click.
   */
  const handleClearLogs = async () => {
    setErrorMessage('');
    setInfoMessage('');
    setIsClearing(true);

    try {
      await clearAllLogs();
      const freshId1 = `init-${Date.now()}-1`;
      const freshId2 = `init-${Date.now()}-2`;
      setSubmissions([
        {
          localId: freshId1,
          label: 'Student 1',
          customLabel: false,
          filename: 'student_1.txt',
          originalFilename: '',
          text: '',
          backendId: null,
          dirty: true,
        },
        {
          localId: freshId2,
          label: 'Student 2',
          customLabel: false,
          filename: 'student_2.txt',
          originalFilename: '',
          text: '',
          backendId: null,
          dirty: true,
        },
      ]);
      setActiveLocalId(freshId1);
      setResults([]);
      setUnscored([]);
      setSelectedResultId(null);
      setDetailedReport(null);
      if (fileInputRef.current) {
        fileInputRef.current.value = '';
      }
      setInfoMessage('Cleared all uploaded files and similarity logs.');
    } catch (err) {
      setErrorMessage(err.message || 'Could not clear backend logs.');
    } finally {
      setIsClearing(false);
    }
  };

  const reportToShow = detailedReport || selectedResult;

  const handleDownloadComparisonPdf = async () => {
    if (!reportToShow?.id) return;
    setErrorMessage('');
    setIsDownloadingPdf(true);
    try {
      await downloadComparisonReportPdf(reportToShow.id);
    } catch (err) {
      setErrorMessage(err.message || 'Failed to download PDF report.');
    } finally {
      setIsDownloadingPdf(false);
    }
  };

  const handleDownloadSummaryPdf = async () => {
    setErrorMessage('');
    setIsDownloadingPdf(true);
    try {
      await downloadSummaryReportPdf();
    } catch (err) {
      setErrorMessage(err.message || 'Failed to download summary PDF.');
    } finally {
      setIsDownloadingPdf(false);
    }
  };

  const badgeClass =
    reportToShow?.similarity_category === 'High'
      ? 'badge-high'
      : reportToShow?.similarity_category === 'Medium'
      ? 'badge-medium'
      : 'badge-low';

  const handleCopyUploadLink = async () => {
    const url = `${window.location.origin}${basePath}/submit`;
    try {
      await navigator.clipboard.writeText(url);
      setCopiedUploadLink(true);
      setTimeout(() => setCopiedUploadLink(false), 2500);
    } catch {
      setInfoMessage(`Share this link so anyone can upload documents: ${url}`);
    }
  };

  const handleLogout = async () => {
    try {
      await logoutTeacher();
    } catch {
      // Clear local user state even if session already expired
    }
    setCurrentUser(null);
    navigateTo('/');
  };

  if (isLandingRoute) {
    return (
      <LandingPage
        currentUser={currentUser}
        onAuthSuccess={(user) => setCurrentUser(user)}
        onOpenDetector={() => navigateTo('/detector')}
        onOpenPublicUpload={() => navigateTo('/submit')}
      />
    );
  }

  if (isPublicUploadRoute) {
    return (
      <PublicUploadPage
        backendStatus={backendStatus}
        maxFileSizeMb={backendSettings?.max_file_size_mb ?? 5}
        onOpenHome={() => navigateTo('/')}
        onOpenDashboard={() => navigateTo('/detector')}
      />
    );
  }

  return (
    <div>
      {/* Top Navbar */}
      <header className="navbar">
        <div className="navbar-inner">
          <a
            href={`${basePath}/`}
            className="brand"
            onClick={(e) => {
              e.preventDefault();
              navigateTo('/');
            }}
          >
            Similix
          </a>
          <nav className="nav-links" aria-label="Primary navigation">
            <a
              href={`${basePath}/`}
              onClick={(e) => {
                e.preventDefault();
                navigateTo('/');
              }}
            >
              Home
            </a>
            <a href="#detector">Detector</a>
            <a href="#how-it-works">How it works</a>
            <a
              href={`${basePath}/submit`}
              onClick={(e) => {
                e.preventDefault();
                navigateTo('/submit');
              }}
            >
              Public Upload
            </a>
            <button
              type="button"
              className="btn-secondary"
              style={{ padding: '6px 12px', fontSize: '0.82rem' }}
              onClick={handleCopyUploadLink}
              title="Copy shareable link where anyone can upload their document"
            >
              {copiedUploadLink ? 'Upload link copied!' : 'Share upload link'}
            </button>
            {currentUser && (
              <button
                type="button"
                className="btn-secondary"
                style={{ padding: '6px 12px', fontSize: '0.82rem' }}
                onClick={handleLogout}
                title={`Signed in as ${currentUser.email}`}
              >
                Log out
              </button>
            )}
            <span
              className={`status-dot ${backendStatus}`}
              title={`Backend API is ${backendStatus}`}
            >
              {backendStatus === 'online'
                ? 'API Connected'
                : backendStatus === 'offline'
                ? 'API Offline'
                : 'Connecting...'}
            </span>
          </nav>
        </div>
      </header>

      {/* Main Detector Workspace */}
      <main id="detector" className="detector-section">
        <div className="container">
          <div className="hero-header">
            <h1>Similarity Detector for Assignments</h1>
            <p>Upload or paste student work and find copied passages in one click.</p>
          </div>

          <div className="workspace-grid">
            {/* Left Card: Tabs + Text Editor + File Upload */}
            <section className="card" aria-label="Student assignments input">
              <div className="tabs-row" role="tablist">
                {submissions.map((item) => {
                  const isActive = item.localId === activeSubmission?.localId;
                  return (
                    <div
                      key={item.localId}
                      className={`tab-pill ${isActive ? 'active' : ''}`}
                      title={item.originalFilename ? `${item.label} (${item.originalFilename})` : item.label}
                    >
                      <button
                        type="button"
                        role="tab"
                        aria-selected={isActive}
                        onClick={() => setActiveLocalId(item.localId)}
                        style={{
                          background: 'transparent',
                          border: 'none',
                          color: 'inherit',
                          font: 'inherit',
                          padding: 0,
                          cursor: 'pointer',
                        }}
                      >
                        {item.label}
                      </button>
                      {submissions.length > 1 && (
                        <button
                          type="button"
                          className="tab-remove"
                          title={`Remove ${item.label}`}
                          aria-label={`Remove ${item.label}`}
                          onClick={(e) => handleRemoveTab(e, item.localId)}
                          style={{
                            background: 'transparent',
                            border: 'none',
                            color: 'inherit',
                            padding: 0,
                            cursor: 'pointer',
                          }}
                        >
                          ×
                        </button>
                      )}
                    </div>
                  );
                })}
                <button type="button" className="tab-add" onClick={handleAddTab}>
                  + Add
                </button>
              </div>

              <div className="editor-header">
                <label htmlFor="assignment-textarea" className="editor-label">
                  Original text
                  {activeSubmission?.originalFilename && (
                    <span style={{ fontWeight: 400, color: '#6b7280', marginLeft: 8 }}>
                      · {activeSubmission.originalFilename}
                    </span>
                  )}
                </label>
                <input
                  type="text"
                  className="filename-input"
                  value={activeSubmission?.label || ''}
                  onChange={(e) => handleLabelChange(e.target.value)}
                  aria-label="Student label"
                  title="Edit student label"
                />
              </div>

              <textarea
                id="assignment-textarea"
                className="text-editor"
                placeholder="Paste a student's assignment here, upload PDF/DOCX/TXT files below, or click 'Try a sample'..."
                value={activeSubmission?.text || ''}
                onChange={(e) => handleTextChange(e.target.value)}
              />

              <div className="editor-toolbar">
                <span className="word-count">
                  {countWords(activeSubmission?.text || '')} words
                </span>

                <label className="upload-control">
                  <span>Upload .pdf, .docx, .txt</span>
                  <input
                    ref={fileInputRef}
                    type="file"
                    className="upload-input"
                    accept=".pdf,.docx,.txt"
                    multiple
                    disabled={isUploading || isAnalyzing}
                    onChange={handleFileUpload}
                  />
                </label>

                <button
                  type="button"
                  className="btn-secondary"
                  onClick={handleTrySample}
                  disabled={isAnalyzing || isUploading}
                >
                  Try a sample
                </button>
              </div>

              <div className="action-row">
                <button
                  type="button"
                  className="btn-primary"
                  onClick={handleCheckSimilarity}
                  disabled={isAnalyzing || isUploading || isClearing}
                >
                  {isAnalyzing
                    ? 'Checking similarity...'
                    : isUploading
                    ? 'Extracting files...'
                    : 'Check similarity'}
                </button>
                <button
                  type="button"
                  className="btn-danger-outline"
                  onClick={handleClearLogs}
                  disabled={isAnalyzing || isUploading || isClearing}
                >
                  {isClearing ? 'Clearing...' : 'Clear logs'}
                </button>
              </div>

              {errorMessage && (
                <div className="alert-banner alert-error" role="alert">
                  {errorMessage}
                </div>
              )}
              {infoMessage && (
                <div className="alert-banner alert-info" role="status">
                  {infoMessage}
                </div>
              )}
            </section>

            {/* Right Card: Circular Similarity Report Gauge */}
            <aside className="card report-card" aria-label="Similarity report summary">
              <h2>Similarity report</h2>

              <SimilarityDonut
                percentage={reportToShow ? reportToShow.similarity_percentage : 0}
                category={reportToShow?.similarity_category || 'Low'}
              />

              {reportToShow ? (
                <>
                  <p className="selected-pair-name">
                    {getStudentDisplayName(reportToShow.assignment_a_id, reportToShow.assignment_a)} and{' '}
                    {getStudentDisplayName(reportToShow.assignment_b_id, reportToShow.assignment_b)}
                  </p>
                  <span className={`category-badge ${badgeClass}`}>
                    {reportToShow.similarity_category} indicator
                  </span>
                  <p className="metrics-mini">
                    TF-IDF: {reportToShow.tfidf_percentage}% · N-gram:{' '}
                    {reportToShow.ngram_percentage}%
                  </p>
                  {reportToShow.id && (
                    <button
                      type="button"
                      className="btn-secondary"
                      style={{ marginTop: 10 }}
                      onClick={handleDownloadComparisonPdf}
                      disabled={isDownloadingPdf}
                    >
                      {isDownloadingPdf ? 'Generating PDF...' : 'Download PDF report'}
                    </button>
                  )}
                </>
              ) : (
                <p className="report-empty-hint">
                  Upload assignments or click <strong>Try a sample</strong> to generate a
                  ranked similarity report.
                </p>
              )}

              {unscored.length > 0 && (
                <p className="unscored-note">
                  Not scored (empty or under {effectiveMinWords} words):{' '}
                  {unscored.map((u) => getStudentDisplayName(u.id, u.filename)).join(', ')}
                </p>
              )}
            </aside>
          </div>

          {/* Full-width Ranked Pairs & Side-by-Side Passage Comparison */}
          {results.length > 0 && (
            <section className="card pairs-card" aria-label="Ranked similarity pairs">
              <div className="pairs-card-header">
                <h2>All pairs, most similar first</h2>
                <div className="pairs-card-actions">
                  <span className="disclaimer-inline">
                    Indicators for teacher review — not definitive proof of plagiarism.
                  </span>
                  <button
                    type="button"
                    className="btn-secondary btn-sm"
                    onClick={handleDownloadSummaryPdf}
                    disabled={isDownloadingPdf}
                  >
                    {isDownloadingPdf ? 'Generating...' : 'Summary PDF'}
                  </button>
                  <button
                    type="button"
                    className="btn-danger-outline btn-sm"
                    onClick={handleClearLogs}
                    disabled={isClearing}
                  >
                    {isClearing ? 'Clearing...' : 'Clear logs'}
                  </button>
                </div>
              </div>

              <div className="pairs-list">
                {results.map((pair) => {
                  const isSelected = pair.id === selectedResultId;
                  return (
                    <button
                      key={pair.id}
                      type="button"
                      className={`pair-row ${isSelected ? 'selected' : ''}`}
                      onClick={() => setSelectedResultId(pair.id)}
                    >
                      <span>
                        {getStudentDisplayName(pair.assignment_a_id, pair.assignment_a)} +{' '}
                        {getStudentDisplayName(pair.assignment_b_id, pair.assignment_b)}
                      </span>
                      <span className="pair-row-right">
                        <span
                          className={`category-badge ${
                            pair.similarity_category === 'High'
                              ? 'badge-high'
                              : pair.similarity_category === 'Medium'
                              ? 'badge-medium'
                              : 'badge-low'
                          }`}
                          style={{ marginBottom: 0 }}
                        >
                          {pair.similarity_category}
                        </span>
                        <span className="pair-score-pct">
                          {Math.round(pair.similarity_percentage)}%
                        </span>
                      </span>
                    </button>
                  );
                })}
              </div>

              {/* Side-by-side Original Text with Highlighted Matching Sections */}
              {reportToShow && (
                <>
                  <div className="comparison-grid">
                    <div className="doc-box">
                      <h3 className="doc-box-title">
                        {getStudentDisplayName(reportToShow.assignment_a_id, reportToShow.assignment_a)}
                      </h3>
                      <p className="doc-box-text">
                        {isLoadingReport ? (
                          'Loading detailed report...'
                        ) : (
                          <HighlightedText
                            text={reportToShow.assignment_a_text}
                            highlights={reportToShow.highlights?.assignment_a_highlights}
                          />
                        )}
                      </p>
                    </div>
                    <div className="doc-box">
                      <h3 className="doc-box-title">
                        {getStudentDisplayName(reportToShow.assignment_b_id, reportToShow.assignment_b)}
                      </h3>
                      <p className="doc-box-text">
                        {isLoadingReport ? (
                          'Loading detailed report...'
                        ) : (
                          <HighlightedText
                            text={reportToShow.assignment_b_text}
                            highlights={reportToShow.highlights?.assignment_b_highlights}
                          />
                        )}
                      </p>
                    </div>
                  </div>

                  {reportToShow.matched_passages &&
                    reportToShow.matched_passages.length > 0 && (
                      <div className="passages-breakdown">
                        <h3>
                          Matching passages ({reportToShow.matched_passages.length})
                        </h3>
                        {reportToShow.matched_passages.map((mp, index) => (
                          <div key={mp.id || index} className="passage-item">
                            <div>
                              <strong>
                                {getStudentDisplayName(
                                  reportToShow.assignment_a_id,
                                  reportToShow.assignment_a
                                )}
                                :
                              </strong>{' '}
                              {mp.passage_a}
                            </div>
                            <div>
                              <strong>
                                {getStudentDisplayName(
                                  reportToShow.assignment_b_id,
                                  reportToShow.assignment_b
                                )}
                                :
                              </strong>{' '}
                              {mp.passage_b}
                            </div>
                            <span className="passage-score-tag">
                              {mp.similarity_percentage}% match
                            </span>
                          </div>
                        ))}
                      </div>
                    )}
                </>
              )}
            </section>
          )}
        </div>
      </main>

      {/* How It Works */}
      <section className="info-section">
        <div className="container">
          <div id="how-it-works">
            <h2>How it works</h2>
            <div className="steps-grid">
              <div className="step-card">
                <h3>1. Add work</h3>
                <p>Upload PDF, DOCX, or TXT files or paste each student submission.</p>
              </div>
              <div className="step-card">
                <h3>2. Compare</h3>
                <p>
                  Every unique pair is checked using TF-IDF cosine similarity and shared
                  4-word phrases.
                </p>
              </div>
              <div className="step-card">
                <h3>3. Review</h3>
                <p>Open any pair to inspect side-by-side highlighted matching passages.</p>
              </div>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
