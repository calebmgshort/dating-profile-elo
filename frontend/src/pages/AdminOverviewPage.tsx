import Alert from "@mui/material/Alert";
import AlertTitle from "@mui/material/AlertTitle";
import Box from "@mui/material/Box";
import Checkbox from "@mui/material/Checkbox";
import Chip from "@mui/material/Chip";
import CircularProgress from "@mui/material/CircularProgress";
import FormControlLabel from "@mui/material/FormControlLabel";
import Link from "@mui/material/Link";
import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import Table from "@mui/material/Table";
import TableBody from "@mui/material/TableBody";
import TableCell from "@mui/material/TableCell";
import TableHead from "@mui/material/TableHead";
import TableRow from "@mui/material/TableRow";
import ToggleButton from "@mui/material/ToggleButton";
import ToggleButtonGroup from "@mui/material/ToggleButtonGroup";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { type ReactNode, useEffect, useState } from "react";
import { Link as RouterLink } from "react-router-dom";

import { type AdminOverview, type AdminRow, ApiError, type NamedCount, getAdminOverview } from "../api";

// Below this many people a percentage is mostly noise (app.reports.SMALL_SAMPLE).
const SMALL_SAMPLE = 20;

function share(part: number, whole: number): string {
  return whole >= SMALL_SAMPLE ? ` (${Math.round((100 * part) / whole)}%)` : "";
}

function Section({ title, children, note }: { title: string; children: ReactNode; note?: string }) {
  return (
    <Paper sx={{ p: { xs: 2, sm: 3 } }}>
      <Typography variant="h6">{title}</Typography>
      {note && (
        <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
          {note}
        </Typography>
      )}
      <Box sx={{ mt: 1 }}>{children}</Box>
    </Paper>
  );
}

function Tile({ label, value, detail, to }: { label: string; value: number; detail?: string; to?: string }) {
  const body = (
    <Paper variant="outlined" sx={{ p: 2, height: "100%" }}>
      <Typography variant="body2" color="text.secondary">
        {label}
      </Typography>
      <Typography variant="h5" sx={{ fontVariantNumeric: "tabular-nums" }}>
        {value.toLocaleString()}
      </Typography>
      {detail && (
        <Typography variant="caption" color="text.secondary">
          {detail}
        </Typography>
      )}
    </Paper>
  );
  return to ? (
    <Link component={RouterLink} to={to} underline="none" color="inherit">
      {body}
    </Link>
  ) : (
    body
  );
}

function Change({ row }: { row: AdminRow }) {
  const diff = row.this - row.last;
  if (diff === 0) return <Typography variant="body2" color="text.secondary">–</Typography>;
  return (
    <Typography variant="body2" color={diff > 0 ? "success.main" : "error.main"}>
      {diff > 0 ? `+${diff}` : diff}
    </Typography>
  );
}

