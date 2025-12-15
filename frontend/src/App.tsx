import { useState } from 'react';
import axios from 'axios';
import { Search, BookOpen, User, Mail, Loader2, ExternalLink, CheckCircle, AlertTriangle } from 'lucide-react';
import { motion } from 'framer-motion';

function App() {
  const [url, setUrl] = useState('');
  const [loading, setLoading] = useState(false);
  const [data, setData] = useState<any>(null); // Allow flexible data for debugging
  const [error, setError] = useState('');

  const handleAnalyze = async () => {
    if (!url) return;
    setLoading(true);
    setError('');
    setData(null);

    try {
      const response = await axios.post('http://127.0.0.1:8000/analyze', {
        url_or_title: url
      });
      
      console.log("Raw Server Response:", response.data); // DEBUG: Look at this in F12 Console

      let rawData = response.data;
      
      // Safety: Parse JSON string if it was double-encoded
      if (typeof rawData.analysis === 'string') {
        try {
            rawData.analysis = JSON.parse(rawData.analysis);
        } catch (e) {
            console.error("JSON Parse Error:", e);
            throw new Error("AI response was not valid JSON. Try again.");
        }
      }
      
      setData(rawData);
    } catch (err: any) {
      setError(err.message || 'Failed to analyze. Check backend terminal.');
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 font-sans p-8">
      <div className="max-w-4xl mx-auto space-y-8">
        
        <header className="text-center space-y-2">
          <h1 className="text-4xl font-bold text-slate-900">RAO <span className="text-blue-600">Optimizer</span></h1>
          <p className="text-slate-500">Transform a paper link into a perfect internship application.</p>
        </header>

        <div className="bg-white p-2 rounded-2xl shadow-sm border border-slate-200 flex items-center gap-2">
          <Search className="w-5 h-5 text-slate-400 ml-3" />
          <input 
            type="text" 
            placeholder="Paper Title or URL..." 
            className="flex-1 p-3 outline-none text-lg"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && handleAnalyze()}
          />
          <button 
            onClick={handleAnalyze}
            disabled={loading}
            className="bg-blue-600 hover:bg-blue-700 text-white px-6 py-3 rounded-xl font-medium flex items-center gap-2 disabled:opacity-50"
          >
            {loading ? <Loader2 className="animate-spin" /> : 'Optimize'}
          </button>
        </div>

        {error && (
          <div className="p-4 bg-red-50 text-red-600 rounded-xl border border-red-100 flex items-center gap-2">
            <AlertTriangle className="w-5 h-5" /> {error}
          </div>
        )}

        {/* DATA DISPLAY - Only render if data exists */}
        {data && data.analysis && (
          <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="grid grid-cols-1 md:grid-cols-3 gap-6">
            
            <div className="md:col-span-2 space-y-6">
              <div className="bg-white p-6 rounded-2xl shadow-sm border border-slate-200">
                <div className="flex items-center gap-2 mb-4 text-blue-600">
                  <BookOpen className="w-5 h-5" />
                  <h2 className="font-semibold text-lg">Research Insight</h2>
                </div>
                <p className="text-slate-600 mb-6">{data.analysis.summary || "No summary available."}</p>
                
                <h3 className="font-medium text-slate-900 mb-3">Required Knowledge:</h3>
                <div className="flex flex-wrap gap-2">
                  {data.analysis.knowledge_domains?.map((skill: string, i: number) => (
                    <span key={i} className="px-3 py-1 bg-blue-50 text-blue-700 text-sm font-medium rounded-full border border-blue-100">
                      {skill}
                    </span>
                  ))}
                </div>
              </div>

              <div className="bg-white p-6 rounded-2xl shadow-sm border border-slate-200 ring-2 ring-blue-50">
                <div className="flex items-center justify-between mb-4">
                  <div className="flex items-center gap-2 text-slate-700">
                    <Mail className="w-5 h-5" />
                    <h2 className="font-semibold text-lg">Generated Email</h2>
                  </div>
                  <button className="text-sm text-blue-600 font-medium hover:underline" onClick={() => navigator.clipboard.writeText(data.analysis.email_draft)}>Copy</button>
                </div>
                <pre className="whitespace-pre-wrap font-sans text-slate-600 bg-slate-50 p-4 rounded-xl text-sm border border-slate-100">
                  {data.analysis.email_draft || "Draft generation failed."}
                </pre>
              </div>
            </div>

            <div className="space-y-6">
              <div className="bg-white p-6 rounded-2xl shadow-sm border border-slate-200">
                <div className="flex items-center gap-2 mb-4 text-emerald-600">
                  <User className="w-5 h-5" />
                  <h2 className="font-semibold text-lg">Target Profile</h2>
                </div>
                <div className="font-medium text-slate-900 mb-2">{data.scout_data?.author_target || "Unknown Author"}</div>
                
                {data.scout_data?.found_lab_url ? (
                    <a href={data.scout_data.found_lab_url} target="_blank" rel="noreferrer" className="block text-center py-2 bg-slate-100 text-slate-700 rounded-lg text-sm font-medium">
                      Visit Lab Website <ExternalLink className="w-4 h-4 inline ml-1" />
                    </a>
                ) : (
                    <div className="text-sm text-slate-400 italic">No academic lab website found.</div>
                )}
                
                <div className="mt-4 p-3 bg-slate-50 rounded-lg text-sm text-slate-600 border border-slate-100">
                    <strong>Logistics:</strong> {data.analysis.logistics || "Not specified."}
                </div>
              </div>
            </div>
          </motion.div>
        )}
      </div>
    </div>
  );
}

export default App;