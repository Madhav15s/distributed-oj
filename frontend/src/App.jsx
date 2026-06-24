import { Navigate, Route, Routes } from "react-router-dom";

import Layout from "./components/Layout.jsx";
import { AuthProvider, useAuth } from "./hooks/useAuth.jsx";
import AdminPage from "./pages/AdminPage.jsx";
import { LoginPage, RegisterPage } from "./pages/AuthPages.jsx";
import LeaderboardPage from "./pages/LeaderboardPage.jsx";
import ProblemDetailPage from "./pages/ProblemDetailPage.jsx";
import ProblemsPage from "./pages/ProblemsPage.jsx";

function AdminRoute({ children }) {
  const { user, loading } = useAuth();
  if (loading) return null;
  if (user?.role !== "admin") return <Navigate to="/" replace />;
  return children;
}

export default function App() {
  return (
    <AuthProvider>
      <Layout>
        <Routes>
          <Route path="/" element={<ProblemsPage />} />
          <Route path="/problems/:slug" element={<ProblemDetailPage />} />
          <Route path="/leaderboard" element={<LeaderboardPage />} />
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route
            path="/admin"
            element={
              <AdminRoute>
                <AdminPage />
              </AdminRoute>
            }
          />
        </Routes>
      </Layout>
    </AuthProvider>
  );
}
