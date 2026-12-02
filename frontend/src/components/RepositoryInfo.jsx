import { useState, useEffect } from 'react';
import { api } from '../services/api';
import FileTreeExplorer from './FileTreeExplorer';
import RiskAnalysisCard from './RiskAnalysisCard';
import AIModificationCard from './AIModificationCard';
import ValidationReportCard from './ValidationReportCard';
import CommitHistoryCard from './CommitHistoryCard';
import RollbackCard from './RollbackCard';

function AnalysisResults({ data }) {
  const {
    repository_name,
    repository_url,
    languages,
    frameworks,
    dependencies_count,
    file_count,
    risk_score,
    summary
  } = data || {};

  const getRiskColor = (score) => {
    if (score < 30) return 'text-emerald-400 bg-emerald-500/10';
    if (score < 60) return 'text-yellow-600 bg-amber-500/10';
    return 'text-red-400 bg-red-500/10';
  };

  const getRiskLabel = (score) => {
    if (score < 30) return 'Low Risk';
    if (score < 60) return 'Medium Risk';
    return 'High Risk';
  };

  return (
    <div className="space-y-6 mt-8">
      <div className="bg-[#10151f] rounded-xl shadow-sm p-6">
        <h2 className="text-xl font-bold text-slate-100 mb-4 flex items-center">
          <svg className="w-6 h-6 mr-2 text-blue-600" xmlns="http://www.w3.org/2000/svg" fill="currentColor" viewBox="0 0 24 24">
            <path d="M12 0c-6.626 0-12 5.373-12 12 0 5.302 3.438 9.8 8.207 11.387.599.111.793-.261.793-.577v-2.234c-3.338.726-4.033-1.416-4.033-1.416-.546-1.387-1.333-1.756-1.333-1.756-1.089-.745.083-.729.083-.729 1.205.084 1.839 1.237 1.839 1.237 1.07 1.834 2.807 1.304 3.492.997.107-.775.418-1.305.762-1.604-2.665-.305-5.467-1.334-5.467-5.931 0-1.311.469-2.381 1.236-3.221-.124-.303-.535-1.524.117-3.176 0 0 1.008-.322 3.301 1.23.957-.266 1.983-.399 3.003-.404 1.02.005 2.047.138 3.006.404 2.291-1.552 3.297-1.23 3.297-1.23.653 1.653.242 2.874.118 3.176.77.84 1.235 1.911 1.235 3.221 0 4.609-2.807 5.624-5.479 5.921.43.372.823 1.102.823 2.222v3.293c0 .319.192.694.801.576 4.765-1.589 8.199-6.086 8.199-11.386 0-6.627-5.373-12-12-12z"/>
          </svg>
          Repository Overview
        </h2>
        <div className="space-y-3">
          <div className="flex items-center">
            <span className="text-slate-400 font-medium w-40">Repository Name:</span>
            <span className="text-slate-100">{repository_name || 'N/A'}</span>
          </div>
          <div className="flex items-center">
            <span className="text-slate-400 font-medium w-40">Repository URL:</span>
            <a href={repository_url} target="_blank" rel="noopener noreferrer" className="text-blue-600 hover:underline">
              {repository_url || 'N/A'}
            </a>
          </div>
          <div className="flex items-start">
            <span className="text-slate-400 font-medium w-40">Summary:</span>
            <span className="text-slate-100 flex-1">{summary || 'No summary available'}</span>
          </div>
        </div>
      </div>

      <div className="bg-[#10151f] rounded-xl shadow-sm p-6">
        <h2 className="text-xl font-bold text-slate-100 mb-4 flex items-center">
          <svg className="w-6 h-6 mr-2 text-violet-400" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M10 20l4-16m4 4l4 4-4 4M6 16l-4-4 4-4" />
          </svg>
          Languages & Frameworks
        </h2>
        <div className="space-y-4">
          <div>
            <span className="text-slate-400 font-medium block mb-2">Languages:</span>
            <div className="flex flex-wrap gap-2">
              {languages && languages.length > 0 ? (
                languages.map((lang, index) => (
                  <span key={index} className="px-3 py-1 bg-blue-500/15 text-blue-800 rounded-full text-sm">
                    {lang}
                  </span>
                ))
              ) : (
                <span className="text-slate-500">No languages detected</span>
              )}
            </div>
          </div>
          <div>
            <span className="text-slate-400 font-medium block mb-2">Frameworks:</span>
            <div className="flex flex-wrap gap-2">
              {frameworks && frameworks.length > 0 ? (
                frameworks.map((fw, index) => (
                  <span key={index} className="px-3 py-1 bg-emerald-500/15 text-green-800 rounded-full text-sm">
                    {fw}
                  </span>
                ))
              ) : (
                <span className="text-slate-500">No frameworks detected</span>
              )}
            </div>
          </div>
        </div>
      </div>

      <div className="bg-[#10151f] rounded-xl shadow-sm p-6">
        <h2 className="text-xl font-bold text-slate-100 mb-4 flex items-center">
          <svg className="w-6 h-6 mr-2 text-emerald-400" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" />
          </svg>
          Statistics
        </h2>
        <div className="grid grid-cols-3 gap-4">
          <div className="bg-amber-500/10 rounded-xl p-4 text-center">
            <div className="text-2xl font-bold text-slate-100 mb-1">
              {dependencies_count?.toLocaleString() || 0}
            </div>
            <span className="text-slate-400 text-sm">Dependencies</span>
          </div>
          <div className="bg-blue-500/10 rounded-xl p-4 text-center">
            <div className="text-2xl font-bold text-slate-100 mb-1">
              {file_count?.toLocaleString() || 0}
            </div>
            <span className="text-slate-400 text-sm">Files</span>
          </div>
          <div className={`rounded-xl p-4 text-center ${getRiskColor(risk_score)}`}>
            <div className="text-2xl font-bold mb-1">
              {risk_score ?? 0}/100
            </div>
            <span className="text-sm font-medium">{getRiskLabel(risk_score)}</span>
          </div>
        </div>
      </div>
    </div>
  );
}

