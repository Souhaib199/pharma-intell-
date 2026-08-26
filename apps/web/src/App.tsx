import { BrowserRouter } from "react-router-dom";

import { AuthProvider } from "./auth/AuthContext";
import { ToastProvider } from "./components/ui/ToastContext";
import { AppRouter } from "./app/router/AppRouter";

export default function App() {
  return <BrowserRouter><AuthProvider><ToastProvider><AppRouter /></ToastProvider></AuthProvider></BrowserRouter>;
}
