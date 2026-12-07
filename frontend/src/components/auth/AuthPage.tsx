import { useState, type FormEvent } from "react";
import { ArrowRight, Leaf, LockKeyhole, Mail, Satellite } from "lucide-react";
import api, { setCsrfToken } from "../../services/api";

interface AuthenticatedUser {
  id: string;
  email: string;
}

interface AuthResponse {
  user: AuthenticatedUser;
  csrf_token: string;
}

interface Props {
  onAuthenticated: (user: AuthenticatedUser) => void;
  initialError?: string;
}

export default function AuthPage({ onAuthenticated, initialError = "" }: Props) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [error, setError] = useState(initialError);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const isRegistering = mode === "register";

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError("");

    if (isRegistering && password !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }

    setIsSubmitting(true);
    try {
      const response = await api.post<AuthResponse>(
        `/api/auth/${isRegistering ? "register" : "login"}`,
        { email, password },
      );
      setCsrfToken(response.data.csrf_token);
      onAuthenticated(response.data.user);
    } catch (requestError: unknown) {
      if (
        typeof requestError === "object" &&
        requestError !== null &&
        "response" in requestError
      ) {
        const response = requestError.response;
        if (
          typeof response === "object" &&
          response !== null &&
          "data" in response &&
          typeof response.data === "object" &&
          response.data !== null &&
          "detail" in response.data &&
          typeof response.data.detail === "string"
        ) {
          setError(response.data.detail);
        } else {
          setError("Sign-in failed. Please try again.");
        }
      } else {
        setError("Could not reach the server. Please try again.");
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <main className="flex min-h-screen items-center justify-center px-4 py-10 sm:px-6">
      <div className="grid w-full max-w-5xl overflow-hidden rounded-3xl border border-emerald-100/10 bg-[#0b1713]/90 shadow-2xl shadow-black/30 lg:grid-cols-[1.05fr_0.95fr]">
        <section className="relative hidden min-h-[620px] flex-col justify-between overflow-hidden border-r border-white/10 bg-[radial-gradient(ellipse_at_75%_20%,rgba(83,190,126,0.2),transparent_45%),linear-gradient(145deg,#10271d,#09130f)] p-10 lg:flex">
          <div className="relative z-10 flex items-center gap-3">
            <div className="brand-mark grid h-11 w-11 place-items-center rounded-2xl bg-emerald-400/10">
              <Satellite className="text-emerald-300" size={22} />
            </div>
            <div>
              <p className="font-semibold tracking-tight text-white">NDVIxplorer</p>
              <p className="mt-1 text-[9px] font-semibold tracking-[0.16em] text-emerald-100/45">
                GREEN INTELLIGENCE
              </p>
            </div>
          </div>

          <div className="relative z-10 max-w-md">
            <div className="mb-5 grid h-12 w-12 place-items-center rounded-2xl border border-emerald-200/15 bg-emerald-200/[0.06] text-emerald-200">
              <Leaf size={22} />
            </div>
            <p className="text-xs font-semibold tracking-[0.16em] text-emerald-200/70">
              SATELLITE-POWERED INSIGHTS
            </p>
            <h1 className="mt-4 text-4xl font-semibold leading-tight tracking-tight text-white">
              See the green in every pixel.
            </h1>
            <p className="mt-4 text-sm leading-6 text-slate-400">
              Analyze vegetation, map green cover, and compare landscape change
              from your multispectral imagery.
            </p>
          </div>

          <p className="relative z-10 text-xs text-slate-500">
            Urban Green Intelligence Platform
          </p>
        </section>

        <section className="flex min-h-[620px] items-center justify-center p-6 sm:p-10">
          <div className="w-full max-w-sm">
            <div className="mb-8 lg:hidden">
              <div className="brand-mark mb-5 grid h-11 w-11 place-items-center rounded-2xl bg-emerald-400/10">
                <Satellite className="text-emerald-300" size={22} />
              </div>
              <p className="text-xs font-semibold tracking-[0.16em] text-emerald-200/70">
                NDVIXPLORER
              </p>
            </div>

            <p className="text-xs font-semibold tracking-[0.16em] text-emerald-200/65">
              {isRegistering ? "CREATE YOUR ACCOUNT" : "WELCOME BACK"}
            </p>
            <h2 className="mt-2 text-2xl font-semibold tracking-tight text-white">
              {isRegistering ? "Start exploring" : "Sign in to your workspace"}
            </h2>
            <p className="mt-2 text-sm leading-6 text-slate-400">
              {isRegistering
                ? "Create an account to save and manage your analyses."
                : "Continue to your vegetation analysis workspace."}
            </p>

            {error && (
              <p role="alert" className="alert-error mt-5 text-sm">
                {error}
              </p>
            )}

            <form className="mt-7 space-y-4" onSubmit={handleSubmit}>
              <label className="block">
                <span className="mb-2 block text-sm font-medium text-slate-300">
                  Email address
                </span>
                <span className="relative block">
                  <Mail
                    aria-hidden="true"
                    className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-500"
                    size={17}
                  />
                  <input
                    autoComplete="email"
                    className="ui-input pl-11 pr-4 text-sm"
                    name="email"
                    onChange={(event) => setEmail(event.target.value)}
                    required
                    type="email"
                    value={email}
                  />
                </span>
              </label>

              <label className="block">
                <span className="mb-2 block text-sm font-medium text-slate-300">
                  Password
                </span>
                <span className="relative block">
                  <LockKeyhole
                    aria-hidden="true"
                    className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-500"
                    size={17}
                  />
                  <input
                    autoComplete={isRegistering ? "new-password" : "current-password"}
                    className="ui-input pl-11 pr-4 text-sm"
                    minLength={12}
                    maxLength={128}
                    name="password"
                    onChange={(event) => setPassword(event.target.value)}
                    required
                    type="password"
                    value={password}
                  />
                </span>
              </label>

              {isRegistering && (
                <>
                  <p className="-mt-2 text-xs text-slate-500">
                    Use at least 12 characters.
                  </p>
                  <label className="block">
                    <span className="mb-2 block text-sm font-medium text-slate-300">
                      Confirm password
                    </span>
                    <span className="relative block">
                      <LockKeyhole
                        aria-hidden="true"
                        className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-500"
                        size={17}
                      />
                      <input
                        autoComplete="new-password"
                        className="ui-input pl-11 pr-4 text-sm"
                        maxLength={128}
                        name="confirm-password"
                        onChange={(event) => setConfirmPassword(event.target.value)}
                        required
                        type="password"
                        value={confirmPassword}
                      />
                    </span>
                  </label>
                </>
              )}

              <button
                className="btn-primary inline-flex min-h-11 w-full items-center justify-center gap-2 px-4 text-sm font-semibold disabled:opacity-60"
                disabled={isSubmitting}
                type="submit"
              >
                {isSubmitting
                  ? "Please wait..."
                  : isRegistering
                    ? "Create account"
                    : "Sign in"}
                {!isSubmitting && <ArrowRight size={16} />}
              </button>
            </form>

            <p className="mt-6 text-center text-sm text-slate-400">
              {isRegistering ? "Already have an account?" : "New to NDVIxplorer?"}{" "}
              <button
                className="font-medium text-emerald-200 transition-colors hover:text-white"
                onClick={() => {
                  setMode(isRegistering ? "login" : "register");
                  setError("");
                  setPassword("");
                  setConfirmPassword("");
                }}
                type="button"
              >
                {isRegistering ? "Sign in" : "Create account"}
              </button>
            </p>
            <p className="mt-5 text-center text-xs leading-5 text-slate-600">
              Demo accounts use email and password. Password reset and email
              verification are not configured.
            </p>
          </div>
        </section>
      </div>
    </main>
  );
}
