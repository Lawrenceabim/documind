import { useEffect } from "react";
import { useLocation, useNavigate } from "react-router";

/**
 * Sends people on to another page. Unlike `Navigate`, it does nothing when they have left
 * in the meantime. React can still show the old page for a moment after they did.
 */
export function Forward({ to }: { to: string }) {
  const { pathname } = useLocation();
  const navigate = useNavigate();
  useEffect(() => {
    if (window.location.pathname === pathname) navigate(to, { replace: true });
  }, [pathname, to, navigate]);
  return null;
}
