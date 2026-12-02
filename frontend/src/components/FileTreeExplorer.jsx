import { useState } from 'react';

function TreeNode({ node, level = 0 }) {
  const [isExpanded, setIsExpanded] = useState(false);
  const isDirectory = node.type === 'directory';

  const handleClick = () => {
    if (isDirectory) {
      setIsExpanded(!isExpanded);
    }
  };

  const fileColor = () => {
    const ext = (node.name.split('.').pop() || '').toLowerCase();
    const map = { py: 'text-sky-400', js: 'text-amber-300', jsx: 'text-cyan-300', ts: 'text-blue-400',
      tsx: 'text-blue-400', json: 'text-yellow-300', md: 'text-slate-300', yml: 'text-violet-300',
      yaml: 'text-violet-300', toml: 'text-orange-300', html: 'text-orange-400', css: 'text-pink-400',
      sh: 'text-emerald-300', txt: 'text-slate-400' };
    return map[ext] || 'text-slate-400';
  };

  const getIcon = () => {
    if (isDirectory) {
      return (
        <svg
          className={`w-4 h-4 mr-2 ${isExpanded ? 'text-amber-400' : 'text-amber-500/80'}`}
          xmlns="http://www.w3.org/2000/svg"
          fill="currentColor"
          viewBox="0 0 20 20"
        >
          <path d="M2 6a2 2 0 012-2h5l2 2h5a2 2 0 012 2v6a2 2 0 01-2 2H4a2 2 0 01-2-2V6z" />
        </svg>
      );
    }

    return (
      <svg
        className={`w-4 h-4 mr-2 ${fileColor()}`}
        xmlns="http://www.w3.org/2000/svg"
        fill="none"
        viewBox="0 0 24 24"
        stroke="currentColor"
      >
        <path
          strokeLinecap="round"
          strokeLinejoin="round"
          strokeWidth={2}
          d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"
        />
      </svg>
    );
  };

  const getChevron = () => {
    if (!isDirectory) return null;

    return (
      <svg
        className={`w-4 h-4 mr-1 transition-transform ${isExpanded ? 'rotate-90' : ''}`}
        xmlns="http://www.w3.org/2000/svg"
        fill="none"
        viewBox="0 0 24 24"
        stroke="currentColor"
      >
        <path
          strokeLinecap="round"
          strokeLinejoin="round"
          strokeWidth={2}
          d="M9 5l7 7-7 7"
        />
      </svg>
    );
  };

  return (
    <div>
      <div
        className={`flex items-center py-1 px-2 hover:bg-slate-800/60 cursor-pointer rounded transition-colors ${
          isDirectory ? 'font-medium' : ''
        }`}
        style={{ paddingLeft: `${level * 16 + 8}px` }}
        onClick={handleClick}
      >
        {getChevron()}
        {getIcon()}
        <span className="text-sm text-slate-300">{node.name}</span>
      </div>

      {isExpanded && node.children && node.children.length > 0 && (
        <div>
          {node.children.map((child, index) => (
            <TreeNode key={`${child.name}-${index}`} node={child} level={level + 1} />
          ))}
        </div>
      )}
    </div>
  );
}

function FileTreeExplorer({ tree, loading, error }) {
  if (loading) {
    return (
      <div className="bg-[#10151f] rounded-xl shadow-sm p-6">
        <h2 className="text-xl font-bold text-slate-100 mb-4 flex items-center">
          <svg
            className="w-6 h-6 mr-2 text-indigo-600"
            xmlns="http://www.w3.org/2000/svg"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeWidth={2}
              d="M3 7v10a2 2 0 002 2h14a2 2 0 002-2V9a2 2 0 00-2-2h-6l-2-2H5a2 2 0 00-2 2z"
            />
          </svg>
          Repository Structure
        </h2>
        <div className="space-y-2">
          {[1, 2, 3].map((i) => (
            <div key={i} className="h-8 bg-slate-700/50 rounded animate-pulse" />
          ))}
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="bg-[#10151f] rounded-xl shadow-sm p-6">
        <h2 className="text-xl font-bold text-slate-100 mb-4 flex items-center">
          <svg
            className="w-6 h-6 mr-2 text-indigo-600"
            xmlns="http://www.w3.org/2000/svg"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeWidth={2}
              d="M3 7v10a2 2 0 002 2h14a2 2 0 002-2V9a2 2 0 00-2-2h-6l-2-2H5a2 2 0 00-2 2z"
            />
          </svg>
          Repository Structure
        </h2>
        <div className="bg-red-500/10 border border-red-500/30 rounded-xl p-4">
          <div className="flex items-center">
            <svg
              className="h-5 w-5 text-red-500 mr-2"
              xmlns="http://www.w3.org/2000/svg"
              viewBox="0 0 20 20"
              fill="currentColor"
            >
              <path
                fillRule="evenodd"
                d="M10 18a8 8 0 100-16 8 8 0 000 16zM8.707 7.293a1 1 0 00-1.414 1.414L8.586 10l-1.293 1.293a1 1 0 101.414 1.414L10 11.414l1.293 1.293a1 1 0 001.414-1.414L11.414 10l1.293-1.293a1 1 0 00-1.414-1.414L10 8.586 8.707 7.293z"
                clipRule="evenodd"
              />
            </svg>
            <p className="text-red-300 font-medium">{error}</p>
          </div>
        </div>
      </div>
    );
  }

  if (!tree || tree.length === 0) {
    return (
      <div className="bg-[#10151f] rounded-xl shadow-sm p-6">
        <h2 className="text-xl font-bold text-slate-100 mb-4 flex items-center">
          <svg
            className="w-6 h-6 mr-2 text-indigo-600"
            xmlns="http://www.w3.org/2000/svg"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeWidth={2}
              d="M3 7v10a2 2 0 002 2h14a2 2 0 002-2V9a2 2 0 00-2-2h-6l-2-2H5a2 2 0 00-2 2z"
            />
          </svg>
          Repository Structure
        </h2>
        <div className="bg-slate-800/40 border border-slate-700/60 rounded-xl p-4">
          <p className="text-slate-400 text-center">No file structure available</p>
        </div>
      </div>
    );
  }

  return (
    <div className="bg-[#10151f] rounded-xl shadow-sm p-6">
      <h2 className="text-xl font-bold text-slate-100 mb-4 flex items-center">
        <svg
          className="w-6 h-6 mr-2 text-indigo-600"
          xmlns="http://www.w3.org/2000/svg"
          fill="none"
          viewBox="0 0 24 24"
          stroke="currentColor"
        >
          <path
            strokeLinecap="round"
            strokeLinejoin="round"
            strokeWidth={2}
            d="M3 7v10a2 2 0 002 2h14a2 2 0 002-2V9a2 2 0 00-2-2h-6l-2-2H5a2 2 0 00-2 2z"
          />
        </svg>
        Repository Structure
      </h2>
      <div className="bg-slate-800/40 rounded-xl p-4 max-h-96 overflow-y-auto">
        {tree.map((node, index) => (
          <TreeNode key={`${node.name}-${index}`} node={node} />
        ))}
      </div>
    </div>
  );
}

export default FileTreeExplorer;
