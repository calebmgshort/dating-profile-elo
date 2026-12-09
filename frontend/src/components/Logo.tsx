import SvgIcon, { type SvgIconProps } from "@mui/material/SvgIcon";

/** The Profile Lab mark: a flask with a heart in it. Takes the text colour,
 *  like any MUI icon. The favicon (public/favicon.svg) is the same drawing. */
export default function Logo(props: SvgIconProps) {
  return (
    <SvgIcon viewBox="0 0 24 24" {...props}>
      <path
        d="M8.5 2.5h7M10 2.5v6L4.6 18.2a2 2 0 0 0 1.8 3h11.2a2 2 0 0 0 1.8-3L14 8.5v-6"
        fill="none"
        stroke="currentColor"
        strokeWidth={1.6}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path d="M12 19l-2.4-2.3a1.45 1.45 0 0 1 2.4-1.6 1.45 1.45 0 0 1 2.4 1.6z" />
    </SvgIcon>
  );
}
