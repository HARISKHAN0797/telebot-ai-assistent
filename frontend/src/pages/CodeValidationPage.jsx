import { useState } from 'react';
import { api } from '../services/api'
import { Input, Textarea } from '../components/ui.jsx';

function CodeValidationPage() {
  const [targetFiles, setTargetFiles] = useState('');
  const [riskLevel, setRiskLevel] = useState('Medium');
  const [codePreview, setCodePreview] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [validationResult, setValidationResult] = useState(null);

  const handleValidateCode = async (e) => {
    e.preventDefault();

    if (!codePreview.trim()) {
      setError('Please enter Python code to validate');
      return;
    }

    const filesList = targetFiles
      .split(',')
      .map(f => f.trim())
      .filter(f => f.length > 0);

    if (filesList.length === 0) {
      setError('Please enter at least one target file (comma-separated)');
      return;
    }

    setLoading(true);
    setError(null);
    setValidationResult(null);

    try {
      const response = await api.validateTesting(
        filesList,
        riskLevel,
        codePreview
      );
      setValidationResult(response);
    } catch (err) {
      const errorMessage = err.message || 'Validation failed';
      setError(errorMessage);
    } finally {
      setLoading(false);
    }
  };

  const getStatusColor = (status) => {
    switch (status.toLowerCase()) {
      case 'pass':
      case 'ready':
        return 'bg-emerald-500/15 text-emerald-300';
      case 'fail':
      case 'failed':
        return 'bg-red-500/100/15 text-red-300';
      case 'needs_review':
        return 'bg-amber-500/15 text-amber-300';
      default:
        return 'bg-slate-800/60 text-slate-100';
    }
  };

  return (
    <div className="py-8 px-4">
      <div className="max-w-6xl mx-auto">
        <h1 className="text-3xl font-bold text-slate-100 mb-8 flex items-center">
          <svg className="w-8 h-8 mr-3 text-blue-600" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
          </svg>
          Code Validation
        </h1>

        {/* Input Form */}
        <div className="rounded-xl border border-slate-800/70 bg-[#10151f] shadow-sm p-6 mb-6">
          <form onSubmit={handleValidateCode} className="space-y-4">
            <div>
              <label htmlFor="targetFiles" className="block text-sm font-medium text-slate-300 mb-2">
                Target Files (comma-separated)
              </label>
              <Input
                type="text"
                id="targetFiles"
                value={targetFiles}
                onChange={(e) => setTargetFiles(e.target.value)}
                placeholder="auth.py, user.py, validation.py"
                disabled={loading}
              />
              <p className="mt-2 text-sm text-slate-500">
                Example: auth.py, user.py, validation.py
              </p>
            </div>

            <div>
              <label htmlFor="riskLevel" className="block text-sm font-medium text-slate-300 mb-2">
                Risk Level
              </label>
              <select
                id="riskLevel"
                value={riskLevel}
                onChange={(e) => setRiskLevel(e.target.value)}
                className="w-full px-4 py-3 border border-slate-700/60 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-transparent outline-none transition"
                disabled={loading}
              >
                <option value="Low">Low</option>
                <option value="Medium">Medium</option>
                <option value="High">High</option>
              </select>
            </div>

            <div>
              <label htmlFor="codePreview" className="block text-sm font-medium text-slate-300 mb-2">
                Python Code Preview
              </label>
              <Textarea
                id="codePreview"
                value={codePreview}
                onChange={(e) => setCodePreview(e.target.value)}
                placeholder="Paste your Python code here for syntax validation..."
                className="font-mono"
                rows={12}
                disabled={loading}
              />
              <p className="mt-2 text-sm text-slate-500">
                Enter Python code to validate syntax and check for common issues
              </p>
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full bg-blue-600 text-white py-3 px-6 rounded-xl font-medium hover:bg-blue-500 focus:ring-2 focus:ring-blue-500  disabled:opacity-50 disabled:cursor-not-allowed transition"
            >
              {loading ? (
                <span className="flex items-center justify-center">
                  <svg className="animate-spin -ml-1 mr-3 h-5 w-5 text-white" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24">
                    <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"></circle>
                    <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
                  </svg>
                  Validating Code...
                </span>
              ) : (
                'Validate Code'
              )}
            </button>
          </form>

          {error && (
            <div className="mt-4 bg-red-500/10 border border-red-500/30 rounded-xl p-4">
              <div className="flex items-center">
                <svg className="h-5 w-5 text-red-500 mr-2" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20" fill="currentColor">
                  <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zM8.707 7.293a1 1 0 00-1.414 1.414L8.586 10l-1.293 1.293a1 1 0 101.414 1.414L10 11.414l1.293 1.293a1 1 0 001.414-1.414L11.414 10l1.293-1.293a1 1 0 00-1.414-1.414L10 8.586 8.707 7.293z" clipRule="evenodd" />
                </svg>
                <p className="text-red-300 font-medium">{error}</p>
              </div>
            </div>
          )}
        </div>

        {/* Validation Results */}
        {validationResult && (
          <div className="rounded-xl border border-slate-800/70 bg-[#10151f] shadow-sm p-6 mb-6">
            <h2 className="text-xl font-bold text-slate-100 mb-4 flex items-center">
              <svg className="w-6 h-6 mr-2 text-blue-600" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
              Validation Results
            </h2>

            <div className="space-y-4">
              {/* Syntax Check */}
              <div className="flex items-center justify-between p-4 bg-slate-800/40 rounded-xl">
                <div>
                  <h3 className="text-sm font-medium text-slate-300">Syntax Check</h3>
                  <p className="text-xs text-slate-500">Python syntax validation using ast.parse()</p>
                </div>
                <span className={`inline-flex items-center px-3 py-1 rounded-full text-sm font-medium ${getStatusColor(validationResult.syntax_check)}`}>
                  {validationResult.syntax_check}
                </span>
              </div>

              {/* Validation Check */}
              <div className="flex items-center justify-between p-4 bg-slate-800/40 rounded-xl">
                <div>
                  <h3 className="text-sm font-medium text-slate-300">Validation Check</h3>
                  <p className="text-xs text-slate-500">Code quality and best practices</p>
                </div>
                <span className={`inline-flex items-center px-3 py-1 rounded-full text-sm font-medium ${getStatusColor(validationResult.validation_check)}`}>
                  {validationResult.validation_check}
                </span>
              </div>

              {/* Overall Status */}
              <div className="flex items-center justify-between p-4 bg-slate-800/40 rounded-xl">
                <div>
                  <h3 className="text-sm font-medium text-slate-300">Overall Status</h3>
                  <p className="text-xs text-slate-500">Combined validation result</p>
                </div>
                <span className={`inline-flex items-center px-3 py-1 rounded-full text-sm font-medium ${getStatusColor(validationResult.overall_status)}`}>
                  {validationResult.overall_status}
                </span>
              </div>

              {/* Recommendation */}
              <div className="p-4 bg-blue-500/10 rounded-xl">
                <h3 className="text-sm font-medium text-slate-300 mb-2">Recommendation</h3>
                <p className="text-sm text-slate-100">{validationResult.recommendation}</p>
              </div>

              {/* Issues */}
              {validationResult.issues && validationResult.issues.length > 0 && (
                <div className="p-4 bg-red-500/10 rounded-xl">
                  <h3 className="text-sm font-medium text-slate-300 mb-2">Issues Detected</h3>
                  <ul className="space-y-2">
                    {validationResult.issues.map((issue, index) => (
                      <li key={index} className="flex items-start text-sm text-red-800">
                        <svg className="w-4 h-4 mr-2 mt-0.5 flex-shrink-0" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20" fill="currentColor">
                          <path fillRule="evenodd" d="M18 10a8 8 0 11-16 0 8 8 0 0116 0zm-7 4a1 1 0 11-2 0 1 1 0 012 0zm-1-9a1 1 0 00-1 1v4a1 1 0 102 0V6a1 1 0 00-1-1z" clipRule="evenodd" />
                        </svg>
                        {issue}
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              <div className="mt-4 p-4 bg-slate-800/60 rounded-xl">
                <p className="text-xs text-slate-400">
                  <strong>Note:</strong> This validation performs static analysis only: Python syntax checking via ast.parse(). It does NOT execute tests, run code, or perform runtime validation.
                  It does not execute a full test suite or run the code in a runtime environment.
                </p>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

export default CodeValidationPage;
