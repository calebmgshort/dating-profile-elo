import Alert from "@mui/material/Alert";
import FormControlLabel from "@mui/material/FormControlLabel";
import Link from "@mui/material/Link";
import Paper from "@mui/material/Paper";
import Switch from "@mui/material/Switch";
import Typography from "@mui/material/Typography";
import { useEffect, useState } from "react";
import { Link as RouterLink } from "react-router-dom";

import { LegalPage, LegalSection, List, P } from "../components/LegalPage";
import { analyticsAllowed, globalPrivacyControl, onConsentChange, setAnalyticsConsent } from "../visit";

// What the site keeps and why. Keep it true: it describes app/models.py,
// app/account_deletion.py, frontend/src/visit.ts and the retention in
// app/event_retention.py, deploy/backup.sh and deploy/journald/. Change the
// date when the content changes.
export default function PrivacyPage() {
  const contact = (
    <Link component={RouterLink} to="/contact">
      Contact page
    </Link>
  );

  return (
    <LegalPage title="Privacy policy" updated="December 24, 2026">
      <LegalSection title="Who we are">
        <P>
          Profile Lab (profilelaboratory.com) is run by Caleb Short, an individual in Washington State, USA. For any
          question or request about your data, use the {contact}; you don't need to be logged in.
        </P>
      </LegalSection>

      <LegalSection title="What we collect">
        <List
          items={[
            <>
              <strong>Your account:</strong> your email address, your password (stored only as a one-way hash, never
              readable), your username (made up for you at sign-up, until you change it), your gender and birth date
              (asked the first time you vote, give feedback or make a profile), and your choices: whether your account
              is public, and whether to get emails about feedback.
            </>,
            <>
              <strong>Photos you upload.</strong> They're resized, and their hidden data (such as where and with what
              camera a photo was taken) is removed before they're stored.
            </>,
            <>
              <strong>Profiles you build,</strong> with everything you put on them.
            </>,
            <>
              <strong>Your votes:</strong> which profile you picked, how long you took, and when. They rate the
              profiles. Other people can't see how you voted.
            </>,
            <>
              <strong>Votes before you can vote for real.</strong> You can vote without an account, or before you've
              confirmed your email. Those votes are kept under a random ID your browser makes up, and don't count
              yet. When you sign up or log in in that browser, they become your account's, and they count once your
              email is confirmed. Votes that never count are deleted 30 days after the last one. Before they count,
              they're checked for signs of careless or automated voting, and the admin may look at them.
            </>,
            <>
              <strong>Feedback and replies you write.</strong> Only you and the profile's owner can see them, plus
              the admin if someone reports them.
            </>,
            <>
              <strong>Reports</strong> you send about a profile, account, feedback or reply. Only the admin sees
              them.
            </>,
            <>
              <strong>Messages from the Contact page:</strong> the message, the page you were on, your browser type,
              and your email address if you give one. If you aren't logged in, also your IP address, to stop spam.
            </>,
            <>
              <strong>Usage analytics,</strong> if allowed (see below): the pages you view and some buttons you click,
              with a random ID your browser makes up and an ID for each visit. For the first page of a visit, the
              name of the site that sent you there, if any. When you're logged in, they're linked to your account.
              Actions such as signing up, logging in (including a wrong password) and voting are also noted on our
              side, linked to your account but not to your browser unless analytics are allowed.
            </>,
            <>
              <strong>Server logs:</strong> like most websites, the server logs each request with your IP address,
              the page asked for and your browser type, for security and fixing problems. When a request fails
              with an error, we also note what kind of request it was and the error, without your IP address.
            </>,
          ]}
        />
      </LegalSection>

      <LegalSection title="Who can see what">
        <List
          items={[
            <>
              With a <strong>public</strong> account, anyone can see your username, your page (/u/your-username)
              with your submitted profiles, and your best profiles on the leaderboard.
            </>,
            <>
              With a <strong>private</strong> account, your submitted profiles are kept off the leaderboard and
              your page, but are still shown to people while they vote (logged in or not), without your username.
            </>,
            <>Drafts, and photos not on a submitted profile, are only for you.</>,
            <>Your email address and birth date are never shown to other people. Profiles show your age.</>,
            <>
              The admin (Caleb) can see account details and submitted profiles, to run the site and act on reports.
            </>,
          ]}
        />
      </LegalSection>

      <LegalSection title="How we use it">
        <P>
          To run the site and rate profiles; to send the emails you need (confirming your address, resetting your
          password, telling you about a warning or suspension, or what happened to a report you sent) and the feedback emails you chose (turn them off any
          time on your Account page or with the link in each one); to act on reports and keep the site safe; and to
          understand how the site is used so it can get better.
        </P>
        <P>
          There are no ads. We don't sell your data or share it with advertisers or data brokers, and we don't use
          outside trackers, analytics companies or social media scripts.
        </P>
      </LegalSection>

      <LegalSection title="Services that handle data for us">
        <List
          items={[
            <>
              <strong>Hetzner</strong> hosts the site and its database on a server in Nuremberg, Germany.
            </>,
            <>
              <strong>Resend</strong> sends our emails, so it sees your email address and the email's content.
            </>,
            <>
              <strong>Backblaze</strong> stores our backups of the database and photos.
            </>,
          ]}
        />
        <P>They only handle the data to provide those services to us.</P>
      </LegalSection>

      <LegalSection title="What your browser keeps">
        <P>
          We don't use cookies. The site keeps a few things in your browser's local storage: your login, your
          analytics choice, some display preferences (such as feet or centimeters), and, if analytics are allowed,
          the random visitor and visit IDs. If you vote before your votes can count, it also keeps the random ID
          they're kept under. That one is needed for voting itself, so it's kept whatever your analytics choice.
        </P>
      </LegalSection>

      <LegalSection title="Analytics choices">
        <P>
          If your browser sends the Global Privacy Control signal, we don't collect usage analytics at all. If your
          browser's time zone is in Europe, we ask first and collect nothing unless you say yes. Anyone can turn them
          off here:
        </P>
        <AnalyticsSetting />
      </LegalSection>

      <LegalSection title="How long we keep it">
        <List
          items={[
            <>Your account and what you've added: until you delete them or your account.</>,
            <>Usage analytics: 13 months, then deleted.</>,
            <>Server logs, and records of errors on the site: about 30 days.</>,
            <>Backups: up to 30 days. Anything deleted from the site is gone from backups within 30 days.</>,
            <>Contact messages and reports: kept, so we can follow up; see below for what account deletion removes.</>,
          ]}
        />
      </LegalSection>

      <LegalSection title="Deleting your account">
        <P>You can delete your account on your Account page. Then:</P>
        <List
          items={[
            <>Your photos, draft profiles and notifications are deleted.</>,
            <>
              Your email address, username and password are removed. Your username can't be taken by anyone else
              for 30 days.
            </>,
            <>
              Profiles you submitted are no longer shown, and are kept only as gender, age and height, so the ratings
              of profiles they were compared with stay right.
            </>,
            <>The text of feedback and replies you wrote is erased.</>,
            <>Your votes are kept, no longer linked to anyone, so other people's ratings don't change.</>,
            <>Votes you cast that hadn't counted yet are deleted.</>,
            <>Your gender and birth month are kept, without anything that identifies you, for anonymous counts.</>,
            <>
              Contact messages you sent keep their text, but not your email, browser type or IP address. Reports you
              sent stay, without your name.
            </>,
            <>Usage analytics stop being linked to your account.</>,
          ]}
        />
      </LegalSection>

      <LegalSection title="Your rights">
        <P>
          You can see and change most of your data on your Account page, and delete your account there. To ask for a
          copy of your data, a correction, or for anything else to be deleted, use the {contact}. We'll reply within
          30 days.
        </P>
        <P>
          If you're in the EU, the EEA or the UK, the GDPR gives you these rights too, plus the right to object and
          to complain to your data protection authority. We use your data to provide the service you signed up for,
          for our legitimate interests (keeping the site safe and working, and acting on reports), and for usage
          analytics with your consent.
        </P>
      </LegalSection>

      <LegalSection title="Age">
        <P>
          Profile Lab is for people 18 and over. We don't knowingly collect data about anyone younger, and we delete
          accounts we learn belong to someone under 18.
        </P>
      </LegalSection>

      <LegalSection title="Changes">
        <P>
          If this policy changes, we'll update this page and its date. If a change matters a lot, we'll also email
          everyone with an account.
        </P>
      </LegalSection>
    </LegalPage>
  );
}

function AnalyticsSetting() {
  const [allowed, setAllowed] = useState(analyticsAllowed);
  useEffect(() => onConsentChange(() => setAllowed(analyticsAllowed())), []);
  const gpc = globalPrivacyControl();

  return (
    <Paper variant="outlined" sx={{ p: 2 }}>
      {gpc ? (
        <Alert severity="info">
          Your browser sends Global Privacy Control, so usage analytics are off in this browser.
        </Alert>
      ) : (
        <>
          <FormControlLabel
            control={<Switch checked={allowed} onChange={(e) => setAnalyticsConsent(e.target.checked)} />}
            label={allowed ? "Usage analytics are on in this browser" : "Usage analytics are off in this browser"}
          />
          <Typography variant="body2" color="text.secondary">
            This only affects this browser. Turning it off also deletes its random IDs.
          </Typography>
        </>
      )}
    </Paper>
  );
}