function WeekTable({ rows }: { rows: AdminRow[] }) {
  return (
    <Table size="small">
      <TableHead>
        <TableRow>
          <TableCell />
          <TableCell align="right">This week</TableCell>
          <TableCell align="right">Last week</TableCell>
          <TableCell align="right">Change</TableCell>
        </TableRow>
      </TableHead>
      <TableBody>
        {rows.map((row) => (
          <TableRow key={row.label}>
            <TableCell>{row.label}</TableCell>
            <TableCell align="right" sx={{ fontVariantNumeric: "tabular-nums" }}>
              {row.this}
            </TableCell>
            <TableCell align="right" sx={{ fontVariantNumeric: "tabular-nums" }}>
              {row.last}
            </TableCell>
            <TableCell align="right">
              <Change row={row} />
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

function TopList({ title, items }: { title: string; items: NamedCount[] }) {
  return (
    <Box sx={{ minWidth: 0 }}>
      <Typography variant="subtitle2" gutterBottom>
        {title}
      </Typography>
      {items.length === 0 ? (
        <Typography variant="body2" color="text.secondary">
          None
        </Typography>
      ) : (
        items.map((item) => (
          <Stack key={item.name} direction="row" justifyContent="space-between" spacing={2}>
            <Typography variant="body2" noWrap title={item.name}>
              {item.name}
            </Typography>
            <Typography variant="body2" sx={{ fontVariantNumeric: "tabular-nums" }}>
              {item.count}
            </Typography>
          </Stack>
        ))
      )}
    </Box>
  );
}

/** One small bar chart per series over the last 30 days. */
function Trend({ trend }: { trend: AdminOverview["trend"] }) {
  const series = [
    { key: "visitors", label: "Visitors" },
    { key: "signups", label: "New users" },
    { key: "votes", label: "Votes" },
  ] as const;
  const dayLabel = (iso: string) =>
    new Date(`${iso}T12:00:00`).toLocaleDateString(undefined, { month: "short", day: "numeric" });
  return (
    <Box sx={{ display: "grid", gridTemplateColumns: { xs: "1fr", md: "repeat(3, 1fr)" }, gap: 3 }}>
      {series.map(({ key, label }) => {
        const values = trend.map((d) => d[key]);
        const max = Math.max(1, ...values);
        const total = values.reduce((a, b) => a + b, 0);
        return (
          <Box key={key}>
            <Stack direction="row" justifyContent="space-between" alignItems="baseline">
              <Typography variant="subtitle2">{label}</Typography>
              <Typography variant="body2" color="text.secondary">
                {total.toLocaleString()} in 30 days
              </Typography>
            </Stack>
            <Box sx={{ display: "flex", alignItems: "flex-end", gap: "2px", height: 72, mt: 1 }}>
              {trend.map((d) => (
                <Tooltip key={d.day} title={`${dayLabel(d.day)}: ${d[key]}`} placement="top">
                  <Box
                    sx={{
                      flex: 1,
                      height: `${Math.max(2, (100 * d[key]) / max)}%`,
                      bgcolor: d[key] ? "primary.main" : "action.disabledBackground",
                      borderRadius: "2px 2px 0 0",
                    }}
                  />
                </Tooltip>
              ))}
            </Box>
            <Stack direction="row" justifyContent="space-between">
              <Typography variant="caption" color="text.secondary">
                {dayLabel(trend[0].day)}
              </Typography>
              <Typography variant="caption" color="text.secondary">
                Today
              </Typography>
            </Stack>
          </Box>
        );
      })}
    </Box>
  );
}

function name(username: string | null, userId: string): string {
  return username ?? `${userId.slice(0, 8)} (no username)`;
}

/** The Admin page's Overview tab (/admin): the weekly usage report's numbers
 *  (python -m app.reports) for this or last week, plus the site right now. */
// Contact messages and report alerts whose email to you hasn't gone out. The
// server retries each one daily for a week; after that, this is the only sign.
function UnsentEmailsAlert({ unsent }: { unsent: AdminOverview["now"]["unsent"] }) {
  const parts: ReactNode[] = [];
  if (unsent.contact_messages)
    parts.push(
      <Link key="messages" component={RouterLink} to="/admin/messages">
        {unsent.contact_messages} contact {unsent.contact_messages === 1 ? "message" : "messages"}
      </Link>,
    );
  if (unsent.report_alerts)
    parts.push(
      <Link key="reports" component={RouterLink} to="/admin/reports">
        {unsent.report_alerts} {unsent.report_alerts === 1 ? "report" : "reports"}
      </Link>,
    );
  if (!parts.length) return null;
  return (
    <Alert severity="warning">
      {parts.length === 2 ? [parts[0], " and ", parts[1]] : parts[0]} from the last 30 days couldn't be emailed
      to you. They're retried daily for a week; read them here in case they never arrive.
    </Alert>
  );
}

// Requests that crashed with a 500 in the last 7 days (app.server_errors). A
// summary is also emailed to you each morning; the tracebacks are in the
// server log.
function ServerErrorsAlert({ errors }: { errors: AdminOverview["now"]["server_errors"] }) {
  if (!errors.total) return null;
  const others = errors.total - errors.groups.reduce((sum, group) => sum + group.count, 0);
  return (
    <Alert severity="error">
      <AlertTitle>
        {errors.total} server {errors.total === 1 ? "error" : "errors"} in the last 7 days
      </AlertTitle>
      <Box component="ul" sx={{ m: 0, pl: 2.5 }}>
        {errors.groups.map((group) => (
          <li key={`${group.method} ${group.path} ${group.error}`}>
            <Box component="code" sx={{ fontSize: "0.85em" }}>
              {group.method} {group.path}
            </Box>
            : {group.error} ({group.count === 1 ? "once" : `${group.count} times`}, last{" "}
            {new Date(group.last_at).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })})
          </li>
        ))}
        {others > 0 && <li>and {others} more of other kinds</li>}
      </Box>
      Full details: <code>journalctl -u profilelab | grep -A30 Traceback</code> on the server.
    </Alert>
  );
}

export default function AdminOverviewPage() {
  const [week, setWeek] = useState<"this" | "last">("this");
  const [includeInternal, setIncludeInternal] = useState(false);
  const [data, setData] = useState<AdminOverview | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setError(null);
    getAdminOverview(week, includeInternal)
      .then((overview) => !cancelled && setData(overview))
      .catch((err) => !cancelled && setError(err instanceof ApiError ? err.message : "Couldn't load the overview"));
    return () => {
      cancelled = true;
    };
  }, [week, includeInternal]);

  if (error) return <Alert severity="error">{error}</Alert>;
  if (!data)
    return (
      <Box display="flex" justifyContent="center" py={4}>
        <CircularProgress />
      </Box>
    );

  const { now, pool, would_pay: pay } = data;
  const paymentsReady = pay.clickers >= pay.clickers_needed || pay.opt_ins >= pay.opt_ins_needed;

  return (
    <Stack spacing={3}>
      <ServerErrorsAlert errors={now.server_errors} />
      <UnsentEmailsAlert unsent={now.unsent} />
      <Section title="Right now" note="Everyone included, your own accounts too.">
        <Box
          sx={{
            display: "grid",
            gridTemplateColumns: { xs: "repeat(2, 1fr)", sm: "repeat(3, 1fr)", md: "repeat(4, 1fr)" },
            gap: 2,
          }}
        >
          <Tile label="Users" value={now.users} detail={`${now.public_users} public`} to="/admin/users" />
          <Tile label="Profiles in the pool" value={now.submitted_profiles} detail={`${pool.ready} with a ready result`} />
          <Tile label="Votes, all time" value={now.votes} />
          <Tile label="Open reports" value={now.open_reports} to="/admin/reports" />
          <Tile label="Suspended accounts" value={now.suspended_users} />
          <Tile label="Messages this week" value={now.messages_this_week} to="/admin/messages" />
        </Box>
      </Section>

      <Section title="Last 30 days" note="By Pacific day; your own use left out unless included below.">
        <Trend trend={data.trend} />
      </Section>

      <Stack direction={{ xs: "column", sm: "row" }} spacing={2} alignItems={{ sm: "center" }}>
        <ToggleButtonGroup
          size="small"
          exclusive
          value={week}
          onChange={(_, value) => value && setWeek(value)}
        >
          <ToggleButton value="this">This week</ToggleButton>
          <ToggleButton value="last">Last week</ToggleButton>
        </ToggleButtonGroup>
        <FormControlLabel
          control={<Checkbox checked={includeInternal} onChange={(e) => setIncludeInternal(e.target.checked)} />}
          label="Include my own use"
        />
        <Typography variant="body2" color="text.secondary">
          {data.week_label} (Pacific)
        </Typography>
      </Stack>

      <Section
        title="Headline"
        note={
          data.internal_included
            ? "Your own use is included."
            : "Your own use is left out: ANALYTICS_EXCLUDE_EMAILS, browsers marked ?internal=1, and every account and browser linked to them."
        }
      >
        <WeekTable rows={data.headline} />
      </Section>

      {data.sections.map((section) => (
        <Section key={section.title} title={section.title} note={section.note || undefined}>
          <WeekTable rows={section.rows} />
          {section.lines.map((line) => (
            <Typography key={line} variant="body2" sx={{ mt: 1, whiteSpace: "pre-wrap" }}>
              {line}
            </Typography>
          ))}
        </Section>
      ))}

      <Section title="Where people stop" note="How far each week's new users have got so far.">
        <WeekTable rows={data.funnel} />
        <Typography variant="body2" sx={{ mt: 2 }}>
          Single-page visits: {data.single_page_visits} of {data.visits}
          {share(data.single_page_visits, data.visits)}.
          {" "}Visits that reached the login page: {data.login_visits}, of which {data.login_visits_completed} logged
          in or signed up{share(data.login_visits_completed, data.login_visits)}.
          {" "}Visits with a wrong email or password: {data.failed_login_visits}, of which{" "}
          {data.failed_login_visits_recovered} then logged in or signed up
          {share(data.failed_login_visits_recovered, data.failed_login_visits)}.
        </Typography>
      </Section>

      <Section title="Where visits came from">
        <Box sx={{ display: "grid", gridTemplateColumns: { xs: "1fr", md: "repeat(3, 1fr)" }, gap: 3 }}>
          <TopList title="Referrers" items={data.referrers} />
          <TopList title="First pages" items={data.landing_pages} />
          <TopList title="Last pages" items={data.exit_pages} />
        </Box>
      </Section>

      <Section title="Coming back">
        <Typography variant="body2" gutterBottom>
          Last week's new users who came back this week: {data.returning} of {data.previous_signups}
          {share(data.returning, data.previous_signups)}.
        </Typography>
        <Typography variant="subtitle2" sx={{ mt: 2 }}>
          Especially active or fast voters
        </Typography>
        {data.flagged_users.length === 0 ? (
          <Typography variant="body2" color="text.secondary">
            None
          </Typography>
        ) : (
          data.flagged_users.map((u) => (
            <Typography key={u.user_id} variant="body2">
              <strong>{name(u.username, u.user_id)}</strong>: {u.votes} votes, {u.visits} visits – {u.reasons.join("; ")}
            </Typography>
          ))
        )}
      </Section>

      <Section title="Voting economy">
        <Typography variant="body2">
          {data.headline.find((r) => r.label === "Votes")?.this ?? 0} votes this week. Paid with karma:{" "}
          {data.votes_paid_with_karma} ({data.karma_spent} karma). Paid with credits: {data.votes_paid_with_credits}.
          Free: {data.free_votes}.
        </Typography>
        <Typography variant="body2" sx={{ mt: 1 }}>
          The pool: {pool.in_pool} profiles, {pool.ready} with a ready result, {pool.waiting} waiting
          {pool.waiting > 0 &&
            `; median ${pool.median_days_waiting?.toFixed(1) ?? "?"} days since submitting, ${pool.waiting_without_votes_this_week} got no votes this week`}
          .
        </Typography>
      </Section>

      <Section title="Would pay (all time)">
        <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap" useFlexGap sx={{ mb: 1 }}>
          <Typography variant="body2">
            Clicked "Continue to payment": {pay.clickers} of {pay.clickers_needed} needed. Asked to be emailed:{" "}
            {pay.opt_ins} of {pay.opt_ins_needed} needed.
          </Typography>
          <Chip
            size="small"
            color={paymentsReady ? "success" : "default"}
            label={paymentsReady ? "Enough to build real payments" : "Not yet"}
          />
        </Stack>
        {pay.people.map((p) => {
          const details = [
            p.pay_clicks ? `clicked to pay ${p.pay_clicks}×` : null,
            p.last_pack ? `pack ${p.last_pack}` : null,
            p.came_from ? `from ${p.came_from}` : null,
            p.at_karma_test_limit ? "was using their karma test" : null,
            p.opted_in ? "asked to be emailed" : null,
          ].filter(Boolean);
          return (
            <Typography key={p.user_id} variant="body2">
              <strong>{name(p.username, p.user_id)}</strong>: {details.join(", ")}
            </Typography>
          );
        })}
        <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
          Store page views this week: {data.store_visits.reduce((a, b) => a + b.count, 0)}
          {data.store_visits.length > 0 && `, from ${data.store_visits.map((s) => `${s.name} ${s.count}`).join(", ")}`}
        </Typography>
      </Section>
    </Stack>
  );
}
