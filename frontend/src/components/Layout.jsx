import { Code2, LogOut, Shield, Trophy } from "lucide-react";
import { Link, NavLink } from "react-router-dom";

import { useAuth } from "../hooks/useAuth.jsx";

export default function Layout({ children }) {
  const { user, logout } = useAuth();
  const linkClass = ({ isActive }) =>
    `inline-flex items-center gap-2 border-b-2 px-1 py-4 text-sm font-medium ${
      isActive ? "border-emerald-600 text-emerald-700" : "border-transparent text-zinc-600 hover:text-zinc-950"
    }`;

  return (
    <div className="min-h-screen bg-zinc-50 text-ink">
      <header className="border-b border-zinc-200 bg-white">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4">
          <div className="flex items-center gap-8">
            <Link to="/" className="flex items-center gap-2 font-semibold">
              <Code2 size={22} className="text-emerald-700" />
              Distributed OJ
            </Link>
            <nav className="flex items-center gap-5">
              <NavLink to="/" className={linkClass}>
                Problems
              </NavLink>
              <NavLink to="/leaderboard" className={linkClass}>
                <Trophy size={16} />
                Leaderboard
              </NavLink>
              {user?.role === "admin" && (
                <NavLink to="/admin" className={linkClass}>
                  <Shield size={16} />
                  Admin
                </NavLink>
              )}
            </nav>
          </div>
          <div className="flex items-center gap-3 text-sm">
            {user ? (
              <>
                <span className="text-zinc-600">{user.username}</span>
                <button className="icon-button" onClick={logout} title="Log out">
                  <LogOut size={18} />
                </button>
              </>
            ) : (
              <div className="flex items-center gap-2">
                <Link className="button-secondary" to="/login">
                  Login
                </Link>
                <Link className="button-primary" to="/register">
                  Register
                </Link>
              </div>
            )}
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-7xl px-4 py-6">{children}</main>
    </div>
  );
}
