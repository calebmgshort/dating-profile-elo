import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Container from "@mui/material/Container";
import Link from "@mui/material/Link";
import MenuItem from "@mui/material/MenuItem";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { type FormEvent, useState } from "react";

import { useAuth } from "../AuthContext";
import { ApiError, GENDER_LABELS, type Gender } from "../api";

const MINIMUM_AGE = 18;

// Mirrors the backend's age_on.
function ageOn(birthDate: string, today: Date): number {
  const [year, month, day] = birthDate.split("-").map(Number);
  const beforeBirthday =
    today.getMonth() + 1 < month || (today.getMonth() + 1 === month && today.getDate() < day);
  return today.getFullYear() - year - (beforeBirthday ? 1 : 0);
}

export default function LoginPage() {
  const { login, signup } = useAuth();
  const [mode, setMode] = useState<"login" | "signup">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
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
        await signup({ email, password, gender, birth_date: birthDate });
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
          {mode === "signup" && (
            <>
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
            </>
          )}

          <Button type="submit" variant="contained" disabled={submitting}>
            {mode === "login" ? "Log in" : "Sign up"}
          </Button>

          <Typography variant="body2" align="center">
            {mode === "login" ? "Need an account? " : "Already have an account? "}
            <Link
              component="button"
              type="button"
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
