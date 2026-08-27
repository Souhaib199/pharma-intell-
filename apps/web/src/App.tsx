import { createBrowserRouter, RouterProvider } from "react-router-dom";

import { AuthProvider } from "./auth/AuthContext";
import { ToastProvider } from "./components/ui/ToastContext";
import { AppRouter } from "./app/router/AppRouter";
import { ThemeProvider } from "./app/theme/ThemeProvider";

const router = createBrowserRouter([{ path: "*", element: <AppRouter enableNavigationGuard /> }]);

export default function App() {
  return <ThemeProvider><AuthProvider><ToastProvider><RouterProvider router={router} /></ToastProvider></AuthProvider></ThemeProvider>;
}
