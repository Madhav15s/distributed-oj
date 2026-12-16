import { Plus } from "lucide-react";
import { useState } from "react";

import { api, unwrapError } from "../api/client";

const emptyCase = { input: "", expected_output: "", is_sample: true, order_index: 1 };

export default function AdminPage() {
  const [form, setForm] = useState({
    title: "",
    slug: "",
    description: "",
    difficulty: "EASY",
    time_limit_ms: 2000,
    memory_limit_mb: 256,
    is_published: true,
    test_cases: [{ ...emptyCase }],
  });
  const [message, setMessage] = useState("");

  function setCase(index, patch) {
    const next = [...form.test_cases];
    next[index] = { ...next[index], ...patch };
    setForm({ ...form, test_cases: next });
  }

  async function submit(event) {
    event.preventDefault();
    setMessage("");
    try {
      const { data } = await api.post("/problems", form);
      setMessage(`Problem created: /problems/${data.slug}`);
    } catch (err) {
      setMessage(unwrapError(err));
    }
  }

  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-semibold">Admin</h1>
      <form onSubmit={submit} className="grid gap-4 lg:grid-cols-2">
        <section className="panel space-y-4">
          <label className="field">
            <span>Title</span>
            <input value={form.title} onChange={(event) => setForm({ ...form, title: event.target.value })} required />
          </label>
          <label className="field">
            <span>Slug</span>
            <input value={form.slug} pattern="[a-z0-9]+(-[a-z0-9]+)*" title="lowercase letters, digits and single hyphens" onChange={(event) => setForm({ ...form, slug: event.target.value })} required />
          </label>
          <label className="field">
            <span>Description</span>
            <textarea rows={8} value={form.description} onChange={(event) => setForm({ ...form, description: event.target.value })} required />
          </label>
          <div className="grid grid-cols-3 gap-3">
            <label className="field">
              <span>Difficulty</span>
              <select value={form.difficulty} onChange={(event) => setForm({ ...form, difficulty: event.target.value })}>
                <option value="EASY">Easy</option>
                <option value="MEDIUM">Medium</option>
                <option value="HARD">Hard</option>
              </select>
            </label>
            <label className="field">
              <span>Time limit (ms)</span>
              <input type="number" min={100} max={30000} value={form.time_limit_ms} onChange={(event) => setForm({ ...form, time_limit_ms: Number(event.target.value) })} />
            </label>
            <label className="field">
              <span>Memory (MB)</span>
              <input type="number" min={32} max={2048} value={form.memory_limit_mb} onChange={(event) => setForm({ ...form, memory_limit_mb: Number(event.target.value) })} />
            </label>
          </div>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={form.is_published} onChange={(event) => setForm({ ...form, is_published: event.target.checked })} />
            Published
          </label>
        </section>
        <section className="space-y-3">
          {form.test_cases.map((testCase, index) => (
            <div className="panel space-y-3" key={index}>
              <div className="flex items-center justify-between">
                <h2 className="section-title">Test case {index + 1}</h2>
                <label className="flex items-center gap-2 text-sm">
                  <input type="checkbox" checked={testCase.is_sample} onChange={(event) => setCase(index, { is_sample: event.target.checked })} />
                  Sample
                </label>
              </div>
              <textarea rows={4} placeholder="Input" value={testCase.input} onChange={(event) => setCase(index, { input: event.target.value })} />
              <textarea rows={4} placeholder="Expected output" required value={testCase.expected_output} onChange={(event) => setCase(index, { expected_output: event.target.value })} />
            </div>
          ))}
          <button type="button" className="button-secondary" onClick={() => setForm({ ...form, test_cases: [...form.test_cases, { ...emptyCase, order_index: form.test_cases.length + 1 }] })}>
            <Plus size={16} />
            Add test
          </button>
          <button className="button-primary" type="submit">
            Create problem
          </button>
          {message && <p className="text-sm text-zinc-700">{message}</p>}
        </section>
      </form>
    </div>
  );
}
