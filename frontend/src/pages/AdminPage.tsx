import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Tab from "@mui/material/Tab";
import Tabs from "@mui/material/Tabs";
import Typography from "@mui/material/Typography";
import { Navigate, Route, Routes, useLocation, useNavigate } from "react-router-dom";

import { useAuth } from "../AuthContext";
import AdminHeldVotesPage from "./AdminHeldVotesPage";
import AdminMessagesPage from "./AdminMessagesPage";
import AdminOverviewPage from "./AdminOverviewPage";
import AdminReportsPage from "./AdminReportsPage";
import AdminUsersPage from "./AdminUsersPage";

const SECTIONS = [
  { path: "/admin", label: "Overview" },
  { path: "/admin/reports", label: "Reports" },
  { path: "/admin/users", label: "Users" },
  { path: "/admin/messages", label: "Messages" },
  { path: "/admin/held-votes", label: "Held votes" },
];

/** /admin and its tabs, for the accounts in ADMIN_EMAILS: how the site is
 *  doing, reports, accounts and Contact page messages. */
export default function AdminPage() {
  const { user } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();

  if (!user?.is_admin) return <Alert severity="info">This page is for admins.</Alert>;

  const current = SECTIONS.find((s) => s.path === location.pathname.replace(/\/$/, ""))?.path ?? "/admin";
  return (
    <Box>
      <Typography variant="h4" gutterBottom>
        Admin
      </Typography>
      <Tabs
        value={current}
        onChange={(_, value: string) => navigate(value)}
        variant="scrollable"
        scrollButtons="auto"
        sx={{ mb: 3, borderBottom: 1, borderColor: "divider" }}
      >
        {SECTIONS.map((s) => (
          <Tab key={s.path} value={s.path} label={s.label} />
        ))}
      </Tabs>
      <Routes>
        <Route index element={<AdminOverviewPage />} />
        <Route path="reports" element={<AdminReportsPage />} />
        <Route path="users" element={<AdminUsersPage />} />
        <Route path="messages" element={<AdminMessagesPage />} />
        <Route path="held-votes" element={<AdminHeldVotesPage />} />
        <Route path="*" element={<Navigate to="/admin" replace />} />
      </Routes>
    </Box>
  );
}
