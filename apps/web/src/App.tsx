import { createBrowserRouter, RouterProvider } from "react-router-dom";
import { ProfessionalAuthProvider } from "./auth/ProfessionalAuthContext";
import { InstitutionalAuthProvider } from "./auth/InstitutionalAuthContext";

import { AuthProvider } from "./auth/AuthContext";
import { PortalAuthProvider } from "./auth/PortalAuthContext";
import { ToastProvider } from "./components/ui/ToastContext";
import { AppRouter } from "./app/router/AppRouter";
import { ThemeProvider } from "./app/theme/ThemeProvider";

const router = createBrowserRouter([{ path: "*", element: <AppRouter enableNavigationGuard /> }]);

export default function App() {
  return <ThemeProvider><AuthProvider><PortalAuthProvider><ProfessionalAuthProvider><InstitutionalAuthProvider><ToastProvider><RouterProvider router={router} /></ToastProvider></InstitutionalAuthProvider></ProfessionalAuthProvider></PortalAuthProvider></AuthProvider></ThemeProvider>;
}
