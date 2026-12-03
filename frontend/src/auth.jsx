// Remembers who is signed in (token + user) and shares it with every page.
import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { login, me, register } from "./api";

const AUTH_KEY = "hyrion-auth";
const AuthContext = createContext(null);

function loadSaved() {
  try {
    return JSON.parse(localStorage.getItem(AUTH_KEY));
  } catch {
    return null;
  }
}

export function AuthProvider({ children }) {
  const [auth, setAuth] = useState(loadSaved); // { token, user } or null
  const [checking, setChecking] = useState(() => Boolean(loadSaved()));

  const save = useCallback((value) => {
    if (value) localStorage.setItem(AUTH_KEY, JSON.stringify(value));
    else localStorage.removeItem(AUTH_KEY);
    setAuth(value);
  }, []);

  const signOut = useCallback(() => save(null), [save]);

  // The backend says the token expired → sign out everywhere.
  useEffect(() => {
    window.addEventListener("hyrion-session-ended", signOut);
    return () => window.removeEventListener("hyrion-session-ended", signOut);
  }, [signOut]);

  // On page load, confirm a saved token is still valid.
  useEffect(() => {
    if (!loadSaved()) return;
    me()
      .then((user) => save({ ...loadSaved(), user }))
      .catch(() => {}) // a 401 already signs out through the event above
      .finally(() => setChecking(false));
  }, [save]);

  const signIn = async (email, password) => save(await login(email, password));
  const signUp = async (form) => save(await register(form));

  return (
    <AuthContext.Provider value={{ user: auth?.user ?? null, checking, signIn, signUp, signOut }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}