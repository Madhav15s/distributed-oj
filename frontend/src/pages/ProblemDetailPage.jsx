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
  cpp: "#include <bits/stdc++.h>\nusing namespace std;\n\nint main() {\n    long long a, b;\n    cin >> a >> b;\n    cout << a + b << '\\n';\n}\n",
  java: "import java.util.*;\n\npublic class Main {\n    public static void main(String[] args) {\n        Scanner sc = new Scanner(System.in);\n        long a = sc.nextLong(), b = sc.nextLong();\n        System.out.println(a + b);\n    }\n}\n",
};

const IN_PROGRESS = new Set(["PENDING", "QUEUED", "RUNNING"]);

function draftKey(slug, language) {
  return `oj_draft:${slug}:${language}`;
}

export default function ProblemDetailPage() {
  const { slug } = useParams();
  const { user } = useAuth();
  const [problem, setProblem] = useState(null);
  const [loadError, setLoadError] = useState("");
  const [language, setLanguage] = useState("python");
  const [code, setCode] = useState(starter.python);
  const [submissionId, setSubmissionId] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [history, setHistory] = useState([]);
  const [error, setError] = useState("");
  const event = useSubmissionSocket(submissionId);

  useEffect(() => {
    setProblem(null);
    setLoadError("");
    api
      .get(`/problems/${slug}`)
      .then((response) => setProblem(response.data))
      .catch((err) => setLoadError(err?.response?.status === 404 ? "Problem not found." : unwrapError(err)));
  }, [slug]);

  // Restore the last draft for this problem/language.
  useEffect(() => {
    setCode(localStorage.getItem(draftKey(slug, language)) ?? starter[language]);
  }, [slug, language]);

  const finished = event && !IN_PROGRESS.has(event.status);

  useEffect(() => {
    if (problem && user) {
      api
        .get(`/submissions`, { params: { problem_id: problem.id } })
        .then((response) => setHistory(response.data))
        .catch(() => setHistory([]));
    }
  }, [problem, user, finished]);

  const monacoLanguage = useMemo(() => ({ python: "python", cpp: "cpp", java: "java" })[language], [language]);

  function updateCode(value) {
    setCode(value || "");
    localStorage.setItem(draftKey(slug, language), value || "");
  }

  async function submit() {
    setError("");
    setSubmitting(true);
    try {
      const response = await api.post("/submissions", { problem_id: problem.id, language, source_code: code });
      setSubmissionId(response.data.submission_id);
    } catch (err) {
      setError(unwrapError(err));
    } finally {
      setSubmitting(false);
    }
  }

  if (loadError) {
    return (
      <div className="space-y-3">
        <p className="text-rose-700">{loadError}</p>
        <Link to="/" className="text-sm text-emerald-700">
          Back to problems
        </Link>
      </div>
    );
  }
  if (!problem) return <p>Loading...</p>;

  const judging = submitting || (submissionId && (!event || IN_PROGRESS.has(event.status)));
  const status = event?.verdict || event?.status || (submissionId ? "QUEUED" : null);

  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,0.9fr)_minmax(520px,1.1fr)]">
      <section className="space-y-4">
        <div>
          <Link to="/" className="text-sm text-emerald-700">
            Problems
          </Link>
          <h1 className="mt-1 text-2xl font-semibold">{problem.title}</h1>
          <p className="mt-1 text-sm text-zinc-600">
            {problem.difficulty} · Time limit {problem.time_limit_ms} ms · Memory limit {problem.memory_limit_mb} MB
            {!problem.is_published && " · unpublished"}
          </p>
        </div>
        <div className="prose-block">{problem.description}</div>
        <div className="space-y-3">
          <h2 className="section-title">{user?.role === "admin" ? "Test cases (admin view)" : "Samples"}</h2>
          {problem.test_cases.map((testCase, index) => (
            <div key={testCase.id} className="panel space-y-2">
              <p className="text-xs font-semibold text-zinc-500">
                #{index + 1}
                {!testCase.is_sample && " · hidden"}
              </p>
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <p className="mb-1 text-xs font-medium text-zinc-500">Input</p>
                  <pre>{testCase.input}</pre>
                </div>
                <div>
                  <p className="mb-1 text-xs font-medium text-zinc-500">Expected output</p>
                  <pre>{testCase.expected_output}</pre>
                </div>
              </div>
            </div>
          ))}
        </div>
      </section>
      <section className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <select className="w-auto" value={language} onChange={(event) => setLanguage(event.target.value)}>
            <option value="python">Python 3</option>
            <option value="cpp">C++17</option>
            <option value="java">Java 17</option>
          </select>
          <div className="flex items-center gap-3">
            {status && <VerdictBadge value={status} />}
            <button className="button-primary" onClick={submit} disabled={!user || judging}>
              <Play size={16} />
              {judging ? "Judging..." : "Submit"}
            </button>
          </div>
        </div>
        {!user && (
          <p className="text-sm text-amber-700">
            <Link className="underline" to="/login">
              Log in
            </Link>{" "}
            to submit code.
          </p>
        )}
        {error && <p className="text-sm text-rose-700">{error}</p>}
        {event && (
          <div className="panel space-y-2 text-sm">
            {IN_PROGRESS.has(event.status) ? (
              <p className="text-zinc-700">
                {event.status === "RUNNING"
                  ? event.tests_total
                    ? `Running test ${Math.min(event.tests_done + 1, event.tests_total)} of ${event.tests_total}...`
                    : "Compiling and running..."
                  : "Waiting for a judge worker..."}
              </p>
            ) : (
              <p className="text-zinc-700">
                {event.runtime_ms != null && `Time ${event.runtime_ms} ms`}
                {event.memory_used_mb != null && ` · Memory ${event.memory_used_mb} MB`}
                {event.worker_id && ` · judged by ${event.worker_id}`}
              </p>
            )}
            {event.error_message && <pre className="max-h-64 whitespace-pre-wrap">{event.error_message}</pre>}
          </div>
        )}
        <div className="overflow-hidden rounded-md border border-zinc-200">
          <Editor height="520px" theme="vs-dark" language={monacoLanguage} value={code} onChange={updateCode} options={{ minimap: { enabled: false }, fontSize: 14 }} />
        </div>
        {user && (
          <div>
            <h2 className="section-title mb-2">Your recent submissions</h2>
            <div className="overflow-hidden rounded-md border border-zinc-200 bg-white">
              <table className="data-table">
                <tbody>
                  {history.length === 0 && (
                    <tr>
                      <td className="text-zinc-500">No submissions yet.</td>
                    </tr>
                  )}
                  {history.map((item) => (
                    <tr key={item.id}>
                      <td>{new Date(item.submitted_at).toLocaleString()}</td>
                      <td>{item.language}</td>
                      <td>
                        <VerdictBadge value={item.verdict || item.status} />
                      </td>
                      <td>{item.runtime_ms != null ? `${item.runtime_ms} ms` : "-"}</td>
                      <td>{item.memory_used_mb != null ? `${item.memory_used_mb} MB` : "-"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
