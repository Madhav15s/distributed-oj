import { useEffect, useState } from "react";

import { api, unwrapError } from "../api/client";

export default function LeaderboardPage() {
  const [rows, setRows] = useState([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    api
      .get("/leaderboard")
      .then((response) => setRows(response.data))
      .catch((err) => setError(unwrapError(err)))
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-semibold">Leaderboard</h1>
      <div className="overflow-hidden rounded-md border border-zinc-200 bg-white">
        <table className="data-table">
          <thead>
            <tr>
              <th>Rank</th>
              <th>User</th>
              <th>Accepted</th>
            </tr>
          </thead>
          <tbody>
            {error && (
              <tr>
                <td colSpan={3} className="text-rose-700">
                  {error}
                </td>
              </tr>
            )}
            {!error && !loading && rows.length === 0 && (
              <tr>
                <td colSpan={3} className="text-zinc-500">
                  No accepted submissions yet.
                </td>
              </tr>
            )}
            {rows.map((row) => (
              <tr key={row.user_id}>
                <td>{row.rank}</td>
                <td>{row.username || row.user_id}</td>
                <td>{row.accepted_count}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
