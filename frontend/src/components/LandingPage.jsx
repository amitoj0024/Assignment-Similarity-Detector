import React from 'react';
import '../styles/landing.css';

export default function LandingPage({
  onOpenDetector,
  onOpenPublicUpload,
}) {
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
              <button
                type="button"
                className="landing-btn-gold"
                onClick={onOpenDetector}
              >
                Use Detector
              </button>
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
    </div>
  );
}
