import NotificationsIcon from "@mui/icons-material/Notifications";
import Badge from "@mui/material/Badge";
import Divider from "@mui/material/Divider";
import IconButton from "@mui/material/IconButton";
import ListItemText from "@mui/material/ListItemText";
import Menu from "@mui/material/Menu";
import MenuItem from "@mui/material/MenuItem";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { useState } from "react";
import { useNavigate } from "react-router-dom";

import { type AppNotification, markNotificationsRead } from "../api";
import { useNotifications } from "../notifications";

function ago(iso: string): string {
  const minutes = Math.round((Date.now() - new Date(iso).getTime()) / 60_000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  return new Date(iso).toLocaleDateString(undefined, { dateStyle: "medium" });
}

/** The bell in the app bar: every notification, newest first, unread ones
 *  in bold. Opening one marks it read and goes where it leads. */
export default function NotificationsMenu() {
  const navigate = useNavigate();
  const { state, refresh } = useNotifications();
  const [anchor, setAnchor] = useState<HTMLElement | null>(null);
  const notifications = state?.notifications ?? [];

  const open = (notification: AppNotification) => {
    setAnchor(null);
    if (!notification.read) markNotificationsRead({ ids: [notification.id] }).then(refresh, () => {});
    navigate(notification.link);
  };

  const markAll = () => {
    markNotificationsRead({ all: true }).then(refresh, () => {});
  };

  return (
    <>
      <Tooltip title="Notifications">
        <IconButton
          color="inherit"
          aria-label="Notifications"
          data-track="nav_notifications"
          onClick={(e) => {
            setAnchor(e.currentTarget);
            refresh();
          }}
        >
          {/* A red dot while anything is unread; the menu says how much. */}
          <Badge color="error" variant="dot" invisible={!state?.unread}>
            <NotificationsIcon />
          </Badge>
        </IconButton>
      </Tooltip>
      <Menu
        anchorEl={anchor}
        open={anchor !== null}
        onClose={() => setAnchor(null)}
        anchorOrigin={{ vertical: "bottom", horizontal: "right" }}
        transformOrigin={{ vertical: "top", horizontal: "right" }}
        slotProps={{ paper: { sx: { width: 380, maxWidth: "calc(100vw - 32px)", maxHeight: 480 } } }}
      >
        {notifications.length === 0 && (
          <MenuItem disabled>
            <Typography variant="body2">Nothing yet.</Typography>
          </MenuItem>
        )}
        {notifications.map((n) => (
          <MenuItem key={n.id} onClick={() => open(n)} sx={{ whiteSpace: "normal", alignItems: "flex-start" }}>
            <ListItemText
              primary={n.text}
              secondary={ago(n.created_at)}
              primaryTypographyProps={{ variant: "body2", fontWeight: n.read ? 400 : 600 }}
            />
          </MenuItem>
        ))}
        {(state?.unread ?? 0) > 0 && <Divider />}
        {(state?.unread ?? 0) > 0 && (
          <MenuItem onClick={markAll}>
            <Typography variant="body2" color="primary">
              Mark all as read
            </Typography>
          </MenuItem>
        )}
      </Menu>
    </>
  );
}
