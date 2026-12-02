import { useState, useEffect } from 'react';
import { api } from '../services/api';
import { Input, Textarea, Button, Card, Badge, EmptyState, Skeleton } from '../components/ui.jsx';
import { Sparkles, FolderGit2, GitBranch, Loader2, FileCode2, ShieldAlert, CheckCircle2, XCircle, CircleDot } from 'lucide-react';

const riskTone = (level) => level === 'High' ? 'red' : level === 'Medium' ? 'amber' : 'green';
const riskText = (level) => level === 'High' ? 'text-red-400' : level === 'Medium' ? 'text-amber-400' : 'text-emerald-400';
const statusTone = (s) => s === 'READY' ? 'green' : s === 'NEEDS_REVIEW' ? 'amber' : 'red';

function parseRepo(url) {
  const m = (url || '').match(/github\.com\/([^/]+)\/([^/?#]+)/);
  return m ? { owner: m[1], name: m[2] } : null;
}

// ---------- Side-by-side diff viewer ----------
function DiffViewer({ preview }) {
  if (!preview) return null;
  const { file, unified_diff, changes } = preview;
  const hasUnifiedDiff = unified_diff && unified_diff.trim();
  const rows = [];
  if (hasUnifiedDiff) {
    let oldLine = null, newLine = null;
    for (const line of unified_diff.split(String.fromCharCode(10))) {
      const hunk = line.match(/^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@/);
      if (hunk) { oldLine = +hunk[1]; newLine = +hunk[2]; continue; }
      if (line.startsWith('---') || line.startsWith('+++') || line.startsWith('diff ') || line.startsWith('index ')) continue;
      if (line.startsWith('-')) { rows.push({ type: 'del', old: line.slice(1), ln: oldLine, nn: null }); if (oldLine !== null) oldLine++; }
      else if (line.startsWith('+')) { rows.push({ type: 'add', old: null, new: line.slice(1), ln: null, nn: newLine }); if (newLine !== null) newLine++; }
      else {
        const ctx = line.startsWith(' ') ? line.slice(1) : line;
        rows.push({ type: 'ctx', old: ctx, new: ctx, ln: oldLine, nn: newLine });
        if (oldLine !== null) oldLine++; if (newLine !== null) newLine++;
      }
    }
  }
  return (
    <div className="rounded-xl border border-slate-800/70 overflow-hidden">
      <div className="bg-[#0d1526] px-4 py-2 flex items-center gap-2 border-b border-slate-800/60">
        <FileCode2 size={14} className="text-amber-300" />
        <span className="text-amber-300 font-mono text-sm">{file || 'unknown file'}</span>
        <span className="ml-auto text-slate-500 text-xs">{changes?.length ?? 0} change(s) · side-by-side</span>
      </div>
      {hasUnifiedDiff && rows.length ? (
        <div className="grid grid-cols-1 md:grid-cols-2 font-mono text-xs overflow-x-auto">
          <div className="border-b md:border-b-0 md:border-r border-slate-800/60">
            <div className="bg-red-500/10 text-red-300 text-[10px] uppercase px-3 py-1 border-b border-slate-800/60">Before</div>
            {rows.map((r, i) => (
              <div key={i} className={`flex ${r.type === 'del' ? 'bg-red-500/10' : 'bg-[#0a0e18]'}`}>
                <span className="w-10 text-right pr-2 text-slate-600 select-none">{r.ln ?? ''}</span>
                <span className={`flex-1 px-2 whitespace-pre ${r.type === 'del' ? 'text-red-300' : 'text-slate-400'}`}>{r.old ?? ''}</span>
              </div>
            ))}
          </div>
          <div>
            <div className="bg-emerald-500/10 text-emerald-300 text-[10px] uppercase px-3 py-1 border-b border-slate-800/60">After</div>
            {rows.map((r, i) => (
              <div key={i} className={`flex ${r.type === 'add' ? 'bg-emerald-500/10' : 'bg-[#0a0e18]'}`}>
                <span className="w-10 text-right pr-2 text-slate-600 select-none">{r.nn ?? ''}</span>
                <span className={`flex-1 px-2 whitespace-pre ${r.type === 'add' ? 'text-emerald-300' : 'text-slate-400'}`}>{r.new ?? ''}</span>
              </div>
            ))}
          </div>
        </div>
      ) : (
        <div className="p-4 space-y-3 bg-[#0a0e18]">
          {changes && changes.length > 0 ? changes.map((c, i) => (
            <div key={i} className="grid grid-cols-1 md:grid-cols-2 gap-2">
              <div className="rounded bg-red-500/10 p-2"><div className="text-red-400 text-xs mb-1">@@ line {c.line} @@</div><div className="text-red-300 whitespace-pre-wrap">{c.old || '(empty)'}</div></div>
              <div className="rounded bg-emerald-500/10 p-2"><div className="text-emerald-400 text-xs mb-1">new</div><div className="text-emerald-300 whitespace-pre-wrap">{c.new || '(empty)'}</div></div>
            </div>
          )) : <div className="text-slate-500 text-xs italic">No diff data available</div>}
        </div>
      )}
    </div>
  );
}

function AllChangesViewer({ allChanges }) {
  const [expanded, setExpanded] = useState(false);
  if (!allChanges || allChanges.length === 0) return null;
  const byFile = allChanges.reduce((acc, c) => { (acc[c.file] = acc[c.file] || []).push(c); return acc; }, {});
  return (
    <div className="mt-4">
      <button onClick={() => setExpanded(!expanded)}
        className="flex items-center gap-2 text-sm font-medium text-violet-300 hover:text-violet-200 transition">
        <svg className={`w-4 h-4 transition-transform ${expanded ? 'rotate-90' : ''}`} fill="none" viewBox="0 0 24 24" stroke="currentColor">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" />
        </svg>
        {expanded ? 'Hide' : 'Show'} all {allChanges.length} change(s) across {Object.keys(byFile).length} file(s)
      </button>
      {expanded && (
        <div className="mt-3 space-y-4">
          {Object.entries(byFile).map(([file, changes]) => (
            <div key={file} className="rounded-xl border border-slate-800/70 overflow-hidden font-mono text-xs">
              <div className="bg-[#0d1526] text-amber-300 px-4 py-1 border-b border-slate-800/60">{file}</div>
              <div className="bg-[#0a0e18] p-3 space-y-2">
                {changes.map((c, i) => (
                  <div key={i}>
                    <div className="text-blue-400">@@ line {c.line} @@</div>
                    {c.old && <div className="text-red-400">- {c.old}</div>}
                    {c.new && <div className="text-emerald-400">+ {c.new}</div>}
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function AICodeModificationPage() {
  const [repositoryUrl, setRepositoryUrl] = useState('');
  const [changeRequest, setChangeRequest] = useState('');
  const [loading, setLoading] = useState(false);
  const [generatingDiff, setGeneratingDiff] = useState(false);
  const [validating, setValidating] = useState(false);
  const [error, setError] = useState(null);
  const [aiAnalysis, setAiAnalysis] = useState(null);
  const [repoAccess, setRepoAccess] = useState(null);
  const [prResult, setPrResult] = useState(null);
  const [creatingPr, setCreatingPr] = useState(false);
  const [benchmark, setBenchmark] = useState(null);
  const [codeModification, setCodeModification] = useState(null);
  const [validationResult, setValidationResult] = useState(null);
  const [ghStatus, setGhStatus] = useState(null);

  useEffect(() => { api.getGitHubAuthStatus().then(setGhStatus).catch(() => setGhStatus(null)) }, []);
  useEffect(() => {
    if (!repo) { setRepoAccess(null); return }
    setRepoAccess(null)
    api.getRepoAccess(repositoryUrl).then(setRepoAccess).catch(() => setRepoAccess({ success: false }))
  }, [repositoryUrl, repo])

  const repo = parseRepo(repositoryUrl);
  const busy = loading || generatingDiff || validating;

  const handleGenerateChanges = async (e) => {
    e.preventDefault();
    if (!repositoryUrl.trim()) { setError('Please enter a repository URL'); return; }
    if (!changeRequest.trim()) { setError('Please enter a change request'); return; }
    setLoading(true); setError(null);
    setAiAnalysis(null); setCodeModification(null); setValidationResult(null);
    try {
      const aiResponse = await api.analyzeAI(repositoryUrl, changeRequest);
      setAiAnalysis(aiResponse);
    } catch (err) {
      const errorMessage = err.message || 'An error occurred';
      if (errorMessage.includes('503') || errorMessage.includes('UNAVAILABLE') || errorMessage.includes('high demand') ||
          errorMessage.includes('timed out') || errorMessage.includes('timeout')) {
        setError('AI provider is temporarily unavailable. Please try again later.');
      } else {
        setError(errorMessage);
      }
    } finally { setLoading(false); }
  };

  const handleGenerateDiff = async () => {
    if (!aiAnalysis || !aiAnalysis.target_files || aiAnalysis.target_files.length === 0) return;
    setGeneratingDiff(true); setError(null);
    try {
      const modResponse = await api.modifyCode(repositoryUrl, changeRequest, aiAnalysis.target_files);
      setCodeModification(modResponse);
    } catch (err) { setError(err.message || 'Failed to generate code modification'); }
    finally { setGeneratingDiff(false); }
  };

  const handleCreateDraftPR = async () => {
    if (!codeModification || !repositoryUrl) return;
    setCreatingPr(true); setError(null); setPrResult(null);
    try {
      const res = await api.createDraftPR({
        repo_url: repositoryUrl,
        changes: codeModification.all_changes || [],
        title: `TELEBOT: ${changeRequest.slice(0, 60)}`,
        body: `## TELEBOT AI Modification

**Summary:** ${codeModification.modification_summary || ''}

**Risk:** ${codeModification.risk_level}
**Files:** ${(codeModification.all_changes || []).map(c => c.file).join(', ')}

_Generated by TELEBOT — human review required before merge._`,
      });
      setPrResult(res);
    } catch (e) { setError(e.message || 'Draft PR creation failed'); }
    finally { setCreatingPr(false); }
  };

  const handleValidateCode = async () => {
    if (!aiAnalysis && !codeModification) return;
    setValidating(true); setError(null); setValidationResult(null);
    try {
      const targetFiles = aiAnalysis?.target_files || [];
      const riskLevel = codeModification?.risk_level || 'Medium';
      let previewText = aiAnalysis?.preview || '';
      if (codeModification?.all_changes && codeModification.all_changes.length > 0) {
        const snippets = codeModification.all_changes.filter((c) => c.new).map((c) => `# ${c.file || 'file'} line ${c.line || '?'}\n${c.new}`);
        if (snippets.length > 0) previewText = snippets.join('\n\n');
      }
      const validationResponse = await api.validateTesting(targetFiles, riskLevel, previewText);
      setValidationResult(validationResponse);
    } catch (err) {
      setError(err.message || 'Validation failed');
    } finally { setValidating(false); }
  };

  return (
    <div className="space-y-5 max-w-6xl">
      {/* Workspace header */}
      <div className="flex flex-wrap items-center gap-3">
        <div className="flex items-center gap-2">
          <Sparkles size={20} className="text-violet-400" />
          <h1 className="text-2xl font-bold text-white tracking-tight">AI Code Modification</h1>
        </div>
        {repo && (
          <div className="flex items-center gap-2 ml-2">
            <Badge tone="violet"><FolderGit2 size={11} className="mr-1" />{repo.owner}/{repo.name}</Badge>
            {ghStatus?.connected && <Badge tone="green"><GitBranch size={11} className="mr-1" />@{ghStatus.github_login}</Badge>}
            {repoAccess?.success && repoAccess.default_branch && (
              <Badge tone="blue"><GitBranch size={11} className="mr-1" />{repoAccess.default_branch}{repoAccess.latest_commit_sha ? ` · ${repoAccess.latest_commit_sha.slice(0, 7)}` : ''}</Badge>
            )}
            {repoAccess?.success && repoAccess.permissions && !repoAccess.permissions.push && (
              <Badge tone="amber"><ShieldAlert size={11} className="mr-1" />read-only access</Badge>
            )}
          </div>
        )}
        {codeModification && <Badge tone={riskTone(codeModification.risk_level)}>{codeModification.risk_level} risk</Badge>}
        {busy && <Badge tone="blue"><Loader2 size={11} className="mr-1 animate-spin" />Working…</Badge>}
      </div>

      <div className="grid lg:grid-cols-5 gap-5">
        {/* Change request panel */}
        <Card className="p-5 lg:col-span-2 h-fit">
          <h2 className="text-sm font-semibold text-white mb-1">Change request</h2>
          <p className="text-xs text-slate-500 mb-4">Describe the modification — TELEBOT analyzes the repo, then generates reviewable diffs.</p>
          <form onSubmit={handleGenerateChanges} className="space-y-4">
            <div>
              <label htmlFor="repositoryUrl" className="block text-xs font-medium text-slate-400 mb-1.5">Repository URL</label>
              <Input type="text" id="repositoryUrl" value={repositoryUrl}
                onChange={(e) => setRepositoryUrl(e.target.value)}
                placeholder="https://github.com/facebook/react" disabled={loading} />
            </div>
            <div>
              <label htmlFor="changeRequest" className="block text-xs font-medium text-slate-400 mb-1.5">What should change?</label>
              <Textarea id="changeRequest" value={changeRequest}
                onChange={(e) => setChangeRequest(e.target.value)}
                placeholder="e.g. Add email validation to the auth module, or update README with a usage example"
                rows={5} disabled={loading} />
            </div>
            <Button type="submit" disabled={loading || !repositoryUrl.trim() || !changeRequest.trim()} className="w-full">
              {loading ? <><Loader2 size={15} className="animate-spin" /> Analyzing repository & changes…</> : <><Sparkles size={15} /> Generate Changes</>}
            </Button>
          </form>
          {error && (
            <div className="mt-4 rounded-lg border border-red-500/30 bg-red-500/10 p-3 flex items-start gap-2">
              <XCircle size={15} className="text-red-400 mt-0.5 shrink-0" />
              <p className="text-sm text-red-300">{error}</p>
            </div>
          )}
        </Card>

        {/* Results column */}
        <div className="lg:col-span-3 space-y-5">
          {!aiAnalysis && !codeModification && !loading && (
            <Card><EmptyState icon="✦" title="No modification yet" hint="Enter a repository URL and describe the change to get AI-powered analysis and diffs." /></Card>
          )}
          {loading && <Card className="p-6"><Skeleton lines={5} /></Card>}

          {/* AI Analysis */}
          {aiAnalysis && !(aiAnalysis.target_files || []).length && (
            <Card className="p-5 border-emerald-500/30">
              <div className="flex items-center gap-2 mb-2">
                <CheckCircle2 size={16} className="text-emerald-400" />
                <h3 className="text-sm font-semibold text-white">No genuine improvement found</h3>
              </div>
              <p className="text-sm text-slate-400 mb-3">{aiAnalysis.modification_summary || 'The analysis found no safe, meaningful modification for this request.'}</p>
              {aiAnalysis.blast_radius?.per_file?.length > 0 && (
                <div className="text-xs text-slate-500">Inspected: {aiAnalysis.blast_radius.per_file.map(f => f.file).join(', ')}</div>
              )}
            </Card>
          )}
          {aiAnalysis && (
            <Card className="p-5">
              <div className="flex flex-wrap items-center gap-2 mb-4">
                <h2 className="text-sm font-semibold text-white flex items-center gap-2"><Sparkles size={15} className="text-violet-400" /> AI Analysis</h2>
                <Badge tone={statusTone(aiAnalysis.status)}>{aiAnalysis.status}</Badge>
                {aiAnalysis.provider && (
                  <Badge tone="blue">{aiAnalysis.provider === 'openrouter' ? 'OpenRouter' : aiAnalysis.provider === 'local_fallback' ? 'Local fallback' : aiAnalysis.provider}{aiAnalysis.model ? ` · ${aiAnalysis.model}` : ''}{aiAnalysis.fallback_used ? ' (fallback)' : ''}</Badge>
                )}
              </div>
              <div className="space-y-4">
                <div>
                  <h3 className="text-xs font-medium text-slate-400 mb-2">Target files</h3>
                  <div className="flex flex-wrap gap-2">
                    {(aiAnalysis.target_files || []).map((file, index) => (
                      <Badge key={index} tone="violet" className="font-mono">{file}</Badge>
                    ))}
                    {!(aiAnalysis.target_files || []).length && <span className="text-xs text-slate-500">No specific files targeted</span>}
                  </div>
                </div>
                {aiAnalysis.modification_summary && (
                  <div>
                    <h3 className="text-xs font-medium text-slate-400 mb-1">Summary</h3>
                    <p className="text-sm text-slate-200">{aiAnalysis.modification_summary}</p>
                  </div>
                )}
                {aiAnalysis.preview && (
                  <div>
                    <h3 className="text-xs font-medium text-slate-400 mb-1">AI reasoning</h3>
                    <p className="text-sm text-slate-400 whitespace-pre-wrap">{aiAnalysis.preview}</p>
                  </div>
                )}
              </div>
              <div className="mt-5 flex flex-col sm:flex-row gap-2">
                <Button onClick={handleGenerateDiff} disabled={generatingDiff || !(aiAnalysis.target_files || []).length}>
                  {generatingDiff ? <><Loader2 size={15} className="animate-spin" /> Generating diffs…</> : 'Generate Before/After Diffs'}
                </Button>
                <Button variant="ghost" onClick={handleValidateCode} disabled={validating}>
                  {validating ? <><Loader2 size={15} className="animate-spin" /> Validating…</> : 'Validate'}
                </Button>
              </div>
            </Card>
          )}

          {/* Generated modification */}
          {codeModification && (
            <Card className="p-5">
              <div className="flex flex-wrap items-center gap-2 mb-4">
                <h2 className="text-sm font-semibold text-white flex items-center gap-2"><FileCode2 size={15} className="text-emerald-400" /> Generated Modification</h2>
                <Badge tone={riskTone(codeModification.risk_level)}><ShieldAlert size={11} className="mr-1" />{codeModification.risk_level} risk</Badge>
                {codeModification.attempt_count > 1 && (
                  <Badge tone="blue"><Sparkles size={11} className="mr-1" />{codeModification.attempt_count === 3 ? 'Repaired in 2 attempts' : `Attempt ${codeModification.attempt_count}`}</Badge>
                )}
                <Badge tone="slate">{codeModification.files_modified} file(s)</Badge>
                {codeModification.all_changes && <Badge tone="violet">{codeModification.all_changes.length} snippets</Badge>}
                {codeModification.provider && <Badge tone="blue">{codeModification.provider === 'openrouter' ? 'OpenRouter' : codeModification.provider}{codeModification.model ? ` · ${codeModification.model}` : ''}{codeModification.fallback_used ? ' (fallback)' : ''}</Badge>}
              </div>

              {codeModification.syntax_issues && codeModification.syntax_issues.length > 0 && (
                <div className="mb-4 rounded-lg border border-amber-500/30 bg-amber-500/10 p-3">
                  <div className="text-sm font-semibold text-amber-300 mb-1">Python syntax warnings</div>
                  <ul className="list-disc list-inside text-sm text-amber-200/80 space-y-0.5">
                    {codeModification.syntax_issues.map((iss, i) => <li key={i}>{iss}</li>)}
                  </ul>
                </div>
              )}

              {codeModification.recommendations && codeModification.recommendations.length > 0 && (
                <div className="mb-4">
                  <h3 className="text-xs font-medium text-slate-400 mb-1">Recommendations</h3>
                  <ul className="list-disc list-inside text-sm text-slate-400 space-y-1">
                    {codeModification.recommendations.map((rec, i) => <li key={i}>{rec}</li>)}
                  </ul>
                </div>
              )}

              {codeModification.preview && (
                <div className="mt-2">
                  <h3 className="text-xs font-medium text-slate-400 mb-2">Diff preview</h3>
                  <DiffViewer preview={codeModification.preview} />
                </div>
              )}
              {codeModification.all_changes && codeModification.all_changes.length > 0 && (
                <AllChangesViewer allChanges={codeModification.all_changes} />
              )}
            </Card>
          )}

          {/* Draft PR export */}
          {codeModification && validationResult?.static_validation?.syntax_valid !== false && (
            <Card className="p-5">
              <div className="flex flex-wrap items-center gap-3">
                <div className="flex-1 min-w-0">
                  <h3 className="text-sm font-semibold text-white">Export as Draft PR</h3>
                  <p className="text-xs text-slate-500 mt-0.5">
                    {repoAccess?.permissions?.push
                      ? 'Creates a telebot/* branch and opens a draft pull request on GitHub.'
                      : 'Requires push permission on the repository.'}
                  </p>
                </div>
                {prResult?.pr_url ? (
                  <a href={prResult.pr_url} target="_blank" rel="noreferrer">
                    <Button variant="primary"><GitBranch size={13} className="mr-1" />View Draft PR #{prResult.pr_number}</Button>
                  </a>
                ) : (
                  <Button onClick={handleCreateDraftPR}
                    disabled={creatingPr || !repoAccess?.permissions?.push || validationResult?.runtime_validation?.status === 'failed'}>
                    {creatingPr ? <Loader2 size={13} className="mr-1 animate-spin" /> : <GitBranch size={13} className="mr-1" />}
                    Create Draft PR
                  </Button>
                )}
              </div>
              {validationResult?.static_validation && !validationResult.static_validation.syntax_valid && (
                <p className="text-xs text-amber-400 mt-2">Static validation failed — fix syntax issues before exporting.</p>
              )}
            </Card>
          )}

          {benchmark && (
            <Card className="p-4">
              <details>
                <summary className="text-xs font-semibold text-slate-400 uppercase tracking-wide cursor-pointer hover:text-slate-200">Benchmark Scorecard</summary>
                <pre className="mt-2 text-[11px] font-mono text-slate-400 overflow-x-auto max-h-56 overflow-y-auto whitespace-pre-wrap">{benchmark.slice(0, 4000)}</pre>
              </details>
            </Card>
          )}

          {/* Validation results */}
          {validationResult && (
            <Card className="p-5">
              <h2 className="text-sm font-semibold text-white mb-4 flex items-center gap-2"><CheckCircle2 size={15} className="text-blue-400" /> Validation Results</h2>
              <div className="space-y-2">
                {[
                  ['Syntax check', validationResult.syntax_check, 'Python syntax validation via ast.parse()'],
                  ['Validation check', validationResult.validation_check, 'Code quality and best practices'],
                  ['Overall status', validationResult.overall_status, 'Combined validation result'],
                ].map(([label, val, sub]) => (
                  <div key={label} className="flex items-center justify-between rounded-lg bg-slate-800/40 px-4 py-3">
                    <div><p className="text-sm text-slate-300">{label}</p><p className="text-xs text-slate-500">{sub}</p></div>
                    <Badge tone={val === 'PASS' || val === 'READY' ? 'green' : val === 'NEEDS_REVIEW' ? 'amber' : 'red'}>{val}</Badge>
                  </div>
                ))}
              </div>
              {validationResult.recommendation && (
                <div className="mt-4 rounded-lg border border-blue-500/30 bg-blue-500/10 p-3">
                  <p className="text-xs uppercase tracking-wide text-blue-300 font-semibold mb-1">Recommendation</p>
                  <p className="text-sm text-slate-200">{validationResult.recommendation}</p>
                </div>
              )}
              {validationResult.issues && validationResult.issues.length > 0 && (
                <div className="mt-4 rounded-lg border border-red-500/30 bg-red-500/10 p-3">
                  <p className="text-xs uppercase tracking-wide text-red-300 font-semibold mb-2">Issues detected</p>
                  <ul className="space-y-1.5">
                    {validationResult.issues.map((issue, index) => (
                      <li key={index} className="flex items-start gap-2 text-sm text-red-200">
                        <XCircle size={14} className="mt-0.5 shrink-0" />{issue}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              {validationResult.static_validation && (
                <div className="mt-4">
                  <p className="text-xs font-semibold text-slate-400 uppercase tracking-wide mb-2">Tier 1 — Static &amp; AST Checks</p>
                  <div className="rounded-lg border border-slate-800 bg-slate-900/40 p-3 space-y-1.5">
                    <div className="flex justify-between text-sm"><span className="text-slate-300">Syntax valid</span><Badge tone={validationResult.static_validation.syntax_valid ? 'green' : 'red'}>{validationResult.static_validation.syntax_valid ? 'PASS' : 'FAIL'}</Badge></div>
                    {validationResult.static_validation.signature_changes?.length > 0 && (
                      <p className="text-xs text-amber-300">⚠ {validationResult.static_validation.signature_changes.length} exported signature change(s) detected</p>
                    )}
                    {validationResult.static_validation.warnings?.length > 0 && (
                      <p className="text-xs text-slate-500">{validationResult.static_validation.warnings.length} warning(s)</p>
                    )}
                  </div>
                </div>
              )}
              {validationResult.runtime_validation && (
                <div className="mt-4">
                  <p className="text-xs font-semibold text-slate-400 uppercase tracking-wide mb-2">Tier 2 — Sandbox Runtime Execution</p>
                  <div className="rounded-lg border border-slate-800 bg-slate-900/40 p-3">
                    <div className="flex items-center justify-between">
                      <Badge tone={validationResult.runtime_validation.status === 'passed' ? 'green' : validationResult.runtime_validation.status === 'failed' ? 'red' : 'amber'}>
                        {validationResult.runtime_validation.status.toUpperCase()}
                      </Badge>
                      {validationResult.runtime_validation.command && (
                        <code className="text-[11px] text-slate-500 font-mono">{validationResult.runtime_validation.command}</code>
                      )}
                    </div>
                    {validationResult.runtime_validation.duration_ms > 0 && (
                      <p className="text-[11px] text-slate-600 mt-1">{validationResult.runtime_validation.duration_ms}ms{validationResult.runtime_validation.exit_code !== null ? ` · exit ${validationResult.runtime_validation.exit_code}` : ''}</p>
                    )}
                    {validationResult.runtime_validation.skip_reason && (
                      <p className="text-xs text-amber-300/90 mt-2">Skipped: {validationResult.runtime_validation.skip_reason}</p>
                    )}
                    {(validationResult.runtime_validation.stdout || validationResult.runtime_validation.stderr) && (
                      <details className="mt-2">
                        <summary className="text-xs text-blue-400 cursor-pointer hover:text-blue-300">Terminal output</summary>
                        <pre className="mt-2 p-2 rounded bg-slate-950 text-[11px] font-mono text-slate-300 overflow-x-auto max-h-48 overflow-y-auto whitespace-pre-wrap">
                          {validationResult.runtime_validation.stdout}{validationResult.runtime_validation.stderr}
                        </pre>
                      </details>
                    )}
                  </div>
                </div>
              )}
              <p className="mt-4 text-xs text-slate-500">
                <strong>Note:</strong> Tier 1 is static AST syntax checking — it does not execute repository code. Tier 2 runs only in an isolated sandbox on extracted preview snippets; it is not a full test suite and may be skipped when no runnable tests exist.
              </p>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}

export default AICodeModificationPage;
