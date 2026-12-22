import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import type { ReactNode } from "react";

// The layout of the Privacy policy and Terms of use pages.
export function LegalPage({ title, updated, children }: { title: string; updated: string; children: ReactNode }) {
  return (
    <Stack spacing={4} sx={{ py: 4, maxWidth: 760, mx: "auto" }}>
      <Stack spacing={1}>
        <Typography variant="h3" component="h1">
          {title}
        </Typography>
        <Typography variant="body2" color="text.secondary">
          Last updated {updated}
        </Typography>
      </Stack>
      {children}
    </Stack>
  );
}

export function LegalSection({ title, children }: { title: string; children: ReactNode }) {
  return (
    <Stack spacing={1.5} component="section">
      <Typography variant="h5" component="h2">
        {title}
      </Typography>
      {children}
    </Stack>
  );
}

export function P({ children }: { children: ReactNode }) {
  return <Typography variant="body1">{children}</Typography>;
}

export function List({ items }: { items: ReactNode[] }) {
  return (
    <Typography component="ul" variant="body1" sx={{ pl: 3, my: 0, "& li + li": { mt: 0.75 } }}>
      {items.map((item, i) => (
        <li key={i}>{item}</li>
      ))}
    </Typography>
  );
}
