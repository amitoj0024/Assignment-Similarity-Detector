import React, { useState } from 'react';
import { loginTeacher, registerTeacher } from '../services/api';
import '../styles/landing.css';

export default function LandingPage({
  onOpenDetector,
  onOpenPublicUpload,
  currentUser,
  onAuthSuccess,
}) {
  const [authModalOpen, setAuthModalOpen] = useState(false);
  const [authMode, setAuthMode] = useState('login');
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [authError, setAuthError] = useState('');
  const [authLoading, setAuthLoading] = useState(false);

  const handleAuthSubmit = async (event) => {
    event.preventDefault();
    setAuthError('');
    setAuthLoading(true);
    try {
      const resp =
        authMode === 'register'
          ? await registerTeacher({ name, email, password })
          : await loginTeacher({ email, password });

      if (onAuthSuccess) {
        onAuthSuccess(resp.user);
      }
      setAuthModalOpen(false);
      setName('');
      setEmail('');
      setPassword('');
      onOpenDetector();
    } catch (err) {
      setAuthError(err.message || 'Authentication failed. Please try again.');
    } finally {
      setAuthLoading(false);
    }
  };

  return (
    <div className="landing-root">
      {/* Hero + Navbar */}
      <div className="landing-hero-wrapper">
        <div className="landing-container">
          <header className="landing-nav">
            <a
              href="#top"
              className="landing-brand"
              onClick={(e) => {
                e.preventDefault();
                window.scrollTo({ top: 0, behavior: 'smooth' });
              }}
            >
              <span className="landing-brand-icon" aria-hidden="true">
                <svg width="28" height="20" viewBox="0 0 28 20" fill="none">
                  <circle cx="10" cy="10" r="7.5" stroke="#FDE073" strokeWidth="2.1" />
                  <circle cx="18" cy="10" r="7.5" stroke="#F79D65" strokeWidth="2.1" />
                </svg>
              </span>
              <span>SIMILIX</span>
            </a>

            <nav className="landing-nav-links" aria-label="Landing navigation">
              <a href="#features" className="landing-nav-link">
                Features
              </a>
              <a href="#how-it-works" className="landing-nav-link">
                How it works
              </a>
              <button
                type="button"
                className="landing-nav-link"
                onClick={onOpenPublicUpload}
              >
                Upload link
              </button>
              {currentUser ? (
                <button
                  type="button"
                  className="landing-btn-gold"
                  onClick={onOpenDetector}
                >
                  Open App
                </button>
              ) : (
                <button
                  type="button"
                  className="landing-btn-gold"
                  onClick={() => {
                    setAuthMode('login');
                    setAuthError('');
                    setAuthModalOpen(true);
                  }}
                >
                  Log in
                </button>
              )}
            </nav>
          </header>

          <section className="landing-hero-grid" aria-label="Hero overview">
            {/* Left Copy */}
            <div>
              <p className="landing-eyebrow">ASSIGNMENT SIMILARITY DETECTOR</p>
              <h1 className="landing-headline">
                See where two
                <br />
                submissions meet.
              </h1>
              <p className="landing-subcopy">
                SIMILIX reads a folder of student work, compares every pair,
                ranks them from most to least similar and highlights the
                matching passages.
              </p>
              <div className="landing-hero-actions">
                <button
                  type="button"
                  className="landing-btn-gold landing-btn-lg"
                  onClick={onOpenDetector}
                >
                  Check submissions
                </button>
                <a href="#how-it-works" className="landing-btn-outline">
                  See how it works
                </a>
              </div>
            </div>

            {/* Right Visual Sample Report Preview */}
            <div className="landing-preview-stack">
              <div className="landing-ranked-card">
                <div className="landing-ranked-header">
                  <span className="landing-ranked-title">Ranked pairs</span>
                  <span className="landing-ranked-subtitle">Sample report</span>
                </div>

                <div className="landing-pair-list">
                  <div className="landing-pair-item">
                    <div className="landing-pair-meta">
                      <span>Student A and Student D</span>
                      <span className="landing-pair-pct">82%</span>
                    </div>
                    <div className="landing-bar-track">
                      <div
                        className="landing-bar-fill landing-bar-coral"
                        style={{ width: '82%' }}
                      />
                    </div>
                  </div>

                  <div className="landing-pair-item">
                    <div className="landing-pair-meta">
                      <span>Student B and Student C</span>
                      <span className="landing-pair-pct">47%</span>
                    </div>
                    <div className="landing-bar-track">
                      <div
                        className="landing-bar-fill landing-bar-amber"
                        style={{ width: '47%' }}
                      />
                    </div>
                  </div>

                  <div className="landing-pair-item">
                    <div className="landing-pair-meta">
                      <span>Student A and Student B</span>
                      <span className="landing-pair-pct">12%</span>
                    </div>
                    <div className="landing-bar-track">
                      <div
                        className="landing-bar-fill landing-bar-mint"
                        style={{ width: '12%' }}
                      />
                    </div>
                  </div>
                </div>
              </div>

              <div className="landing-snippets-row">
                <article className="landing-snippet-card landing-snippet-left">
                  <h2 className="landing-snippet-title">Student A</h2>
                  <p className="landing-snippet-body">
                    The water cycle begins when{' '}
                    <mark className="landing-snippet-mark">
                      heat from the sun turns surface water into vapour
                    </mark>
                    , which then rises.
                  </p>
                </article>

                <article className="landing-snippet-card landing-snippet-right">
                  <h2 className="landing-snippet-title">Student D</h2>
                  <p className="landing-snippet-body">
                    First,{' '}
                    <mark className="landing-snippet-mark">
                      heat from the sun turns surface water into vapour
                    </mark>{' '}
                    and clouds can form.
                  </p>
                </article>
              </div>
            </div>
          </section>
        </div>
      </div>

      {/* Middle Section: Built for fair review */}
      <section id="features" className="landing-features-section">
        <div className="landing-container">
          <h2 className="landing-section-heading">Built for fair review</h2>
          <div className="landing-features-grid">
            <div className="landing-feature-card landing-card-butter">
              <h3>Every pair compared</h3>
              <p>
                Each submission is checked against all the others, then ranked.
              </p>
            </div>
            <div className="landing-feature-card landing-card-peach">
              <h3>Matches highlighted</h3>
              <p>
                Read shared passages side by side and judge them in context.
              </p>
            </div>
            <div className="landing-feature-card landing-card-lavender">
              <h3>Short files handled</h3>
              <p>
                Empty or very short files are treated carefully to avoid false
                alarms.
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* Bottom Section: How it works + Gradient CTA Banner */}
      <section id="how-it-works" className="landing-how-section">
        <div className="landing-container">
          <h2 className="landing-section-heading">How it works</h2>
          <div className="landing-steps-grid">
            <div className="landing-step landing-step-gold">
              <h3>1. Add a folder</h3>
              <p>Point SIMILIX at the submissions.</p>
            </div>
            <div className="landing-step landing-step-coral">
              <h3>2. Compare</h3>
              <p>Every pair gets a similarity score.</p>
            </div>
            <div className="landing-step landing-step-lavender">
              <h3>3. Review</h3>
              <p>Open the top pairs and read the matches.</p>
            </div>
          </div>

          <div className="landing-cta-banner">
            <p className="landing-cta-text">
              A score starts the review. You make the call.
            </p>
            <button
              type="button"
              className="landing-btn-dark"
              onClick={onOpenDetector}
            >
              Explore features
            </button>
          </div>
        </div>
      </section>

      {/* Teacher Login / Register Modal */}
      {authModalOpen && (
        <div
          className="auth-modal-backdrop"
          role="dialog"
          aria-modal="true"
          aria-labelledby="auth-modal-title"
          onClick={() => setAuthModalOpen(false)}
        >
          <div
            className="auth-modal-card"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="auth-modal-header">
              <h2 id="auth-modal-title">
                {authMode === 'register' ? 'Create teacher account' : 'Teacher sign in'}
              </h2>
              <button
                type="button"
                className="auth-modal-close"
                aria-label="Close"
                onClick={() => setAuthModalOpen(false)}
              >
                ×
              </button>
            </div>

            <form onSubmit={handleAuthSubmit}>
              {authMode === 'register' && (
                <div className="auth-form-group">
                  <label htmlFor="auth-name">Full name</label>
                  <input
                    id="auth-name"
                    type="text"
                    required
                    minLength={2}
                    placeholder="Prof. Sharma"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    disabled={authLoading}
                  />
                </div>
              )}

              <div className="auth-form-group">
                <label htmlFor="auth-email">Email</label>
                <input
                  id="auth-email"
                  type="email"
                  required
                  placeholder="teacher@college.edu"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  disabled={authLoading}
                />
              </div>

              <div className="auth-form-group">
                <label htmlFor="auth-password">Password</label>
                <input
                  id="auth-password"
                  type="password"
                  required
                  minLength={8}
                  placeholder="At least 8 characters"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  disabled={authLoading}
                />
              </div>

              {authError && (
                <div className="alert-banner alert-error" role="alert" style={{ marginBottom: 12 }}>
                  {authError}
                </div>
              )}

              <button
                type="submit"
                className="btn-primary"
                style={{ width: '100%' }}
                disabled={authLoading}
              >
                {authLoading
                  ? 'Please wait...'
                  : authMode === 'register'
                  ? 'Create account & continue'
                  : 'Log in'}
              </button>
            </form>

            <div className="auth-modal-switch">
              {authMode === 'login' ? (
                <>
                  New teacher?{' '}
                  <button
                    type="button"
                    onClick={() => {
                      setAuthMode('register');
                      setAuthError('');
                    }}
                  >
                    Create an account
                  </button>
                </>
              ) : (
                <>
                  Already have an account?{' '}
                  <button
                    type="button"
                    onClick={() => {
                      setAuthMode('login');
                      setAuthError('');
                    }}
                  >
                    Sign in
                  </button>
                </>
              )}
              <div style={{ marginTop: 10 }}>
                <button
                  type="button"
                  onClick={() => {
                    setAuthModalOpen(false);
                    onOpenDetector();
                  }}
                >
                  Continue directly to Detector →
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
