import VisibilityIcon from "@mui/icons-material/Visibility";
import VisibilityOffIcon from "@mui/icons-material/VisibilityOff";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Checkbox from "@mui/material/Checkbox";
import Container from "@mui/material/Container";
import FormControlLabel from "@mui/material/FormControlLabel";
import IconButton from "@mui/material/IconButton";
import InputAdornment from "@mui/material/InputAdornment";
import Link from "@mui/material/Link";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { type FormEvent, useState } from "react";
import { Link as RouterLink, useLocation } from "react-router-dom";

import { useAuth } from "../AuthContext";
import { MINIMUM_AGE } from "../age";
import { ApiError } from "../api";

export default function LoginPage() {
  const { login, signup } = useAuth();
  // Links that come to sign up (e.g. from voting as a guest) open on it.
  const location = useLocation();
  const [mode, setMode] = useState<"login" | "signup">(location.state?.signup ? "signup" : "login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  // Everything else is asked later or has a default you change on /account
  // (docs/design/lighter-signup.md).
  const [agrees, setAgrees] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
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
        await signup({ email, password, adult_and_agrees: agrees });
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
            type={showPassword ? "text" : "password"}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete={mode === "login" ? "current-password" : "new-password"}
            helperText={mode === "signup" ? "At least 8 characters" : undefined}
            required
            InputProps={{
              // Instead of typing it twice: they can see what they typed, and
              // a typo is one reset email away.
              endAdornment: (
                <InputAdornment position="end">
                  <IconButton
                    aria-label={showPassword ? "Hide password" : "Show password"}
                    onClick={() => setShowPassword((shown) => !shown)}
                    onMouseDown={(e) => e.preventDefault()}
                    edge="end"
                    data-track="login_show_password"
                  >
                    {showPassword ? <VisibilityOffIcon /> : <VisibilityIcon />}
                  </IconButton>
                </InputAdornment>
              ),
            }}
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
            <FormControlLabel
              control={
                <Checkbox
                  checked={agrees}
                  onChange={(e) => setAgrees(e.target.checked)}
                  data-track="signup_agrees"
                />
              }
              label={
                <Typography variant="body2">
                  I'm {MINIMUM_AGE} or older and agree to the{" "}
                  <Link component={RouterLink} to="/terms" target="_blank">
                    Terms of use
                  </Link>{" "}
                  and{" "}
                  <Link component={RouterLink} to="/privacy" target="_blank">
                    Privacy policy
                  </Link>
                </Typography>
              }
            />
          )}

          <Button
            type="submit"
            variant="contained"
            disabled={submitting || (mode === "signup" && !agrees)}
            data-track={mode === "login" ? "login_submit" : "signup_submit"}
          >
            {mode === "login" ? "Log in" : "Sign up"}
          </Button>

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
