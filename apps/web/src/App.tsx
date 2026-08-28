import { createBrowserRouter, RouterProvider } from "react-router-dom";
import { ProfessionalAuthProvider } from "./auth/ProfessionalAuthContext";

import { AuthProvider } from "./auth/AuthContext";
import { PortalAuthProvider } from "./auth/PortalAuthContext";
import { ToastProvider } from "./components/ui/ToastContext";
import { AppRouter } from "./app/router/AppRouter";
import { ThemeProvider } from "./app/theme/ThemeProvider";

const router = createBrowserRouter([{ path: "*", element: <AppRouter enableNavigationGuard /> }]);

export default function App() {
  return <ThemeProvider><AuthProvider><PortalAuthProvider><ProfessionalAuthProvider><ToastProvider><RouterProvider router={router} /></ToastProvider></ProfessionalAuthProvider></PortalAuthProvider></AuthProvider></ThemeProvider>;
}
