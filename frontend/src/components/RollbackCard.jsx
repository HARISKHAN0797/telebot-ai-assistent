function RollbackCard({ rollbackData, loading, error }) {
  if (!rollbackData && !loading && !error) {
    return null;
  }

  if (loading) {
    return (
      <div className="bg-white rounded-lg shadow-md p-6">
        <h2 className="text-xl font-bold text-gray-800 mb-4 flex items-center">
          <svg className="w-6 h-6 mr-2 text-orange-600" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M3 10h10a8 8 0 018 8v2M3 10l6 6m-6-6l6-6" />
          </svg>
          Rollback Result
        </h2>
        <div className="h-16 bg-gray-200 rounded animate-pulse" />
      </div>
    );
  }

  if (error) {
    return (
      <div className="bg-white rounded-lg shadow-md p-6">
        <h2 className="text-xl font-bold text-gray-800 mb-4 flex items-center">
          <svg className="w-6 h-6 mr-2 text-orange-600" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M3 10h10a8 8 0 018 8v2M3 10l6 6m-6-6l6-6" />
          </svg>
          Rollback Result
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

  if (!rollbackData || !rollbackData.success) {
    return null;
  }

  const formatDate = (timestamp) => {
    try {
      const date = new Date(timestamp);
      return date.toLocaleString();
    } catch {
      return timestamp;
    }
  };

  return (
    <div className="bg-white rounded-lg shadow-md p-6">
      <h2 className="text-xl font-bold text-gray-800 mb-4 flex items-center">
        <svg className="w-6 h-6 mr-2 text-orange-600" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke="currentColor">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M3 10h10a8 8 0 018 8v2M3 10l6 6m-6-6l6-6" />
        </svg>
        Rollback Result
      </h2>

      <div className="bg-green-50 border border-green-200 rounded-lg p-4 mb-4">
        <div className="flex items-center">
          <svg className="h-6 w-6 text-green-600 mr-2" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
          </svg>
          <p className="text-green-800 font-medium">{rollbackData.message}</p>
        </div>
      </div>

      <div className="space-y-3">
        <div className="flex items-center">
          <span className="text-gray-600 font-medium w-48">Rollback Commit ID:</span>
          <span className="font-mono text-sm text-indigo-600">{rollbackData.rollback_commit_id}</span>
        </div>
        {rollbackData.git_sha && (
          <div className="flex items-center">
            <span className="text-gray-600 font-medium w-48">Git SHA:</span>
            <span className="font-mono text-sm text-gray-800">{rollbackData.git_sha.substring(0, 8)}...</span>
          </div>
        )}
        <div className="flex items-center">
          <span className="text-gray-600 font-medium w-48">Original Commit ID:</span>
          <span className="font-mono text-sm text-gray-800">{rollbackData.original_commit_id}</span>
        </div>
        {rollbackData.original_git_sha && (
          <div className="flex items-center">
            <span className="text-gray-600 font-medium w-48">Original Git SHA:</span>
            <span className="font-mono text-sm text-gray-800">{rollbackData.original_git_sha.substring(0, 8)}...</span>
          </div>
        )}
        <div className="flex items-center">
          <span className="text-gray-600 font-medium w-48">Timestamp:</span>
          <span className="text-sm text-gray-800">{formatDate(rollbackData.timestamp)}</span>
        </div>
        {rollbackData.branch && (
          <div className="flex items-center">
            <span className="text-gray-600 font-medium w-48">Branch:</span>
            <span className="text-sm text-gray-800">{rollbackData.branch}</span>
          </div>
        )}
      </div>
    </div>
  );
}

export default RollbackCard;
