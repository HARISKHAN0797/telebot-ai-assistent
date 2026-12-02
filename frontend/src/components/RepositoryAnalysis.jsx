import { useState, useEffect } from 'react';
import { api } from '../services/api';
import RepositoryInfo from './RepositoryInfo';

const AUTH_RESULT_KEY = 'github_auth_result';
const PENDING_REPO_KEY = 'pending_github_repo';

const AUTH_ERROR_MESSAGES = {
  invalid_state: 'The GitHub authorization response was invalid. Please try again.',
  expired: 'The GitHub authorization expired. Please try connecting again.',
  session_mismatch: 'Session mismatch during GitHub authorization. Please try again.',
  access_denied: 'The TELEBOT GitHub App is not installed on this repository, or your GitHub account lacks access. The repository owner must install the app (GitHub → Settings → Applications → Installed GitHub Apps) and grant it access to this repository, then try again.',
  forbidden: 'Your GitHub account authenticated successfully but is not permitted to access this repository.',
  exchange_failed: 'GitHub authorization failed during token exchange. Please try again.',
  github_error: 'GitHub returned an error. Please try again.',
  missing_params: 'GitHub authorization returned incomplete parameters.',
  no_session: 'Session was lost during GitHub authorization. Please try again.',
};

function RepositoryAnalysis() {
  const [repoUrl, setRepoUrl] = useState('');
  const [loading, setLoading] = useState(false);
  const [repositoryData, setRepositoryData] = useState(null);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);
  const [showConnectModal, setShowConnectModal] = useState(false);
  const [connectRepoUrl, setConnectRepoUrl] = useState('');
  const [connecting, setConnecting] = useState(false);
  const [githubStatus, setGithubStatus] = useState({ connected: false, github_login: null });

  const validateGitHubUrl = (url) => {
    if (!url || url.trim() === '') {
      return 'Repository URL cannot be empty';
    }

    const trimmedUrl = url.trim();

    if (!trimmedUrl.startsWith('https://github.com/') && !trimmedUrl.startsWith('http://github.com/')) {
      return 'URL must be a GitHub repository URL';
    }

    const parts = trimmedUrl.replace('https://github.com/', '').replace('http://github.com/', '').split('/');
    if (parts.length < 2) {
      return 'Invalid GitHub repository URL format';
    }

    return null;
  };

  const runAnalysis = async (url) => {
    setLoading(true);
    setError(null);
    setNotice(null);
    try {
      const response = await api.analyzeRepository(url);
      setRepositoryData(response);
      setRepoUrl('');
    } catch (err) {
      if (err.requiresGitHubAuth) {
        sessionStorage.setItem(PENDING_REPO_KEY, url);
        setConnectRepoUrl(url);
        setShowConnectModal(true);
      } else {
        setError(err.message);
      }
    } finally {
      setLoading(false);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();

    // Clear previous states
    setRepositoryData(null);
    setError(null);
    setNotice(null);

    // Validate URL
    const validationError = validateGitHubUrl(repoUrl);
    if (validationError) {
      setError(validationError);
      return;
    }

    await runAnalysis(repoUrl.trim());
  };

  const handleConnectGitHub = async () => {
    setConnecting(true);
    setError(null);
    try {
      if (!connectRepoUrl.trim()) {
        setError('Please enter a GitHub repository URL to connect.');
        setConnecting(false);
        return;
      }
      const { authorize_url } = await api.startGitHubAuth(connectRepoUrl.trim());
      // Redirect the browser to GitHub's official authorization page.
      // The backend callback returns here with ?github=... status.
      window.location.href = authorize_url;
    } catch (err) {
      setShowConnectModal(false);
      setError(err.message || 'Failed to start GitHub authorization');
      setConnecting(false);
    }
  };

  const handleDisconnectGitHub = async () => {
    try {
      await api.disconnectGitHub();
      setGithubStatus({ connected: false, github_login: null });
      setError(null);
      setNotice('GitHub account disconnected.');
    } catch (err) {
      setError(err.message || 'Failed to disconnect GitHub account');
    }
  };

  const refreshGithubStatus = async () => {
    try {
      const status = await api.getGitHubAuthStatus();
      setGithubStatus(status);
    } catch {
      // Status check is best-effort; ignore failures
    }
  };

  // On mount: check GitHub auth result (set by App.jsx from the OAuth
  // callback redirect) and resume the pending repository analysis.
  useEffect(() => {
    refreshGithubStatus();

    const raw = sessionStorage.getItem(AUTH_RESULT_KEY);
    if (!raw) return;
    sessionStorage.removeItem(AUTH_RESULT_KEY);

    let result;
    try {
      result = JSON.parse(raw);
    } catch {
      return;
    }

    if (result.status === 'connected') {
      setError(null);
      const pending = sessionStorage.getItem(PENDING_REPO_KEY);
      sessionStorage.removeItem(PENDING_REPO_KEY);
      refreshGithubStatus();
      if (pending) {
        setRepoUrl(pending);
        runAnalysis(pending);
      } else {
        setNotice('GitHub account connected.');
      }
    } else if (result.status === 'cancelled') {
      setNotice('GitHub authorization was cancelled.');
    } else {
      const reason = result.reason ? AUTH_ERROR_MESSAGES[result.reason] : null;
      setError(reason || 'GitHub authorization failed. Please try again.');
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div className="min-h-screen bg-gradient-to-br from-blue-50 to-indigo-100 py-12 px-4">
      <div className="max-w-4xl mx-auto">
        <div className="bg-[#10151f] rounded-xl shadow-2xl p-8">
          <div className="flex items-start justify-between">
            <div>
              <h1 className="text-3xl font-bold text-center text-slate-100 mb-2">
                Repository Analysis
              </h1>
              <p className="text-center text-slate-400 mb-8">
                Enter a GitHub repository URL to analyze
              </p>
            </div>
            {!githubStatus.connected && (
              <button
                type="button"
                onClick={() => {
                  setConnectRepoUrl(repoUrl.trim());
                  setShowConnectModal(true);
                }}
                className="flex items-center space-x-2 bg-[#0d1526] text-white rounded-xl px-4 py-2 text-sm font-medium hover:bg-[#0d1526] transition"
                title="Connect your GitHub account for private repositories"
              >
                <svg className="h-4 w-4" viewBox="0 0 24 24" fill="currentColor">
                  <path d="M12 0c-6.626 0-12 5.373-12 12 0 5.302 3.438 9.8 8.207 11.387.599.111.793-.261.793-.577v-2.234c-3.338.726-4.033-1.416-4.033-1.416-.546-1.387-1.333-1.756-1.333-1.756-1.089-.745.083-.729.083-.729 1.205.084 1.839 1.237 1.839 1.237 1.07 1.834 2.807 1.304 3.492.997.107-.775.418-1.305.762-1.604-2.665-.305-5.467-1.334-5.467-5.931 0-1.311.469-2.381 1.236-3.221-.124-.303-.535-1.524.117-3.176 0 0 1.008-.322 3.301 1.23.957-.266 1.983-.399 3.003-.404 1.02.005 2.047.138 3.006.404 2.291-1.552 3.297-1.23 3.297-1.23.653 1.653.242 2.874.118 3.176.77.84 1.235 1.911 1.235 3.221 0 4.609-2.807 5.624-5.479 5.921.43.372.823 1.102.823 2.222v3.293c0 .319.192.694.801.576 4.765-1.589 8.199-6.086 8.199-11.386 0-6.627-5.373-12-12-12z" />
                </svg>
                Connect GitHub
              </button>
            )}
            {githubStatus.connected && (
              <div className="flex items-center space-x-2 bg-emerald-500/10 border border-emerald-500/30 rounded-xl px-3 py-1.5">
                <span className="text-sm text-emerald-300 font-medium">
                  GitHub: @{githubStatus.github_login}
                </span>
                <button
                  onClick={handleDisconnectGitHub}
                  className="text-xs text-emerald-300 underline hover:text-green-900"
                  title="Disconnect GitHub account"
                >
                  Disconnect
                </button>
              </div>
            )}
          </div>

          <form onSubmit={handleSubmit} className="space-y-6">
            <div>
              <label htmlFor="repoUrl" className="block text-sm font-medium text-slate-300 mb-2">
                GitHub Repository URL
              </label>
              <input
                type="url"
                id="repoUrl"
                value={repoUrl}
                onChange={(e) => setRepoUrl(e.target.value)}
                placeholder="https://github.com/user/repository"
                className="w-full px-4 py-3 border border-slate-700/60 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-transparent outline-none transition"
                disabled={loading}
              />
              <p className="mt-2 text-sm text-slate-500">
                Example: https://github.com/facebook/react
              </p>
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full bg-blue-600 text-white py-3 px-6 rounded-xl font-medium hover:bg-blue-700 focus:ring-2 focus:ring-blue-500 focus:ring-offset-2 disabled:opacity-50 disabled:cursor-not-allowed transition"
            >
              {loading ? (
                <span className="flex items-center justify-center">
                  <svg className="animate-spin -ml-1 mr-3 h-5 w-5 text-white" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24">
                    <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"></circle>
                    <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
                  </svg>
                  Analyzing...
                </span>
              ) : (
                'Analyze Repository'
              )}
            </button>
          </form>

          {repositoryData && <RepositoryInfo data={repositoryData} />}

          {notice && (
            <div className="mt-6 bg-blue-500/10 border border-blue-500/30 rounded-xl p-4">
              <p className="text-blue-300 font-medium">{notice}</p>
            </div>
          )}

          {error && (
            <div className="mt-6 bg-red-500/10 border border-red-500/30 rounded-xl p-4">
              <div className="flex items-center">
                <svg className="h-5 w-5 text-red-500 mr-2" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20" fill="currentColor">
                  <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zM8.707 7.293a1 1 0 00-1.414 1.414L8.586 10l-1.293 1.293a1 1 0 101.414 1.414L10 11.414l1.293 1.293a1 1 0 001.414-1.414L11.414 10l1.293-1.293a1 1 0 00-1.414-1.414L10 8.586 8.707 7.293z" clipRule="evenodd" />
                </svg>
                <p className="text-red-300 font-medium">{error}</p>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Contextual "Connect GitHub" modal - shown only when a repository
          requires private access. Not a login page; public repos never see it. */}
      {showConnectModal && (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50 px-4">
          <div className="bg-[#10151f] rounded-xl shadow-2xl max-w-md w-full p-8">
            <div className="flex items-center mb-4">
              <div className="bg-[#0d1526] rounded-xl p-2 mr-3">
                <svg className="h-6 w-6 text-white" viewBox="0 0 24 24" fill="currentColor">
                  <path d="M12 0c-6.626 0-12 5.373-12 12 0 5.302 3.438 9.8 8.207 11.387.599.111.793-.261.793-.577v-2.234c-3.338.726-4.033-1.416-4.033-1.416-.546-1.387-1.333-1.756-1.333-1.756-1.089-.745.083-.729.083-.729 1.205.084 1.839 1.237 1.839 1.237 1.07 1.834 2.807 1.304 3.492.997.107-.775.418-1.305.762-1.604-2.665-.305-5.467-1.334-5.467-5.931 0-1.311.469-2.381 1.236-3.221-.124-.303-.535-1.524.117-3.176 0 0 1.008-.322 3.301 1.23.957-.266 1.983-.399 3.003-.404 1.02.005 2.047.138 3.006.404 2.291-1.552 3.297-1.23 3.297-1.23.653 1.653.242 2.874.118 3.176.77.84 1.235 1.911 1.235 3.221 0 4.609-2.807 5.624-5.479 5.921.43.372.823 1.102.823 2.222v3.293c0 .319.192.694.801.576 4.765-1.589 8.199-6.086 8.199-11.386 0-6.627-5.373-12-12-12z" />
                </svg>
              </div>
              <h2 className="text-xl font-bold text-slate-100">Connect GitHub</h2>
            </div>

            <p className="text-slate-400 mb-2">
              This repository may be private or require additional permissions.
            </p>
            <p className="text-sm text-slate-500 mb-3">
              Connect your GitHub account to continue analyzing a repository.
              You will be redirected to GitHub to authorize access.
            </p>
            <input
              type="url"
              value={connectRepoUrl}
              onChange={(e) => setConnectRepoUrl(e.target.value)}
              placeholder="https://github.com/owner/repo"
              className="w-full px-3 py-2 border border-slate-700/60 rounded-xl text-sm mb-6 focus:ring-2 focus:ring-blue-500 focus:border-transparent outline-none"
              disabled={connecting}
            />

            <div className="flex space-x-3">
              <button
                onClick={() => setShowConnectModal(false)}
                disabled={connecting}
                className="flex-1 px-4 py-2.5 border border-slate-700/60 text-slate-300 rounded-xl font-medium hover:bg-slate-800/40 transition disabled:opacity-50"
              >
                Cancel
              </button>
              <button
                onClick={handleConnectGitHub}
                disabled={connecting}
                className="flex-1 px-4 py-2.5 bg-[#0d1526] text-white rounded-xl font-medium hover:bg-[#0d1526] transition disabled:opacity-50 flex items-center justify-center"
              >
                {connecting ? (
                  <svg className="animate-spin h-5 w-5 text-white" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24">
                    <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"></circle>
                    <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
                  </svg>
                ) : (
                  'Continue with GitHub'
                )}
              </button>
            </div>

            <p className="mt-4 text-xs text-slate-500 text-center">
              TELEBOT requests read-only access to the repositories you approve.
              You can disconnect at any time.
            </p>
          </div>
        </div>
      )}
    </div>
  );
}

export default RepositoryAnalysis;