function RepositoryInfo({ data }) {
  const [treeData, setTreeData] = useState(null);
  const [treeLoading, setTreeLoading] = useState(false);
  const [treeError, setTreeError] = useState(null);

  const [riskData, setRiskData] = useState(null);
  const [riskLoading, setRiskLoading] = useState(false);
  const [riskError, setRiskError] = useState(null);
  const [changeRequest, setChangeRequest] = useState('');
  const [affectedFiles, setAffectedFiles] = useState('');

  const [aiData, setAIData] = useState(null);
  const [aiLoading, setAiLoading] = useState(false);
  const [aiError, setAiError] = useState(null);

  const [validationData, setValidationData] = useState(null);
  const [validationLoading, setValidationLoading] = useState(false);
  const [validationError, setValidationError] = useState(null);

  const [commitHistory, setCommitHistory] = useState(null);
  const [commitHistoryLoading, setCommitHistoryLoading] = useState(false);
  const [commitHistoryError, setCommitHistoryError] = useState(null);
  const [commitData, setCommitData] = useState(null);
  const [commitLoading, setCommitLoading] = useState(false);
  const [commitError, setCommitError] = useState(null);
  const [rollbackData, setRollbackData] = useState(null);
  const [rollbackLoading, setRollbackLoading] = useState(false);
  const [rollbackError, setRollbackError] = useState(null);

  // Server-side approval gate state
  const [modRecord, setModRecord] = useState(null);
  const [modPreview, setModPreview] = useState(null);
  const [approvalBusy, setApprovalBusy] = useState(false);
  const [approvalError, setApprovalError] = useState(null);

  useEffect(() => {
    const fetchTree = async () => {
      if (!data || !data.success || !data.repository_url) {
        return;
      }

      setTreeLoading(true);
      setTreeError(null);

      try {
        const treeResponse = await api.getRepositoryTree(data.repository_url);
        setTreeData(treeResponse.tree);
      } catch (err) {
        setTreeError(err.message);
      } finally {
        setTreeLoading(false);
      }
    };

    fetchTree();
  }, [data]);

  const handleRiskAnalysis = async (e) => {
    e.preventDefault();

    if (!data || !data.repository_url) {
      return;
    }

    if (!changeRequest.trim()) {
      setRiskError('Please enter a change request description');
      return;
    }

    setRiskLoading(true);
    setRiskError(null);

    try {
      const filesList = affectedFiles
        .split(',')
        .map(f => f.trim())
        .filter(f => f.length > 0);

      const riskResponse = await api.analyzeRisk(
        data.repository_url,
        changeRequest,
        filesList
      );
      setRiskData(riskResponse);
    } catch (err) {
      setRiskError(err.message);
    } finally {
      setRiskLoading(false);
    }
  };

  const handleAIAnalysis = async (e) => {
    e.preventDefault();

    if (!data || !data.repository_url) {
      return;
    }

    if (!changeRequest.trim()) {
      setAiError('Please enter a change request description');
      return;
    }

    setAiLoading(true);
    setAiError(null);

    try {
      const aiResponse = await api.analyzeAI(
        data.repository_url,
        changeRequest
      );
      setAIData(aiResponse);
    } catch (err) {
      setAiError(err.message);
    } finally {
      setAiLoading(false);
    }
  };

  const handleValidation = async (e) => {
    e.preventDefault();

    if (!aiData || !aiData.target_files || aiData.target_files.length === 0) {
      setValidationError('Please complete AI analysis first to identify target files');
      return;
    }

    // Get risk level from risk data if available, otherwise default to Medium
    const riskLevel = riskData?.risk_level || 'Medium';

    // Build preview: prefer analysis preview, else fall back to generated
    // modification snippets (covers README/doc-only changes with no code preview).
    let previewText = aiData.preview || '';
    const changes = aiData.changes || aiData.all_changes || [];
    if (!previewText && Array.isArray(changes) && changes.length > 0) {
      previewText = changes
        .filter((c) => c && (c.new || c.content))
        .map((c) => '# ' + (c.file || 'file') + '\n' + (c.new || c.content))
        .join('\n\n');
    }
    if (!previewText.trim()) {
      setValidationError('No code preview available to validate. Generate a modification first.');
      return;
    }

    setValidationLoading(true);
    setValidationError(null);

    try {
      const validationResponse = await api.validateTesting(
        aiData.target_files,
        riskLevel,
        previewText
      );
      setValidationData(validationResponse);
    } catch (err) {
      setValidationError(err.message || 'Validation request failed');
    } finally {
      setValidationLoading(false);
    }
  };

  // Register the AI modification for server-side approval once validation
  // has produced a committable preview. Re-registers when the preview changes.
  useEffect(() => {
    if (!data?.repository_url || !aiData?.preview || !validationData
        || validationData.overall_status === 'FAILED') {
      return;
    }
    if (modRecord && modRecord.status !== 'rejected' && modPreview === aiData.preview
        && modRecord.repository_url === data.repository_url) {
      return;
    }
    let cancelled = false;
    (async () => {
      try {
        const res = await api.createModificationRecord({
          repository_url: data.repository_url,
          change_request: changeRequest,
          preview: aiData.preview,
          target_files: aiData.target_files || [],
          risk_level: riskData?.risk_level || 'Medium',
        });
        if (!cancelled) {
          setModRecord(res.record);
          setModPreview(aiData.preview);
          setApprovalError(null);
        }
      } catch (err) {
        if (!cancelled) setApprovalError(err.message || 'Failed to register modification for approval');
      }
    })();
    return () => { cancelled = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data?.repository_url, aiData?.preview, validationData?.overall_status]);

  const handleApprovalDecision = async (decision) => {
    if (!modRecord) return;
    setApprovalBusy(true);
    setApprovalError(null);
    try {
      const res = await api.decideModification(modRecord.record_id, decision);
      setModRecord(res.record);
    } catch (err) {
      setApprovalError(err.message || 'Approval action failed');
    } finally {
      setApprovalBusy(false);
    }
  };

  const handleCreateCommit = async (e) => {
    e.preventDefault();

    if (!validationData || validationData.overall_status === 'FAILED') {
      setCommitError('Cannot commit changes with failed validation status');
      return;
    }

    if (!aiData || !aiData.target_files) {
      setCommitError('Please complete AI analysis first');
      return;
    }

    if (!modRecord || modRecord.status !== 'approved') {
      setCommitError('Commit requires an approved modification. Approve the pending modification below first.');
      return;
    }

    const riskLevel = riskData?.risk_level || 'Medium';
    const validationStatus = validationData?.overall_status || 'READY';

    setCommitLoading(true);
    setCommitError(null);

    try {
      const commitResponse = await api.createCommit(
        data.repository_url,
        changeRequest,
        aiData.target_files,
        riskLevel,
        aiData.preview,
        validationStatus,
        false, // push_to_github set to false for safety
        modRecord.record_id,
        modRecord.branch || null
      );
      setCommitData(commitResponse);
      setModRecord({ ...modRecord, status: 'committed' });
      // Refresh commit history after creating a commit
      await fetchCommitHistory();
    } catch (err) {
      setCommitError(err.message);
    } finally {
      setCommitLoading(false);
    }
  };

  const fetchCommitHistory = async () => {
    setCommitHistoryLoading(true);
    setCommitHistoryError(null);

    try {
      const historyResponse = await api.getCommitHistory();
      setCommitHistory(historyResponse);
    } catch (err) {
      setCommitHistoryError(err.message);
    } finally {
      setCommitHistoryLoading(false);
    }
  };

  const handleRollback = async (commitId) => {
    if (!confirm(`Are you sure you want to rollback to commit ${commitId}?`)) {
      return;
    }

    setRollbackLoading(true);
    setRollbackError(null);

    try {
      const rollbackResponse = await api.rollbackCommit(commitId, false); // push_to_github set to false for safety
      setRollbackData(rollbackResponse);
      // Refresh commit history after rollback
      await fetchCommitHistory();
    } catch (err) {
      setRollbackError(err.message);
    } finally {
      setRollbackLoading(false);
    }
  };

  // Fetch commit history on mount
  useEffect(() => {
    fetchCommitHistory();
  }, []);

  if (!data || !data.success) {
    return null;
  }

  // Check if data has Phase 3 analysis fields
  const hasPhase3Data = data.repository_name || data.languages || data.risk_score !== undefined;

  if (!hasPhase3Data) {
    return (
      <div className="mt-6 bg-emerald-500/10 border border-emerald-500/30 rounded-xl p-4">
        <div className="flex items-center">
          <svg className="h-5 w-5 text-green-500 mr-2" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20" fill="currentColor">
            <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.707-9.293a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z" clipRule="evenodd" />
          </svg>
          <p className="text-emerald-300 font-medium">{data.message || 'Repository URL received successfully'}</p>
        </div>
      </div>
    );
  }

  return (
    <>
      <AnalysisResults data={data} />
      <FileTreeExplorer tree={treeData} loading={treeLoading} error={treeError} />

      {/* Risk Analysis Section */}
      <div className="bg-[#10151f] rounded-xl shadow-sm p-6 mt-6">
        <h2 className="text-xl font-bold text-slate-100 mb-4 flex items-center">
          <svg className="w-6 h-6 mr-2 text-orange-600" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" />
          </svg>
          Risk Assessment
        </h2>

        <form onSubmit={handleRiskAnalysis} className="space-y-4">
          <div>
            <label htmlFor="changeRequest" className="block text-sm font-medium text-slate-300 mb-2">
              Change Request Description
            </label>
            <textarea
              id="changeRequest"
              value={changeRequest}
              onChange={(e) => setChangeRequest(e.target.value)}
              placeholder="Describe the code change you want to make (e.g., 'Add email validation to registration module')"
              className="w-full px-4 py-3 border border-slate-700/60 rounded-xl focus:ring-2 focus:ring-orange-500 focus:border-transparent outline-none transition resize-none"
              rows={3}
              disabled={riskLoading}
            />
          </div>

          <div>
            <label htmlFor="affectedFiles" className="block text-sm font-medium text-slate-300 mb-2">
              Affected Files (optional, comma-separated)
            </label>
            <input
              type="text"
              id="affectedFiles"
              value={affectedFiles}
              onChange={(e) => setAffectedFiles(e.target.value)}
              placeholder="auth.py, user.py, validation.py"
              className="w-full px-4 py-3 border border-slate-700/60 rounded-xl focus:ring-2 focus:ring-orange-500 focus:border-transparent outline-none transition"
              disabled={riskLoading}
            />
            <p className="mt-2 text-sm text-slate-500">
              Example: auth.py, user.py, validation.py
            </p>
          </div>

          <button
            type="submit"
            disabled={riskLoading}
            className="w-full bg-orange-600 text-white py-3 px-6 rounded-xl font-medium hover:bg-orange-700 focus:ring-2 focus:ring-orange-500 focus:ring-offset-2 disabled:opacity-50 disabled:cursor-not-allowed transition"
          >
            {riskLoading ? (
              <span className="flex items-center justify-center">
                <svg className="animate-spin -ml-1 mr-3 h-5 w-5 text-white" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24">
                  <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"></circle>
                  <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
                </svg>
                Analyzing Risk...
              </span>
            ) : (
              'Analyze Risk'
            )}
          </button>
        </form>

        {riskError && (
          <div className="mt-4 bg-red-500/10 border border-red-500/30 rounded-xl p-4">
            <div className="flex items-center">
              <svg className="h-5 w-5 text-red-500 mr-2" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20" fill="currentColor">
                <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zM8.707 7.293a1 1 0 00-1.414 1.414L8.586 10l-1.293 1.293a1 1 0 101.414 1.414L10 11.414l1.293 1.293a1 1 0 001.414-1.414L11.414 10l1.293-1.293a1 1 0 00-1.414-1.414L10 8.586 8.707 7.293z" clipRule="evenodd" />
              </svg>
              <p className="text-red-300 font-medium">{riskError}</p>
            </div>
          </div>
        )}
      </div>

      {riskData && (
        <div className="mt-6">
          <RiskAnalysisCard riskData={riskData} loading={riskLoading} error={riskError} />
        </div>
      )}

      {/* AI Modification Section */}
      <div className="bg-[#10151f] rounded-xl shadow-sm p-6 mt-6">
        <h2 className="text-xl font-bold text-slate-100 mb-4 flex items-center">
          <svg className="w-6 h-6 mr-2 text-violet-400" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z" />
          </svg>
          AI Modification Analysis
        </h2>

        <form onSubmit={handleAIAnalysis} className="space-y-4">
          <div>
            <label htmlFor="aiChangeRequest" className="block text-sm font-medium text-slate-300 mb-2">
              Change Request Description
            </label>
            <textarea
              id="aiChangeRequest"
              value={changeRequest}
              onChange={(e) => setChangeRequest(e.target.value)}
              placeholder="Describe the code change you want to make (e.g., 'Add email validation to registration module')"
              className="w-full px-4 py-3 border border-slate-700/60 rounded-xl focus:ring-2 focus:ring-violet-500 focus:border-transparent outline-none transition resize-none"
              rows={3}
              disabled={aiLoading}
            />
          </div>

          <button
            type="submit"
            disabled={aiLoading}
            className="w-full bg-violet-600 text-white py-3 px-6 rounded-xl font-medium hover:bg-violet-500 focus:ring-2 focus:ring-violet-500 focus:ring-offset-2 disabled:opacity-50 disabled:cursor-not-allowed transition"
          >
            {aiLoading ? (
              <span className="flex items-center justify-center">
                <svg className="animate-spin -ml-1 mr-3 h-5 w-5 text-white" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24">
                  <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"></circle>
                  <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
                </svg>
                Analyzing with AI...
              </span>
            ) : (
              'Analyze with AI'
            )}
          </button>
        </form>

        {aiError && (
          <div className="mt-4 bg-red-500/10 border border-red-500/30 rounded-xl p-4">
            <div className="flex items-center">
              <svg className="h-5 w-5 text-red-500 mr-2" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20" fill="currentColor">
                <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zM8.707 7.293a1 1 0 00-1.414 1.414L8.586 10l-1.293 1.293a1 1 0 101.414 1.414L10 11.414l1.293 1.293a1 1 0 001.414-1.414L11.414 10l1.293-1.293a1 1 0 00-1.414-1.414L10 8.586 8.707 7.293z" clipRule="evenodd" />
              </svg>
              <p className="text-red-300 font-medium">{aiError}</p>
            </div>
          </div>
        )}
      </div>

      {aiData && (
        <div className="mt-6">
          <AIModificationCard aiData={aiData} loading={aiLoading} error={aiError} />
        </div>
      )}

      {/* Automated Validation Section */}
      {aiData && (
        <div className="bg-[#10151f] rounded-xl shadow-sm p-6 mt-6">
          <h2 className="text-xl font-bold text-slate-100 mb-4 flex items-center">
            <svg className="w-6 h-6 mr-2 text-blue-600" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
            </svg>
            Automated Validation
          </h2>

          <form onSubmit={handleValidation} className="space-y-4">
            <div className="bg-slate-800/40 rounded-xl p-4">
              <p className="text-sm text-slate-400">
                <span className="font-medium">Target Files:</span> {(aiData.target_files || []).join(', ') || '—'}
              </p>
              <p className="text-sm text-slate-400 mt-2">
                <span className="font-medium">Risk Level:</span> {riskData?.risk_level || 'Medium'}
              </p>
              <p className="text-sm text-slate-400 mt-2 break-all">
                <span className="font-medium">Preview:</span> {(aiData.preview || '(generated on validate)').slice(0, 300)}
              </p>
            </div>

            <button
              type="submit"
              disabled={validationLoading}
              className="w-full bg-blue-600 text-white py-3 px-6 rounded-xl font-medium hover:bg-blue-700 focus:ring-2 focus:ring-blue-500 focus:ring-offset-2 disabled:opacity-50 disabled:cursor-not-allowed transition"
            >
              {validationLoading ? (
                <span className="flex items-center justify-center">
                  <svg className="animate-spin -ml-1 mr-3 h-5 w-5 text-white" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24">
                    <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"></circle>
                    <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
                  </svg>
                  Running Validation...
                </span>
              ) : (
                'Run Validation'
              )}
            </button>
          </form>

          {validationError && (
            <div className="mt-4 bg-red-500/10 border border-red-500/30 rounded-xl p-4">
              <div className="flex items-center">
                <svg className="h-5 w-5 text-red-500 mr-2" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20" fill="currentColor">
                  <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zM8.707 7.293a1 1 0 00-1.414 1.414L8.586 10l-1.293 1.293a1 1 0 101.414 1.414L10 11.414l1.293 1.293a1 1 0 001.414-1.414L11.414 10l1.293-1.293a1 1 0 00-1.414-1.414L10 8.586 8.707 7.293z" clipRule="evenodd" />
                </svg>
                <p className="text-red-300 font-medium">{validationError}</p>
              </div>
            </div>
          )}
        </div>
      )}

      {validationData && (
        <div className="mt-6">
          <ValidationReportCard validationData={validationData} loading={validationLoading} error={validationError} />
        </div>
      )}

      {/* Commit Section */}
      {validationData && validationData.overall_status !== 'FAILED' && (
        <div className="bg-[#10151f] rounded-xl shadow-sm p-6 mt-6">
          <h2 className="text-xl font-bold text-slate-100 mb-4 flex items-center">
            <svg className="w-6 h-6 mr-2 text-indigo-600" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z" />
            </svg>
            Commit Changes
          </h2>

          {/* Approval gate status */}
          <div className="mb-4 rounded-xl border p-4"
               style={{ borderColor: modRecord?.status === 'approved' ? '#86efac' : modRecord?.status === 'rejected' ? '#fca5a5' : '#e5e7eb',
                        backgroundColor: modRecord?.status === 'approved' ? '#f0fdf4' : modRecord?.status === 'rejected' ? '#fef2f2' : '#f9fafb' }}>
            <p className="text-sm font-medium text-slate-100 mb-1">Modification Approval</p>
            {!modRecord && (
              <p className="text-sm text-slate-500">{approvalError || 'Registering modification for approval…'}</p>
            )}
            {modRecord && (
              <>
                <p className="text-sm text-slate-400">
                  Status: <span className="font-semibold uppercase">{modRecord.status}</span>
                  {modRecord.branch ? ` · Branch: ${modRecord.branch}` : ''}
                  {modRecord.commit_sha ? ` · SHA: ${String(modRecord.commit_sha).slice(0, 8)}` : ''}
                </p>
                {modRecord.status === 'pending' && (
                  <p className="text-sm text-amber-700 mt-1">This modification is awaiting your approval before it can be committed.</p>
                )}
                {modRecord.status === 'rejected' && (
                  <p className="text-sm text-red-300 mt-1">
                    Rejected{modRecord.decision_reason ? `: ${modRecord.decision_reason}` : '.'}
                  </p>
                )}
                {modRecord.status === 'approved' && (
                  <p className="text-sm text-emerald-300 mt-1">Approved — commit is now enabled.</p>
                )}
                {(modRecord.status === 'pending' || modRecord.status === 'rejected') && (
                  <div className="flex gap-2 mt-3">
                    {modRecord.status === 'pending' ? (
                      <>
                        <button type="button" disabled={approvalBusy}
                          onClick={() => handleApprovalDecision('approve')}
                          className="px-4 py-1.5 bg-emerald-600 text-white text-sm rounded hover:bg-emerald-500 disabled:opacity-50">
                          Approve
                        </button>
                        <button type="button" disabled={approvalBusy}
                          onClick={() => handleApprovalDecision('reject')}
                          className="px-4 py-1.5 bg-red-600 text-white text-sm rounded hover:bg-red-700 disabled:opacity-50">
                          Reject
                        </button>
                      </>
                    ) : (
                      <button type="button" disabled={approvalBusy}
                        onClick={async () => {
                          setApprovalBusy(true);
                          try {
                            const res = await api.createModificationRecord({
                              repository_url: data.repository_url,
                              change_request: changeRequest,
                              preview: aiData.preview,
                              target_files: aiData.target_files || [],
                              risk_level: riskData?.risk_level || 'Medium',
                            });
                            setModRecord(res.record);
                            setModPreview(aiData.preview);
                          } catch (err) { setApprovalError(err.message); }
                          finally { setApprovalBusy(false); }
                        }}
                        className="px-4 py-1.5 bg-indigo-600 text-white text-sm rounded hover:bg-indigo-700 disabled:opacity-50">
                        Request new approval
                      </button>
                    )}
                  </div>
                )}
              </>
            )}
            {approvalError && <p className="text-sm text-red-400 mt-1">{approvalError}</p>}
          </div>

          <form onSubmit={handleCreateCommit} className="space-y-4">
            <div className="bg-slate-800/40 rounded-xl p-4">
              <p className="text-sm text-slate-400">
                <span className="font-medium">Change Request:</span> {changeRequest}
              </p>
              <p className="text-sm text-slate-400 mt-2">
                <span className="font-medium">Validation Status:</span> {validationData.overall_status}
              </p>
              <p className="text-sm text-slate-400 mt-2">
                <span className="font-medium">Target Files:</span> {aiData?.target_files?.join(', ') || 'N/A'}
              </p>
            </div>

            <button
              type="submit"
              disabled={commitLoading || !modRecord || modRecord.status !== 'approved'}
              className="w-full bg-indigo-600 text-white py-3 px-6 rounded-xl font-medium hover:bg-indigo-700 focus:ring-2 focus:ring-indigo-500 focus:ring-offset-2 disabled:opacity-50 disabled:cursor-not-allowed transition"
            >
              {commitLoading ? (
                <span className="flex items-center justify-center">
                  <svg className="animate-spin -ml-1 mr-3 h-5 w-5 text-white" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24">
                    <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"></circle>
                    <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
                  </svg>
                  Creating Commit...
                </span>
              ) : (
                'Create Commit'
              )}
            </button>
          </form>

          {commitError && (
            <div className="mt-4 bg-red-500/10 border border-red-500/30 rounded-xl p-4">
              <div className="flex items-center">
                <svg className="h-5 w-5 text-red-500 mr-2" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20" fill="currentColor">
                  <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zM8.707 7.293a1 1 0 00-1.414 1.414L8.586 10l-1.293 1.293a1 1 0 101.414 1.414L10 11.414l1.293 1.293a1 1 0 001.414-1.414L11.414 10l1.293-1.293a1 1 0 00-1.414-1.414L10 8.586 8.707 7.293z" clipRule="evenodd" />
                </svg>
                <p className="text-red-300 font-medium">{commitError}</p>
              </div>
            </div>
          )}
        </div>
      )}

      {commitData && (
        <div className="mt-6 bg-emerald-500/10 border border-emerald-500/30 rounded-xl p-4">
          <div className="flex items-center">
            <svg className="h-5 w-5 text-green-500 mr-2" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20" fill="currentColor">
              <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.707-9.293a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z" clipRule="evenodd" />
            </svg>
            <p className="text-emerald-300 font-medium">Commit created successfully: {commitData.commit_id}</p>
          </div>
        </div>
      )}

      {/* Commit History Section */}
      <div className="mt-6">
        <CommitHistoryCard
          commitHistory={commitHistory}
          loading={commitHistoryLoading}
          error={commitHistoryError}
          onRollback={handleRollback}
        />
      </div>

      {/* Rollback Result Section */}
      {rollbackData && (
        <div className="mt-6">
          <RollbackCard rollbackData={rollbackData} loading={rollbackLoading} error={rollbackError} />
        </div>
      )}
    </>
  );
}

export default RepositoryInfo;
