import React, { useRef, useState } from 'react';
import { uploadAssignmentFiles } from '../services/api';

const ALLOWED_EXTENSIONS = ['pdf', 'docx', 'txt'];

function formatBytes(bytes) {
  if (!bytes || bytes < 1024) return `${bytes || 0} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function getExtension(filename) {
  if (!filename || !filename.includes('.')) return '';
  return filename.split('.').pop().toLowerCase();
}

export default function PublicUploadPage({
  onOpenHome,
  onOpenDashboard,
  backendStatus,
  maxFileSizeMb = 5,
}) {
  const maxFileSizeBytes = (Math.max(1, Number(maxFileSizeMb) || 5)) * 1024 * 1024;
  const [studentName, setStudentName] = useState('');
  const [queuedFiles, setQueuedFiles] = useState([]);
  const [isDragging, setIsDragging] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [uploadedRecords, setUploadedRecords] = useState([]);
  const [errorMessage, setErrorMessage] = useState('');
  const [copiedLink, setCopiedLink] = useState(false);

  const fileInputRef = useRef(null);

  const basePath = (import.meta.env.BASE_URL || '/').replace(/\/+$/, '');
  const shareUrl =
    typeof window !== 'undefined'
      ? `${window.location.origin}${basePath}/submit`
      : '/submit';

  const addFiles = (incoming) => {
    if (isUploading) return;
    setErrorMessage('');
    const valid = [];
    const rejected = [];

    Array.from(incoming || []).forEach((file) => {
      const ext = getExtension(file.name);
      if (!ALLOWED_EXTENSIONS.includes(ext)) {
        rejected.push(`${file.name} (unsupported type)`);
        return;
      }
      if (file.size === 0) {
        rejected.push(`${file.name} (empty file)`);
        return;
      }
      if (file.size > maxFileSizeBytes) {
        rejected.push(`${file.name} (exceeds ${maxFileSizeMb} MB limit)`);
        return;
      }
      valid.push(file);
    });

    if (rejected.length > 0) {
      setErrorMessage(
        `Skipped invalid file(s): ${rejected.join(', ')}. Allowed: PDF, DOCX, TXT up to ${maxFileSizeMb} MB each.`
      );
    }

    if (valid.length > 0) {
      setQueuedFiles((prev) => [...prev, ...valid]);
    }
  };

  const handleDrop = (event) => {
    event.preventDefault();
    setIsDragging(false);
    if (isUploading) return;
    addFiles(event.dataTransfer.files);
  };

  const handleRemoveQueued = (index) => {
    setQueuedFiles((prev) => prev.filter((_, idx) => idx !== index));
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    if (queuedFiles.length === 0) {
      setErrorMessage('Please select at least one PDF, DOCX, or TXT document to upload.');
      return;
    }

    setErrorMessage('');
    setIsUploading(true);
    setUploadProgress(0);

    try {
      const prefix = studentName.trim().replace(/[^a-zA-Z0-9_-]+/g, '_');
      const filesToSend = queuedFiles.map((file) => {
        if (!prefix) return file;
        return new File([file], `${prefix}_${file.name}`, { type: file.type });
      });

      const response = await uploadAssignmentFiles(filesToSend, (pct) => {
        setUploadProgress(pct);
      });

      setUploadedRecords((prev) => [...(response.assignments || []), ...prev]);
      setQueuedFiles([]);
      setStudentName('');
      if (fileInputRef.current) {
        fileInputRef.current.value = '';
      }

      if (response.errors && response.errors.length > 0) {
        setErrorMessage(
          response.errors.map((err) => `${err.filename}: ${err.error}`).join(' | ')
        );
      }
    } catch (err) {
      setErrorMessage(err.message || 'Upload failed. Please try again.');
    } finally {
      setIsUploading(false);
    }
  };

  const handleCopyShareLink = async () => {
    try {
      await navigator.clipboard.writeText(shareUrl);
      setCopiedLink(true);
      setTimeout(() => setCopiedLink(false), 2500);
    } catch {
      setCopiedLink(false);
      setErrorMessage(`Clipboard unavailable. Share this link instead: ${shareUrl}`);
    }
  };

  return (
    <div>
      <header className="navbar">
        <div className="navbar-inner">
          <a
            href={`${basePath}/`}
            className="brand"
            onClick={(e) => {
              e.preventDefault();
              if (onOpenHome) onOpenHome();
              else onOpenDashboard();
            }}
          >
            Similix
          </a>
          <nav className="nav-links" aria-label="Primary navigation">
            <a
              href={`${basePath}/detector`}
              onClick={(e) => {
                e.preventDefault();
                onOpenDashboard();
              }}
            >
              Teacher Detector
            </a>
            <button
              type="button"
              className="btn-secondary"
              style={{ padding: '6px 12px', fontSize: '0.82rem' }}
              onClick={handleCopyShareLink}
            >
              {copiedLink ? 'Upload link copied!' : 'Copy upload link'}
            </button>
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

      <main className="detector-section" style={{ minHeight: 'calc(100vh - 60px)' }}>
        <div className="container" style={{ maxWidth: 680 }}>
          <div className="hero-header">
            <h1>Submit Your Assignment</h1>
            <p>
              Anyone with this link can upload PDF, DOCX, or TXT documents directly for
              similarity review.
            </p>
          </div>

          <section className="card" aria-label="Public document upload form">
            <form onSubmit={handleSubmit}>
              <div style={{ marginBottom: 16 }}>
                <label
                  htmlFor="student-name-input"
                  className="editor-label"
                  style={{ display: 'block', marginBottom: 6 }}
                >
                  Your Name or Student ID (optional)
                </label>
                <input
                  id="student-name-input"
                  type="text"
                  className="filename-input"
                  style={{ width: '100%', padding: '10px 12px', fontSize: '0.95rem' }}
                  placeholder="e.g., Asha_CS101"
                  value={studentName}
                  onChange={(e) => setStudentName(e.target.value)}
                  disabled={isUploading}
                />
              </div>

              <div
                onDragOver={(e) => {
                  e.preventDefault();
                  if (!isUploading) setIsDragging(true);
                }}
                onDragLeave={() => setIsDragging(false)}
                onDrop={handleDrop}
                onClick={() => {
                  if (!isUploading) fileInputRef.current?.click();
                }}
                role="button"
                tabIndex={isUploading ? -1 : 0}
                aria-disabled={isUploading}
                onKeyDown={(e) => {
                  if (!isUploading && (e.key === 'Enter' || e.key === ' ')) {
                    e.preventDefault();
                    fileInputRef.current?.click();
                  }
                }}
                style={{
                  border: `2px dashed ${isDragging ? '#4f46e5' : '#cbd5e1'}`,
                  background: isDragging ? '#eef2ff' : '#f8fafc',
                  borderRadius: 12,
                  padding: '32px 20px',
                  textAlign: 'center',
                  cursor: isUploading ? 'not-allowed' : 'pointer',
                  opacity: isUploading ? 0.65 : 1,
                  transition: 'all 0.15s ease',
                  marginBottom: 16,
                }}
              >
                <p style={{ margin: '0 0 6px', fontWeight: 600, color: '#1e293b' }}>
                  Drag &amp; drop your document here, or click to browse
                </p>
                <p style={{ margin: 0, fontSize: '0.85rem', color: '#64748b' }}>
                  Supports PDF, DOCX, and TXT files (multiple files allowed)
                </p>
                <input
                  ref={fileInputRef}
                  type="file"
                  accept=".pdf,.docx,.txt"
                  multiple
                  style={{ display: 'none' }}
                  onChange={(e) => addFiles(e.target.files)}
                  disabled={isUploading}
                />
              </div>

              {queuedFiles.length > 0 && (
                <div style={{ marginBottom: 16 }}>
                  <p
                    style={{
                      margin: '0 0 8px',
                      fontSize: '0.85rem',
                      fontWeight: 600,
                      color: '#334155',
                    }}
                  >
                    Ready to upload ({queuedFiles.length})
                  </p>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                    {queuedFiles.map((file, index) => (
                      <div
                        key={`${file.name}-${index}`}
                        style={{
                          display: 'flex',
                          alignItems: 'center',
                          justifyContent: 'space-between',
                          padding: '8px 12px',
                          background: '#f8fafc',
                          border: '1px solid #e2e8f0',
                          borderRadius: 8,
                          fontSize: '0.9rem',
                        }}
                      >
                        <span>
                          <strong>{file.name}</strong>{' '}
                          <span style={{ color: '#64748b' }}>({formatBytes(file.size)})</span>
                        </span>
                        <button
                          type="button"
                          onClick={() => handleRemoveQueued(index)}
                          disabled={isUploading}
                          style={{
                            border: 'none',
                            background: 'transparent',
                            color: '#dc2626',
                            cursor: 'pointer',
                            fontWeight: 600,
                          }}
                        >
                          Remove
                        </button>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {isUploading && (
                <div style={{ marginBottom: 16 }}>
                  <div
                    style={{
                      height: 8,
                      background: '#e2e8f0',
                      borderRadius: 999,
                      overflow: 'hidden',
                    }}
                  >
                    <div
                      style={{
                        width: `${uploadProgress}%`,
                        height: '100%',
                        background: '#4f46e5',
                        transition: 'width 0.15s ease',
                      }}
                    />
                  </div>
                  <p style={{ margin: '6px 0 0', fontSize: '0.8rem', color: '#64748b' }}>
                    Uploading and extracting text... {uploadProgress}%
                  </p>
                </div>
              )}

              <div className="action-row">
                <button
                  type="submit"
                  className="btn-primary"
                  disabled={isUploading || queuedFiles.length === 0}
                >
                  {isUploading ? 'Uploading...' : 'Submit document'}
                </button>
                <button
                  type="button"
                  className="btn-secondary"
                  onClick={onOpenDashboard}
                  disabled={isUploading}
                >
                  Open similarity detector
                </button>
              </div>
            </form>

            {errorMessage && (
              <div className="alert-banner alert-error" role="alert">
                {errorMessage}
              </div>
            )}

            {uploadedRecords.length > 0 && (
              <div
                className="alert-banner alert-info"
                role="status"
                style={{ marginTop: 16, textAlign: 'left' }}
              >
                <strong>Uploaded successfully!</strong> Your document has been saved and is ready
                for similarity analysis:
                <ul style={{ margin: '8px 0 0', paddingLeft: 18 }}>
                  {uploadedRecords.map((rec) => (
                    <li key={rec.id}>
                      {rec.filename} ({rec.word_count ?? 0} words extracted)
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </section>
        </div>
      </main>
    </div>
  );
}
