import { createBrowserRouter, RouterProvider } from "react-router-dom";
import { ProfessionalAuthProvider } from "./auth/ProfessionalAuthContext";
import { InstitutionalAuthProvider } from "./auth/InstitutionalAuthContext";

import { AuthProvider } from "./auth/AuthContext";
import { PortalAuthProvider } from "./auth/PortalAuthContext";
import { MarketAuthProvider } from "./auth/MarketAuthContext";
import { ToastProvider } from "./components/ui/ToastContext";
import { AppRouter } from "./app/router/AppRouter";
import { ThemeProvider } from "./app/theme/ThemeProvider";

const router = createBrowserRouter([{ path: "*", element: <AppRouter enableNavigationGuard /> }]);

export default function App() {
  return <ThemeProvider><AuthProvider><PortalAuthProvider><MarketAuthProvider><ProfessionalAuthProvider><InstitutionalAuthProvider><ToastProvider><RouterProvider router={router} /></ToastProvider></InstitutionalAuthProvider></ProfessionalAuthProvider></MarketAuthProvider></PortalAuthProvider></AuthProvider></ThemeProvider>;
}
