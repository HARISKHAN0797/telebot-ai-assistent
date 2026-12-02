function CommitHistoryCard({ commitHistory, loading, error, onRollback }) {
  const getStatusColor = (status) => {
    switch (status.toUpperCase()) {
      case 'COMMITTED':
        return 'text-green-600 bg-green-50 border-green-200';
      case 'PUSHED':
        return 'text-blue-600 bg-blue-50 border-blue-200';
      case 'ROLLED_BACK':
        return 'text-yellow-600 bg-yellow-50 border-yellow-200';
      case 'PENDING':
        return 'text-blue-600 bg-blue-50 border-blue-200';
      default:
        return 'text-gray-600 bg-gray-50 border-gray-200';
    }
  };

  const getRiskColor = (risk) => {
    switch (risk.toLowerCase()) {
      case 'low':
        return 'text-green-600 bg-green-50';
      case 'medium':
        return 'text-yellow-600 bg-yellow-50';
      case 'high':
        return 'text-red-600 bg-red-50';
      default:
        return 'text-gray-600 bg-gray-50';
    }
  };

  const formatDate = (timestamp) => {
    try {
      const date = new Date(timestamp);
      return date.toLocaleString();
    } catch {
      return timestamp;
    }
  };

  if (loading) {
    return (
      <div className="bg-white rounded-lg shadow-md p-6">
        <h2 className="text-xl font-bold text-gray-800 mb-4 flex items-center">
          <svg className="w-6 h-6 mr-2 text-indigo-600" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z" />
          </svg>
          Commit History
        </h2>
        <div className="space-y-3">
          {[1, 2, 3].map((i) => (
            <div key={i} className="h-16 bg-gray-200 rounded animate-pulse" />
          ))}
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="bg-white rounded-lg shadow-md p-6">
        <h2 className="text-xl font-bold text-gray-800 mb-4 flex items-center">
          <svg className="w-6 h-6 mr-2 text-indigo-600" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z" />
          </svg>
          Commit History
        </h2>
        <div className="bg-red-50 border border-red-200 rounded-lg p-4">
          <div className="flex items-center">
            <svg className="h-5 w-5 text-red-500 mr-2" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20" fill="currentColor">
              <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zM8.707 7.293a1 1 0 00-1.414 1.414L8.586 10l-1.293 1.293a1 1 0 101.414 1.414L10 11.414l1.293 1.293a1 1 0 001.414-1.414L11.414 10l1.293-1.293a1 1 0 00-1.414-1.414L10 8.586 8.707 7.293z" clipRule="evenodd" />
            </svg>
            <p className="text-red-700 font-medium">{error}</p>
          </div>
        </div>
      </div>
    );
  }

  if (!commitHistory || !commitHistory.success || commitHistory.commits.length === 0) {
    return (
      <div className="bg-white rounded-lg shadow-md p-6">
        <h2 className="text-xl font-bold text-gray-800 mb-4 flex items-center">
          <svg className="w-6 h-6 mr-2 text-indigo-600" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z" />
          </svg>
          Commit History
        </h2>
        <div className="bg-gray-50 border border-gray-200 rounded-lg p-4">
          <p className="text-gray-600">No commits yet. Create a commit to see history.</p>
        </div>
      </div>
    );
  }

  return (
    <div className="bg-white rounded-lg shadow-md p-6">
      <h2 className="text-xl font-bold text-gray-800 mb-4 flex items-center">
        <svg className="w-6 h-6 mr-2 text-indigo-600" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke="currentColor">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z" />
        </svg>
        Commit History
        <span className="ml-2 text-sm font-normal text-gray-500">
          ({commitHistory.total_count} commits)
        </span>
      </h2>

      <div className="space-y-4 max-h-96 overflow-y-auto">
        {commitHistory.commits.map((commit, index) => (
          <div key={commit.commit_id} className="border border-gray-200 rounded-lg p-4 hover:bg-gray-50 transition">
            <div className="flex items-start justify-between mb-2">
              <div className="flex-1">
                <div className="flex items-center mb-1">
                  <span className="font-mono text-sm text-indigo-600 mr-2">{commit.commit_id}</span>
                  <span className={`px-2 py-1 rounded-full text-xs font-medium ${getStatusColor(commit.status)}`}>
                    {commit.status}
                  </span>
                </div>
                <p className="text-sm text-gray-600 mb-1">{commit.change_request}</p>
                <p className="text-xs text-gray-400">{formatDate(commit.timestamp)}</p>
                {commit.git_sha && (
                  <p className="text-xs text-gray-500 font-mono mt-1">Git SHA: {commit.git_sha.substring(0, 8)}...</p>
                )}
              </div>
              {(commit.status === 'COMMITTED' || commit.status === 'PUSHED') && onRollback && (
                <button
                  onClick={() => onRollback(commit.commit_id)}
                  className="ml-4 px-3 py-1 bg-yellow-500 text-white text-sm rounded hover:bg-yellow-600 transition"
                >
                  Rollback
                </button>
              )}
            </div>

            <div className="flex flex-wrap gap-2 mb-2">
              {commit.target_files.slice(0, 3).map((file, fileIndex) => (
                <span key={fileIndex} className="px-2 py-1 bg-gray-100 text-gray-700 rounded text-xs">
                  {file}
                </span>
              ))}
              {commit.target_files.length > 3 && (
                <span className="px-2 py-1 bg-gray-100 text-gray-700 rounded text-xs">
                  +{commit.target_files.length - 3} more
                </span>
              )}
            </div>

            <div className="flex items-center gap-2">
              <span className={`px-2 py-1 rounded text-xs font-medium ${getRiskColor(commit.risk_level)}`}>
                {commit.risk_level} Risk
              </span>
              <span className={`px-2 py-1 rounded text-xs font-medium ${
                commit.validation_status === 'READY' ? 'bg-green-100 text-green-700' :
                commit.validation_status === 'NEEDS_REVIEW' ? 'bg-yellow-100 text-yellow-700' :
                'bg-red-100 text-red-700'
              }`}>
                {commit.validation_status}
              </span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

export default CommitHistoryCard;
