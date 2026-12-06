import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Chip from "@mui/material/Chip";
import CircularProgress from "@mui/material/CircularProgress";
import Link from "@mui/material/Link";
import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import Table from "@mui/material/Table";
import TableBody from "@mui/material/TableBody";
import TableCell from "@mui/material/TableCell";
import TableContainer from "@mui/material/TableContainer";
import TableHead from "@mui/material/TableHead";
import TableRow from "@mui/material/TableRow";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useEffect, useState } from "react";
import { Link as RouterLink } from "react-router-dom";

import { type AdminUser, ApiError, listAdminUsers } from "../api";

const PAGE = 50;

/** The Admin page's Users tab (/admin/users): every account, newest first,
 *  searchable by username or email. */
export default function AdminUsersPage() {
  const [query, setQuery] = useState("");
  const [search, setSearch] = useState("");
  const [offset, setOffset] = useState(0);
  const [data, setData] = useState<{ total: number; users: AdminUser[] } | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Search once typing pauses.
  useEffect(() => {
    const timer = window.setTimeout(() => {
      setSearch(query);
      setOffset(0);
    }, 300);
    return () => window.clearTimeout(timer);
  }, [query]);

  useEffect(() => {
    let cancelled = false;
    setError(null);
    listAdminUsers(search, offset)
      .then((page) => !cancelled && setData(page))
      .catch((err) => !cancelled && setError(err instanceof ApiError ? err.message : "Couldn't load users"));
    return () => {
      cancelled = true;
    };
  }, [search, offset]);

  return (
    <Stack spacing={2}>
      <TextField
        label="Search username or email"
        size="small"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        sx={{ maxWidth: 360 }}
      />
      {error && <Alert severity="error">{error}</Alert>}
      {!data && !error && (
        <Box display="flex" justifyContent="center" py={4}>
          <CircularProgress />
        </Box>
      )}
      {data && (
        <>
          <Typography variant="body2" color="text.secondary">
            {data.total === 0
              ? "No accounts match."
              : `${offset + 1}–${offset + data.users.length} of ${data.total.toLocaleString()}`}
          </Typography>
          <TableContainer component={Paper}>
            <Table size="small">
              <TableHead>
                <TableRow>
                  <TableCell>Account</TableCell>
                  <TableCell>Joined</TableCell>
                  <TableCell align="right">Profiles</TableCell>
                  <TableCell align="right">Votes cast</TableCell>
                  <TableCell align="right">Karma</TableCell>
                  <TableCell align="right">Credits</TableCell>
                  <TableCell align="right">Reports</TableCell>
                  <TableCell align="right">Warnings</TableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {data.users.map((u) => (
                  <TableRow key={u.id}>
                    <TableCell>
                      <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap" useFlexGap>
                        {u.username && u.is_public && !u.suspended ? (
                          <Link component={RouterLink} to={`/u/${u.username}`}>
                            {u.username}
                          </Link>
                        ) : (
                          <span>{u.username ?? "(no username)"}</span>
                        )}
                        {!u.is_public && <Chip size="small" label="Private" />}
                        {u.is_admin && <Chip size="small" color="primary" label="Admin" />}
                        {u.suspended && <Chip size="small" color="error" label="Suspended" />}
                      </Stack>
                      <Typography variant="caption" color="text.secondary">
                        {u.email}
                      </Typography>
                    </TableCell>
                    <TableCell sx={{ whiteSpace: "nowrap" }}>
                      {new Date(u.created_at).toLocaleDateString(undefined, { dateStyle: "medium" })}
                    </TableCell>
                    <TableCell align="right">{u.submitted_profiles}</TableCell>
                    <TableCell align="right">{u.votes_cast}</TableCell>
                    <TableCell align="right">{u.karma}</TableCell>
                    <TableCell align="right">{u.credits}</TableCell>
                    <TableCell align="right">
                      {u.reports}
                      {u.open_reports > 0 && (
                        <Link component={RouterLink} to="/admin/reports" sx={{ ml: 0.5 }}>
                          ({u.open_reports} open)
                        </Link>
                      )}
                    </TableCell>
                    <TableCell align="right">{u.warnings}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </TableContainer>
          {data.total > PAGE && (
            <Stack direction="row" spacing={1}>
              <Button disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>
                Newer
              </Button>
              <Button disabled={offset + PAGE >= data.total} onClick={() => setOffset(offset + PAGE)}>
                Older
              </Button>
            </Stack>
          )}
        </>
      )}
    </Stack>
  );
}
