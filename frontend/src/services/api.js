import axios from 'axios';

// Production: set VITE_API_URL to the deployed backend origin
// (e.g. https://telebot-api.onrender.com). Falls back to localhost for dev.
export const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';

const apiClient = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
  // Required so the HttpOnly TELEBOT session cookie (used for GitHub
  // App user authorization) is sent with requests.
  withCredentials: true,
});

// Authorization: TELEBOT_API_KEY is a backend secret and must never be
// embedded via VITE_* env vars (they are inlined into the production bundle).
// For protected operations (/ai/modify, /repository/modify, /commit/*) the
// key is entered at runtime by the operator and kept in sessionStorage only.
// Public endpoints (/analyze, /repository/tree, /risk/analyze,
// /test/validate, /telegram/*) require no key.
apiClient.interceptors.request.use((config) => {
  const key = sessionStorage.getItem('telebot_api_key');
  if (key) {
    config.headers['X-API-Key'] = key;
  }
  return config;
});

export const api = {
  async checkHealth() {
    try {
      const response = await fetch(`${API_BASE_URL}/health`);
      if (!response.ok) {
        throw new Error('Health check failed');
      }
      const data = await response.json();
      return data;
    } catch (error) {
      throw error;
    }
  },

  async analyzeRepository(repoUrl) {
    try {
      const response = await apiClient.post('/analyze', { repo_url: repoUrl });
      return response.data;
    } catch (error) {
      if (error.response) {
        const detail = error.response.data.detail;
        // Private/inaccessible repo without a GitHub credential -> 404 with
        // requires_github_auth flag so the UI can offer "Connect GitHub".
        if (error.response.status === 404 && detail && detail.requires_github_auth) {
          const err = new Error(detail.message || 'Repository not found or requires authentication');
          err.requiresGitHubAuth = true;
          throw err;
        }
        const message = typeof detail === 'object' && detail !== null
          ? (detail.message || 'Failed to analyze repository')
          : (detail || 'Failed to analyze repository');
        throw new Error(message);
      }
      throw new Error('Network error. Please check your connection.');
    }
  },

  async getRepositoryTree(repoUrl) {
    try {
      const response = await apiClient.post('/repository/tree', { repo_url: repoUrl });
      return response.data;
    } catch (error) {
      if (error.response) {
        const detail = error.response.data.detail;
        if (error.response.status === 404 && detail && detail.requires_github_auth) {
          const err = new Error(detail.message || 'Repository not found or requires authentication');
          err.requiresGitHubAuth = true;
          throw err;
        }
        const message = typeof detail === 'object' && detail !== null
          ? (detail.message || 'Failed to fetch repository tree')
          : (detail || 'Failed to fetch repository tree');
        throw new Error(message);
      }
      throw new Error('Network error. Please check your connection.');
    }
  },

  async getGitHubAuthConfig() {
    const response = await apiClient.get('/github/auth/config');
    return response.data;
  },

  async startGitHubAuth(repoUrl) {
    const response = await apiClient.post('/github/auth/start', { repo_url: repoUrl });
    return response.data;
  },

  async getGitHubAuthStatus() {
    const response = await apiClient.get('/github/auth/status');
    return response.data;
  },

  async disconnectGitHub() {
    const response = await apiClient.post('/github/auth/disconnect');
    return response.data;
  },

  async analyzeRisk(repositoryUrl, changeRequest, affectedFiles = []) {
    try {
      const response = await apiClient.post('/risk/analyze', {
        repository_url: repositoryUrl,
        change_request: changeRequest,
        affected_files: affectedFiles,
      });
      return response.data;
    } catch (error) {
      if (error.response) {
        throw new Error(error.response.data.detail || 'Failed to analyze risk');
      }
      throw new Error('Network error. Please check your connection.');
    }
  },

  async analyzeAI(repositoryUrl, changeRequest) {
    try {
      const response = await apiClient.post('/ai/modify', {
        repository_url: repositoryUrl,
        change_request: changeRequest,
      });
      return response.data;
    } catch (error) {
      if (error.response) {
        const detail = error.response.data.detail || 'Failed to analyze AI modification';
        // Check for 429 quota errors and provide user-friendly message
        if (error.response.status === 429 || detail.includes('429') || detail.includes('RESOURCE_EXHAUSTED') || detail.includes('quota')) {
          throw new Error("The AI provider's request quota has been reached. Please try again later or check your OpenRouter account.");
        }
        // Preserve the full error message for other errors (503, timeout, etc.)
        throw new Error(detail);
      }
      throw new Error('Network error. Please check your connection.');
    }
  },

  async getBenchmark() {
    const response = await apiClient.get('/benchmark/latest');
    return response.data;
  },

  async createDraftPR(payload) {
    const response = await apiClient.post('/github/create-draft-pr', payload);
    return response.data;
  },

  async getRepoAccess(repoUrl) {
    const response = await apiClient.get('/github/repo-access', { params: { repo_url: repoUrl } });
    return response.data;
  },

  async validateTesting(targetFiles, riskLevel, preview) {
    try {
      const response = await apiClient.post('/test/validate', {
        target_files: targetFiles,
        risk_level: riskLevel,
        preview: preview,
      });
      return response.data;
    } catch (error) {
      if (error.response) {
        throw new Error(error.response.data.detail || 'Failed to validate code');
      }
      throw new Error('Network error. Please check your connection.');
    }
  },

  async createModificationRecord(payload) {
    const response = await apiClient.post('/api/advanced/modifications', payload);
    return response.data;
  },

  async decideModification(recordId, decision, reason) {
    const response = await apiClient.post(`/api/advanced/modifications/${recordId}/decision`, {
      decision,
      reason,
    });
    return response.data;
  },

  async createCommit(repositoryUrl, changeRequest, targetFiles, riskLevel, preview, validationStatus, pushToGithub = false, modificationId = null, branch = null) {
    try {
      const response = await apiClient.post('/commit/create', {
        repository_url: repositoryUrl,
        change_request: changeRequest,
        target_files: targetFiles,
        risk_level: riskLevel,
        preview: preview,
        validation_status: validationStatus,
        push_to_github: pushToGithub,
        modification_id: modificationId,
        branch: branch,
      });
      return response.data;
    } catch (error) {
      if (error.response) {
        throw new Error(error.response.data.detail || 'Failed to create commit');
      }
      throw new Error('Network error. Please check your connection.');
    }
  },

  async getCommitHistory() {
    try {
      const response = await apiClient.get('/commit/history');
      return response.data;
    } catch (error) {
      if (error.response) {
        throw new Error(error.response.data.detail || 'Failed to get commit history');
      }
      throw new Error('Network error. Please check your connection.');
    }
  },

  async rollbackCommit(commitId, pushToGithub = false) {
    try {
      const response = await apiClient.post('/commit/rollback', {
        commit_id: commitId,
        push_to_github: pushToGithub,
      });
      return response.data;
    } catch (error) {
      if (error.response) {
        throw new Error(error.response.data.detail || 'Failed to rollback commit');
      }
      throw new Error('Network error. Please check your connection.');
    }
  },

  async modifyCode(repositoryUrl, changeRequest, targetFiles) {
    try {
      const response = await apiClient.post('/repository/modify', {
        repository_url: repositoryUrl,
        change_request: changeRequest,
        target_files: targetFiles,
      });
      return response.data;
    } catch (error) {
      if (error.response) {
        const detail = error.response.data.detail || 'Failed to generate code modifications';
        if (error.response.status === 429 || detail.includes('429') || detail.includes('RESOURCE_EXHAUSTED') || detail.includes('quota')) {
          throw new Error("The AI provider's request quota has been reached. Please try again later or check your OpenRouter account.");
        }
        throw new Error(detail);
      }
      throw new Error('Network error. Please check your connection.');
    }
  },

  async getTelegramStatus() {
    try {
      const response = await apiClient.get('/telegram/status');
      return response.data;
    } catch (error) {
      if (error.response) {
        throw new Error(error.response.data.detail || 'Failed to get Telegram status');
      }
      throw new Error('Network error. Please check your connection.');
    }
  },

  // ---- Platform / activity / admin ----
  async getActivity({ category, status, q, event_type, repository_url, page = 1, page_size = 50 } = {}) {
    const params = { page, page_size };
    if (category) params.category = category;
    if (status) params.status = status;
    if (q) params.q = q;
    if (event_type) params.event_type = event_type;
    if (repository_url) params.repository_url = repository_url;
    const response = await apiClient.get('/api/activity', { params });
    return response.data;
  },

  async getActivityDetail(eventId) {
    const response = await apiClient.get(`/api/activity/${eventId}`);
    return response.data;
  },

  async getRepos() {
    const response = await apiClient.get('/api/repos');
    return response.data;
  },

  async getStatsOverview() {
    const response = await apiClient.get('/api/stats/overview');
    return response.data;
  },

  async getAdminMe() {
    const response = await apiClient.get('/api/admin/me');
    return response.data;
  },

  async getAdminOverview() {
    const response = await apiClient.get('/api/admin/overview');
    return response.data;
  },

  async getAdminUsers() {
    const response = await apiClient.get('/api/admin/users');
    return response.data;
  },

  async getAdminAudit() {
    const response = await apiClient.get('/api/admin/audit');
    return response.data;
  },

  async adminDisableUser(userId, disabled = true) {
    const response = await apiClient.post(`/api/admin/users/${userId}/disable`, null, { params: { disabled } });
    return response.data;
  },
};
