import Editor from "@monaco-editor/react";
import { Play } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { api, unwrapError } from "../api/client";
import VerdictBadge from "../components/VerdictBadge";
import { useAuth } from "../hooks/useAuth.jsx";
import { useSubmissionSocket } from "../hooks/useSubmissionSocket";

const starter = {
  python: "a, b = map(int, input().split())\nprint(a + b)\n",
  cpp: "#include <bits/stdc++.h>\nusing namespace std;\nint main(){ long long a,b; cin>>a>>b; cout<<a+b<<'\\n'; }\n",
  java: "import java.util.*;\npublic class Main { public static void main(String[] args) { Scanner sc = new Scanner(System.in); long a = sc.nextLong(), b = sc.nextLong(); System.out.println(a + b); } }\n",
};

export default function ProblemDetailPage() {
  const { slug } = useParams();
  const { user } = useAuth();
  const [problem, setProblem] = useState(null);
  const [language, setLanguage] = useState("python");
  const [code, setCode] = useState(starter.python);
  const [submissionId, setSubmissionId] = useState(null);
  const [verdict, setVerdict] = useState(null);
  const [history, setHistory] = useState([]);
  const [error, setError] = useState("");
  const event = useSubmissionSocket(submissionId);

  useEffect(() => {
    api.get(`/problems/${slug}`).then((response) => setProblem(response.data));
  }, [slug]);

  useEffect(() => {
    if (problem && user) {
      api.get(`/submissions?problem_id=${problem.id}`).then((response) => setHistory(response.data));
    }
  }, [problem, user, verdict]);

  useEffect(() => {
    if (event?.verdict) setVerdict(event);
  }, [event]);

  const monacoLanguage = useMemo(() => ({ python: "python", cpp: "cpp", java: "java" })[language], [language]);

  async function submit() {
    setError("");
    setVerdict({ status: "QUEUED" });
    try {
      const response = await api.post("/submissions", { problem_id: problem.id, language, source_code: code });
      setSubmissionId(response.data.submission_id);
    } catch (err) {
      setVerdict(null);
      setError(unwrapError(err));
    }
  }

  if (!problem) return <p>Loading...</p>;

  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,0.9fr)_minmax(520px,1.1fr)]">
      <section className="space-y-4">
        <div>
          <Link to="/" className="text-sm text-emerald-700">
            Problems
          </Link>
          <h1 className="mt-1 text-2xl font-semibold">{problem.title}</h1>
          <p className="mt-1 text-sm text-zinc-600">
            {problem.difficulty} · {problem.time_limit_ms} ms · {problem.memory_limit_mb} MB
          </p>
        </div>
        <div className="prose-block">{problem.description}</div>
        <div className="space-y-3">
          <h2 className="section-title">Samples</h2>
          {problem.test_cases.map((testCase) => (
            <div key={testCase.id} className="panel">
              <div className="grid gap-3 sm:grid-cols-2">
                <pre>{testCase.input}</pre>
                <pre>{testCase.expected_output}</pre>
              </div>
            </div>
          ))}
        </div>
      </section>
      <section className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <select
            value={language}
            onChange={(event) => {
              setLanguage(event.target.value);
              setCode(starter[event.target.value]);
            }}
          >
            <option value="python">Python</option>
            <option value="cpp">C++</option>
            <option value="java">Java</option>
          </select>
          <div className="flex items-center gap-3">
            {verdict && <VerdictBadge value={verdict.verdict || verdict.status} />}
            <button className="button-primary" onClick={submit} disabled={!user}>
              <Play size={16} />
              Submit
            </button>
          </div>
        </div>
        {!user && <p className="text-sm text-amber-700">Login to submit code.</p>}
        {error && <p className="text-sm text-rose-700">{error}</p>}
        <div className="overflow-hidden rounded-md border border-zinc-200">
          <Editor height="520px" theme="vs-dark" language={monacoLanguage} value={code} onChange={(value) => setCode(value || "")} />
        </div>
        <div>
          <h2 className="section-title mb-2">Recent submissions</h2>
          <div className="overflow-hidden rounded-md border border-zinc-200 bg-white">
            <table className="data-table">
              <tbody>
                {history.map((item) => (
                  <tr key={item.id}>
                    <td>{new Date(item.submitted_at).toLocaleString()}</td>
                    <td>{item.language}</td>
                    <td>
                      <VerdictBadge value={item.verdict || item.status} />
                    </td>
                    <td>{item.runtime_ms ?? "-"} ms</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </section>
    </div>
  );
}
