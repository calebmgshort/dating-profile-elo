import Link from "@mui/material/Link";
import { Link as RouterLink } from "react-router-dom";

import { LegalPage, LegalSection, List, P } from "../components/LegalPage";

// The rules for using the site. The photo rules here are the ones the photo
// picker repeats (components/ProfilePhotoPicker.tsx). Change the date when
// the content changes.
export default function TermsPage() {
  const contact = (
    <Link component={RouterLink} to="/contact">
      Contact page
    </Link>
  );

  return (
    <LegalPage title="Terms of use" updated="December 22, 2026">
      <LegalSection title="The deal">
        <P>
          Profile Lab (profilelaboratory.com) is run by Caleb Short in Washington State, USA. By using it, you agree
          to these terms and to the{" "}
          <Link component={RouterLink} to="/privacy">
            Privacy policy
          </Link>
          . If you don't agree, please don't use the site.
        </P>
      </LegalSection>

      <LegalSection title="Who can use it">
        <List
          items={[
            <>You must be 18 or older.</>,
            <>Give your real birth date and gender, and an email address that's yours.</>,
            <>Keep your password to yourself. You're responsible for what's done with your account.</>,
          ]}
        />
      </LegalSection>

      <LegalSection title="Photos">
        <List
          items={[
            <>No nudity or sexual content.</>,
            <>No children: nobody under 18 in any photo, including you as a child or your own kids.</>,
            <>
              Only photos you have the right to use. Don't upload photos of someone else as if they were you, or of
              other people who haven't agreed to it.
            </>,
            <>Nothing hateful, violent, illegal, or showing other people's private information.</>,
          ]}
        />
      </LegalSection>

      <LegalSection title="How to behave">
        <List
          items={[
            <>Keep feedback honest and respectful: say what would make the profile better.</>,
            <>No harassment, threats, hate, sexual comments about people, or spam.</>,
            <>Don't try to find out who someone is or contact them outside the site.</>,
            <>
              Don't game the ratings: no extra accounts, voting for your own profiles another way, bots or scripts.
            </>,
            <>Don't copy the site's content in bulk, or try to break or overload the site.</>,
          ]}
        />
      </LegalSection>

      <LegalSection title="Your content">
        <P>
          What you upload and write stays yours. You let Profile Lab store it, resize it and show it as the site
          works: to voters, on the leaderboard and your page if your account is public, and your feedback to the
          profile's owner. That permission ends when you delete it or your account, except for what the{" "}
          <Link component={RouterLink} to="/privacy">
            Privacy policy
          </Link>{" "}
          says is kept, and backups, which are gone within 30 days.
        </P>
      </LegalSection>

      <LegalSection title="Reports and moderation">
        <P>
          Anyone can report a profile, account, feedback or reply that breaks these rules. We can remove content,
          warn an account or suspend it, with or without a warning, depending on how serious it is.
        </P>
      </LegalSection>

      <LegalSection title="Ratings, karma and credits">
        <List
          items={[
            <>
              Ratings and feedback are other people's opinions. They can be wrong, and they don't promise anything
              about your dating life.
            </>,
            <>Karma and credits have no cash value and can't be exchanged for money.</>,
          ]}
        />
      </LegalSection>

      <LegalSection title="Ending things">
        <P>
          You can delete your account at any time on your Account page. We can suspend or close accounts that break
          these terms, and we may change or shut down the site.
        </P>
      </LegalSection>

      <LegalSection title="No guarantees">
        <P>
          Profile Lab is a free service provided "as is", without warranties of any kind. To the fullest extent the
          law allows, Caleb Short isn't liable for indirect or consequential damages, or for anything other users
          post or do, and isn't liable for more than $100 in total for any claim about the site.
        </P>
      </LegalSection>

      <LegalSection title="Law">
        <P>
          These terms are governed by the laws of the State of Washington, USA. Any dispute goes to the state or
          federal courts in Washington, unless the law where you live gives you the right to go to court there. If
          any part of these terms can't be enforced, the rest still applies.
        </P>
      </LegalSection>

      <LegalSection title="Changes and questions">
        <P>
          If these terms change, we'll update this page and its date; using the site after that means you accept
          them. If a change matters a lot, we'll also email everyone with an account. Questions: the {contact}.
        </P>
      </LegalSection>
    </LegalPage>
  );
}
