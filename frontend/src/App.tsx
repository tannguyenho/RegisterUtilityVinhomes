import type { ReactNode } from "react";
import { Redirect, Route, Switch, useLocation } from "wouter";

import { AuthProvider, useAuth } from "./AuthContext";
import { PageLoader } from "./components/Feedback";
import AppShell from "./layout/AppShell";
import BookingPage from "./pages/BookingPage";
import ExplorePage from "./pages/ExplorePage";
import HistoryPage from "./pages/HistoryPage";
import LoginPage from "./pages/LoginPage";
import NotFoundPage from "./pages/NotFoundPage";
import TicketsPage from "./pages/TicketsPage";
import TodayPage from "./pages/TodayPage";
import { RuntimeProvider } from "./RuntimeContext";
import { ThemeProvider } from "./ThemeContext";

function Protected({ children }: { children: ReactNode }) {
  const { auth, loading } = useAuth();
  const [location] = useLocation();
  if (loading) return <PageLoader />;
  if (!auth?.authenticated) {
    return (
      <Redirect
        replace
        to={`/login?returnTo=${encodeURIComponent(location + window.location.search)}`}
      />
    );
  }
  return (
    <RuntimeProvider>
      <AppShell>{children}</AppShell>
    </RuntimeProvider>
  );
}

export default function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <Switch>
        <Route path="/login">
          <LoginPage />
        </Route>
        <Route path="/dashboard">
          <Protected>
            <TodayPage />
          </Protected>
        </Route>
        <Route path="/booking">
          <Protected>
            <BookingPage />
          </Protected>
        </Route>
        <Route path="/explore">
          <Protected>
            <ExplorePage />
          </Protected>
        </Route>
        <Route path="/tickets">
          <Protected>
            <TicketsPage />
          </Protected>
        </Route>
        <Route path="/history">
          <Protected>
            <HistoryPage />
          </Protected>
        </Route>
        {/* Đường dẫn cũ — giữ để link đã lưu không gãy. */}
        <Route path="/today">
          <Redirect replace to="/dashboard" />
        </Route>
        <Route path="/catalog">
          <Redirect replace to="/explore" />
        </Route>
        <Route path="/logs">
          <Redirect replace to="/history" />
        </Route>
        <Route path="/">
          <Redirect replace to="/dashboard" />
        </Route>
        <Route>
          <NotFoundPage />
        </Route>
        </Switch>
      </AuthProvider>
    </ThemeProvider>
  );
}
