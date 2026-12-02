import { useState, useEffect } from 'react';
import { api } from '../services/api';

function TelegramBotPage() {
  const [botStatus, setBotStatus] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    fetchBotStatus();
    // Refresh status every 5 seconds
    const interval = setInterval(fetchBotStatus, 5000);
    return () => clearInterval(interval);
  }, []);

  const fetchBotStatus = async () => {
    try {
      const response = await api.getTelegramStatus();
      setBotStatus(response);
      setError(null);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  if (loading) {
    return (
      <div className="py-8 px-4">
        <div className="max-w-6xl mx-auto">
          <h1 className="text-3xl font-bold text-slate-100 mb-8 flex items-center">
            <svg className="w-8 h-8 mr-3 text-blue-500" xmlns="http://www.w3.org/2000/svg" fill="currentColor" viewBox="0 0 24 24">
              <path d="M12 0C5.373 0 0 5.373 0 12s5.373 12 12 12 12-5.373 12-12S5.373 0 12 0zm5.894 8.221l-1.97 1.97-4.3-4.3 1.97-1.97c-.15-.15-.346-.224-.535-.224-.19 0-.385.074-.535.224L6.916 12.47c-.292.292-.292.768 0 1.06l6.364 6.364c.292.292.768.292 1.06 0l4.236-4.236c.15-.15.224-.346.224-.535 0-.19-.074-.385-.224-.535z"/>
            </svg>
            Telegram Bot Dashboard
          </h1>
          <div className="rounded-xl border border-slate-800/70 bg-[#10151f] shadow-sm p-6">
            <div className="space-y-3">
              {[1, 2, 3].map((i) => (
                <div key={i} className="h-12 bg-slate-800/60 rounded animate-pulse" />
              ))}
            </div>
          </div>
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="py-8 px-4">
        <div className="max-w-6xl mx-auto">
          <h1 className="text-3xl font-bold text-slate-100 mb-8 flex items-center">
            <svg className="w-8 h-8 mr-3 text-blue-500" xmlns="http://www.w3.org/2000/svg" fill="currentColor" viewBox="0 0 24 24">
              <path d="M12 0C5.373 0 0 5.373 0 12s5.373 12 12 12 12-5.373 12-12S5.373 0 12 0zm5.894 8.221l-1.97 1.97-4.3-4.3 1.97-1.97c-.15-.15-.346-.224-.535-.224-.19 0-.385.074-.535.224L6.916 12.47c-.292.292-.292.768 0 1.06l6.364 6.364c.292.292.768.292 1.06 0l4.236-4.236c.15-.15.224-.346.224-.535 0-.19-.074-.385-.224-.535z"/>
            </svg>
            Telegram Bot Dashboard
          </h1>
          <div className="bg-red-50 border border-red-200 rounded-xl p-4">
            <div className="flex items-center">
              <svg className="h-5 w-5 text-red-500 mr-2" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20" fill="currentColor">
                <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zM8.707 7.293a1 1 0 00-1.414 1.414L8.586 10l-1.293 1.293a1 1 0 101.414 1.414L10 11.414l1.293 1.293a1 1 0 001.414-1.414L11.414 10l1.293-1.293a1 1 0 00-1.414-1.414L10 8.586 8.707 7.293z" clipRule="evenodd" />
              </svg>
              <p className="text-red-700 font-medium">{error}</p>
            </div>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="py-8 px-4">
      <div className="max-w-6xl mx-auto">
        <h1 className="text-3xl font-bold text-slate-100 mb-8 flex items-center">
          <svg className="w-8 h-8 mr-3 text-blue-500" xmlns="http://www.w3.org/2000/svg" fill="currentColor" viewBox="0 0 24 24">
            <path d="M12 0C5.373 0 0 5.373 0 12s5.373 12 12 12 12-5.373 12-12S5.373 0 12 0zm5.894 8.221l-1.97 1.97-4.3-4.3 1.97-1.97c-.15-.15-.346-.224-.535-.224-.19 0-.385.074-.535.224L6.916 12.47c-.292.292-.292.768 0 1.06l6.364 6.364c.292.292.768.292 1.06 0l4.236-4.236c.15-.15.224-.346.224-.535 0-.19-.074-.385-.224-.535z"/>
          </svg>
          Telegram Bot Dashboard
        </h1>

        {/* Bot Status Card */}
        <div className="rounded-xl border border-slate-800/70 bg-[#10151f] shadow-sm p-6 mb-6">
          <h2 className="text-xl font-bold text-slate-100 mb-4 flex items-center">
            <svg className="w-6 h-6 mr-2 text-emerald-400" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
            </svg>
            Bot Status
          </h2>

          <div className="grid grid-cols-3 gap-4">
            <div className="bg-emerald-500/10 rounded-xl p-4 text-center">
              <div className={`text-2xl font-bold mb-1 ${botStatus?.bot_status === 'active' ? 'text-emerald-400' : 'text-slate-400'}`}>
                {botStatus?.bot_status || 'Unknown'}
              </div>
              <span className="text-slate-400 text-sm">Status</span>
            </div>
            <div className="bg-blue-500/10 rounded-xl p-4 text-center">
              <div className="text-2xl font-bold text-slate-100 mb-1">
                {botStatus?.connected_users || 0}
              </div>
              <span className="text-slate-400 text-sm">Connected Users</span>
            </div>
            <div className="bg-violet-500/10 rounded-xl p-4 text-center">
              <div className="text-2xl font-bold text-slate-100 mb-1">
                {botStatus?.active_sessions || 0}
              </div>
              <span className="text-slate-400 text-sm">Active Sessions</span>
            </div>
          </div>

          <div className="mt-4 bg-slate-800/40 rounded-xl p-4">
            <div className="flex items-center justify-between">
              <span className="text-slate-400 font-medium">Total Commands Processed:</span>
              <span className="text-2xl font-bold text-slate-100">{botStatus?.total_commands || 0}</span>
            </div>
          </div>
        </div>

        {/* Webhook & Endpoint Info */}
        <div className="rounded-xl border border-slate-800/70 bg-[#10151f] shadow-sm p-6 mb-6">
          <h2 className="text-xl font-bold text-slate-100 mb-4 flex items-center">
            <svg className="w-6 h-6 mr-2 text-cyan-400" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 9l3 3-3 3m0 6a9 9 0 11-18 0 9 9 0 0118 0" />
            </svg>
            Webhook Endpoint
          </h2>
          <div className="grid sm:grid-cols-2 gap-3 text-sm">
            <div className="bg-slate-800/40 rounded-xl p-3">
              <p className="text-slate-500 text-xs uppercase tracking-wide mb-1">Webhook route</p>
              <code className="text-cyan-300 font-mono text-xs">POST /telegram/webhook</code>
            </div>
            <div className="bg-slate-800/40 rounded-xl p-3">
              <p className="text-slate-500 text-xs uppercase tracking-wide mb-1">Legacy route</p>
              <code className="text-slate-300 font-mono text-xs">POST /telegram/webhook/legacy</code>
            </div>
          </div>
          <p className="text-xs text-slate-500 mt-3">
            Live webhook health (URL, pending updates, last delivery error) is registered with Telegram via <code>setWebhook</code>.
            Tokens and webhook secrets are never displayed here.
          </p>
        </div>

        {/* Available Commands */}
        <div className="rounded-xl border border-slate-800/70 bg-[#10151f] shadow-sm p-6 mb-6">
          <h2 className="text-xl font-bold text-slate-100 mb-4 flex items-center">
            <svg className="w-6 h-6 mr-2 text-purple-600" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 9l3 3-3 3m0 6a9 9 0 11-18 0 9 9 0 0118 0" />
            </svg>
            Available Commands
          </h2>

          <div className="space-y-3">
            <div className="flex items-start p-3 bg-slate-800/40 rounded-xl">
              <code className="bg-[#0d1526] text-green-400 px-3 py-1 rounded text-sm mr-3">/start</code>
              <div>
                <p className="font-medium text-slate-100">Start & Menu</p>
                <p className="text-sm text-slate-400">Display welcome message and interactive keyboard menu</p>
              </div>
            </div>

            <div className="flex items-start p-3 bg-slate-800/40 rounded-xl">
              <code className="bg-[#0d1526] text-green-400 px-3 py-1 rounded text-sm mr-3">/repo</code>
              <div>
                <p className="font-medium text-slate-100">Analyze Repository</p>
                <p className="text-sm text-slate-400">Usage: /repo &lt;github_url&gt;</p>
              </div>
            </div>

            <div className="flex items-start p-3 bg-slate-800/40 rounded-xl">
              <code className="bg-[#0d1526] text-green-400 px-3 py-1 rounded text-sm mr-3">/risk</code>
              <div>
                <p className="font-medium text-slate-100">Risk Assessment</p>
                <p className="text-sm text-slate-400">Usage: /risk &lt;change_request&gt;</p>
              </div>
            </div>

            <div className="flex items-start p-3 bg-slate-800/40 rounded-xl">
              <code className="bg-[#0d1526] text-green-400 px-3 py-1 rounded text-sm mr-3">/modify</code>
              <div>
                <p className="font-medium text-slate-100">AI Code Modification</p>
                <p className="text-sm text-slate-400">Usage: /modify &lt;change_request&gt;</p>
              </div>
            </div>

            <div className="flex items-start p-3 bg-slate-800/40 rounded-xl">
              <code className="bg-[#0d1526] text-green-400 px-3 py-1 rounded text-sm mr-3">/validate</code>
              <div>
                <p className="font-medium text-slate-100">Code Validation</p>
                <p className="text-sm text-slate-400">Usage: /validate [target_files] - Run AST and syntax checks</p>
              </div>
            </div>

            <div className="flex items-start p-3 bg-slate-800/40 rounded-xl">
              <code className="bg-[#0d1526] text-green-400 px-3 py-1 rounded text-sm mr-3">/commit</code>
              <div>
                <p className="font-medium text-slate-100">Create Commit</p>
                <p className="text-sm text-slate-400">Create Git commit with latest validated changes</p>
              </div>
            </div>

            <div className="flex items-start p-3 bg-slate-800/40 rounded-xl">
              <code className="bg-[#0d1526] text-green-400 px-3 py-1 rounded text-sm mr-3">/rollback</code>
              <div>
                <p className="font-medium text-slate-100">Rollback Commit</p>
                <p className="text-sm text-slate-400">Usage: /rollback &lt;commit_id&gt;</p>
              </div>
            </div>

            <div className="flex items-start p-3 bg-slate-800/40 rounded-xl">
              <code className="bg-[#0d1526] text-green-400 px-3 py-1 rounded text-sm mr-3">/dashboard</code>
              <div>
                <p className="font-medium text-slate-100">Repository Dashboard</p>
                <p className="text-sm text-slate-400">Display repository status, latest analysis, risk and validation summaries</p>
              </div>
            </div>

            <div className="flex items-start p-3 bg-slate-800/40 rounded-xl">
              <code className="bg-[#0d1526] text-green-400 px-3 py-1 rounded text-sm mr-3">/status</code>
              <div>
                <p className="font-medium text-slate-100">Show Status</p>
                <p className="text-sm text-slate-400">Display current repository and pending changes</p>
              </div>
            </div>

            <div className="flex items-start p-3 bg-slate-800/40 rounded-xl">
              <code className="bg-[#0d1526] text-green-400 px-3 py-1 rounded text-sm mr-3">/help</code>
              <div>
                <p className="font-medium text-slate-100">Help</p>
                <p className="text-sm text-slate-400">Display all available commands</p>
              </div>
            </div>
          </div>
        </div>

        {/* Setup Instructions */}
        <div className="rounded-xl border border-slate-800/70 bg-[#10151f] shadow-sm p-6">
          <h2 className="text-xl font-bold text-slate-100 mb-4 flex items-center">
            <svg className="w-6 h-6 mr-2 text-blue-600" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
            </svg>
            Setup Instructions
          </h2>

          <div className="space-y-4">
            <div>
              <h3 className="font-medium text-slate-100 mb-2">1. Create a Telegram Bot</h3>
              <ul className="list-disc list-inside text-sm text-slate-400 space-y-1">
                <li>Open Telegram and search for @BotFather</li>
                <li>Send /newbot to create a new bot</li>
                <li>Follow the instructions to set a name and username</li>
                <li>Copy the bot token provided</li>
              </ul>
            </div>

            <div>
              <h3 className="font-medium text-slate-100 mb-2">2. Configure Webhook</h3>
              <ul className="list-disc list-inside text-sm text-slate-400 space-y-1">
                <li>Set the webhook URL to: <code className="bg-[#0d1526] text-green-400 px-2 py-1 rounded text-xs">https://your-domain.com/telegram/webhook</code></li>
                <li>The bot will send updates to this endpoint</li>
              </ul>
            </div>

            <div>
              <h3 className="font-medium text-slate-100 mb-2">3. Start Using</h3>
              <ul className="list-disc list-inside text-sm text-slate-400 space-y-1">
                <li>Open your bot in Telegram</li>
                <li>Send commands to interact with TeleBot</li>
                <li>Use /help to see all available commands</li>
              </ul>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

export default TelegramBotPage;
