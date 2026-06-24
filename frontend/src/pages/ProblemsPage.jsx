import { Search } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../api/client";

export default function ProblemsPage() {
  const [problems, setProblems] = useState([]);
  const [difficulty, setDifficulty] = useState("");
  const [search, setSearch] = useState("");

  useEffect(() => {
    const params = new URLSearchParams();
    if (difficulty) params.set("difficulty", difficulty);
    if (search) params.set("search", search);
    api.get(`/problems?${params}`).then((response) => setProblems(response.data));
  }, [difficulty, search]);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold">Problems</h1>
        <div className="flex items-center gap-2">
          <div className="relative">
            <Search className="absolute left-3 top-2.5 text-zinc-400" size={16} />
            <input className="pl-9" placeholder="Search title" value={search} onChange={(event) => setSearch(event.target.value)} />
          </div>
          <select value={difficulty} onChange={(event) => setDifficulty(event.target.value)}>
            <option value="">All</option>
            <option value="EASY">Easy</option>
            <option value="MEDIUM">Medium</option>
            <option value="HARD">Hard</option>
          </select>
        </div>
      </div>
      <div className="overflow-hidden rounded-md border border-zinc-200 bg-white">
        <table className="data-table">
          <thead>
            <tr>
              <th>Title</th>
              <th>Difficulty</th>
              <th>Limit</th>
            </tr>
          </thead>
          <tbody>
            {problems.map((problem) => (
              <tr key={problem.id}>
                <td>
                  <Link className="font-medium text-emerald-700 hover:text-emerald-900" to={`/problems/${problem.slug}`}>
                    {problem.title}
                  </Link>
                </td>
                <td>{problem.difficulty}</td>
                <td>
                  {problem.time_limit_ms} ms / {problem.memory_limit_mb} MB
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
