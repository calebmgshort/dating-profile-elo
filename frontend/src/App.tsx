import CompareArrowsIcon from "@mui/icons-material/CompareArrows";
import PhotoLibraryIcon from "@mui/icons-material/PhotoLibrary";
import UploadIcon from "@mui/icons-material/Upload";
import AppBar from "@mui/material/AppBar";
import Box from "@mui/material/Box";
import Container from "@mui/material/Container";
import Tab from "@mui/material/Tab";
import Tabs from "@mui/material/Tabs";
import Toolbar from "@mui/material/Toolbar";
import Typography from "@mui/material/Typography";
import { Navigate, Route, Routes, useLocation, useNavigate } from "react-router-dom";

import ComparePage from "./pages/ComparePage";
import GalleryPage from "./pages/GalleryPage";
import UploadPage from "./pages/UploadPage";

const TABS = [
  { path: "/upload", label: "Upload", icon: <UploadIcon /> },
  { path: "/gallery", label: "Gallery", icon: <PhotoLibraryIcon /> },
  { path: "/compare", label: "Compare", icon: <CompareArrowsIcon /> },
];

function NavBar() {
  const location = useLocation();
  const navigate = useNavigate();
  const currentTab = TABS.some((tab) => tab.path === location.pathname)
    ? location.pathname
    : false;

  return (
    <AppBar position="static">
      <Toolbar>
        <Typography variant="h6" sx={{ mr: 4 }}>
          Photo Elo
        </Typography>
        <Tabs
          value={currentTab}
          onChange={(_, value: string) => navigate(value)}
          textColor="inherit"
          indicatorColor="secondary"
        >
          {TABS.map((tab) => (
            <Tab key={tab.path} value={tab.path} label={tab.label} icon={tab.icon} iconPosition="start" />
          ))}
        </Tabs>
      </Toolbar>
    </AppBar>
  );
}

export default function App() {
  return (
    <>
      <NavBar />
      <Container maxWidth="lg">
        <Box sx={{ py: 4 }}>
          <Routes>
            <Route path="/" element={<Navigate to="/upload" replace />} />
            <Route path="/upload" element={<UploadPage />} />
            <Route path="/gallery" element={<GalleryPage />} />
            <Route path="/compare" element={<ComparePage />} />
          </Routes>
        </Box>
      </Container>
    </>
  );
}
