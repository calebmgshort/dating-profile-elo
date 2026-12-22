import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Checkbox from "@mui/material/Checkbox";
import Container from "@mui/material/Container";
import FormControl from "@mui/material/FormControl";
import FormControlLabel from "@mui/material/FormControlLabel";
import FormLabel from "@mui/material/FormLabel";
import Link from "@mui/material/Link";
import MenuItem from "@mui/material/MenuItem";
import Radio from "@mui/material/Radio";
import RadioGroup from "@mui/material/RadioGroup";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { type FormEvent, useState } from "react";
import { Link as RouterLink } from "react-router-dom";

import { useAuth } from "../AuthContext";
import { ageOn } from "../age";
import { ApiError, GENDER_LABELS, type Gender } from "../api";

const MINIMUM_AGE = 18;

export default function LoginPage() {
  const { login, signup } = useAuth();
  const [mode, setMode] = useState<"login" | "signup">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [username, setUsername] = useState("");
  const [emailNotifications, setEmailNotifications] = useState(true);
  const [isPublic, setIsPublic] = useState(true);
  const [gender, setGender] = useState<Gender | "">("");
  const [birthDate, setBirthDate] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      if (mode === "login") {
        await login(email, password);
      } else {
        if (!gender) throw new ApiError(400, "Please choose a gender");
        if (ageOn(birthDate, new Date()) < MINIMUM_AGE) {
          throw new ApiError(403, `You must be at least ${MINIMUM_AGE} to sign up`);
        }
        await signup({
          email,
          password,
          username,
          gender,
          birth_date: birthDate,
          email_notifications: emailNotifications,
          is_public: isPublic,
        });
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Container maxWidth="xs">
      <Box sx={{ mt: 8 }}>
        <Stack component="form" spacing={2} onSubmit={handleSubmit}>
          <Typography variant="h4" align="center">
            {mode === "login" ? "Log in" : "Sign up"}
          </Typography>

          {error && <Alert severity="error">{error}</Alert>}

          <TextField
            label="Email"
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            autoComplete="email"
            required
          />
          <TextField
            label="Password"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete={mode === "login" ? "current-password" : "new-password"}
            helperText={mode === "signup" ? "At least 8 characters" : undefined}
            required
          />
          {mode === "login" && (
            <Typography variant="body2" sx={{ mt: "8px !important" }}>
              <Link
                component={RouterLink}
                to="/forgot-password"
                state={{ email }}
                underline="hover"
                data-track="login_forgot_password"
              >
                Forgot your password?
              </Link>
            </Typography>
          )}
          {mode === "signup" && (
            <>
              <TextField
                label="Username"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                autoComplete="username"
                inputProps={{ maxLength: 20 }}
                helperText="Shown to others instead of your email. 3–20 letters, numbers or underscores. You can change it later."
                required
              />
              <TextField
                select
                label="Gender"
                value={gender}
                onChange={(e) => setGender(e.target.value as Gender)}
                required
              >
                {(Object.keys(GENDER_LABELS) as Gender[]).map((g) => (
                  <MenuItem key={g} value={g}>
                    {GENDER_LABELS[g]}
                  </MenuItem>
                ))}
              </TextField>
              <TextField
                label="Birth date"
                type="date"
                value={birthDate}
                onChange={(e) => setBirthDate(e.target.value)}
                autoComplete="bday"
                helperText={`You must be at least ${MINIMUM_AGE}`}
                InputLabelProps={{ shrink: true }}
                required
              />
              <FormControl>
                <FormLabel id="visibility-label">Who can see your profiles?</FormLabel>
                <RadioGroup
                  aria-labelledby="visibility-label"
                  value={isPublic ? "public" : "private"}
                  onChange={(e) => setIsPublic(e.target.value === "public")}
                >
                  <VisibilityOption
                    value="public"
                    title="Public"
                    description="Your best profiles appear on the leaderboard, and anyone can see all your submitted profiles on your page."
                  />
                  <VisibilityOption
                    value="private"
                    title="Private"
                    description="Only people voting and giving feedback see them. Only you see where they rank."
                  />
                </RadioGroup>
              </FormControl>
              <FormControlLabel
                control={
                  <Checkbox
                    checked={emailNotifications}
                    onChange={(e) => setEmailNotifications(e.target.checked)}
                    data-track="signup_email_notifications"
                  />
                }
                label="Email me when I get feedback or replies"
              />
            </>
          )}

          <Button
            type="submit"
            variant="contained"
            disabled={submitting}
            data-track={mode === "login" ? "login_submit" : "signup_submit"}
          >
            {mode === "login" ? "Log in" : "Sign up"}
          </Button>

          {mode === "signup" && (
            <Typography variant="body2" color="text.secondary" align="center">
              By signing up you confirm you're 18 or older and agree to the{" "}
              <Link component={RouterLink} to="/terms" target="_blank">
                Terms of use
              </Link>{" "}
              and{" "}
              <Link component={RouterLink} to="/privacy" target="_blank">
                Privacy policy
              </Link>
              .
            </Typography>
          )}

          <Typography variant="body2" align="center">
            {mode === "login" ? "Need an account? " : "Already have an account? "}
            <Link
              component="button"
              type="button"
              data-track={mode === "login" ? "login_switch_to_signup" : "login_switch_to_login"}
              onClick={() => {
                setError(null);
                setMode(mode === "login" ? "signup" : "login");
              }}
            >
              {mode === "login" ? "Sign up" : "Log in"}
            </Link>
          </Typography>
        </Stack>
      </Box>
    </Container>
  );
}

function VisibilityOption({ value, title, description }: { value: string; title: string; description: string }) {
  return (
    <FormControlLabel
      value={value}
      control={<Radio data-track={`signup_visibility_${value}`} />}
      sx={{ alignItems: "flex-start", mt: 1, "& .MuiRadio-root": { pt: 0.25 } }}
      label={
        <Box>
          <Typography variant="body2" fontWeight={600}>
            {title}
          </Typography>
          <Typography variant="caption" color="text.secondary">
            {description}
          </Typography>
        </Box>
      }
    />
  );
}
