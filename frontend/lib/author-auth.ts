import { CognitoAuth, sessionStorageAdapter } from "amazon-cognito-identity-js";

import type { SignInOutput } from "amazon-cognito-identity-js";

const LOCAL_TOKEN_KEY = "author-token";
const apiUrl = process.env.NEXT_PUBLIC_API_URL;
const poolId = process.env.NEXT_PUBLIC_COGNITO_USER_POOL_ID;
const clientId = process.env.NEXT_PUBLIC_COGNITO_CLIENT_ID;

export const AUTHOR_API_URL = (apiUrl ?? "http://localhost:8000").replace(/\/$/, "");

function isLoopbackHttp(value: string) {
  try {
    const url = new URL(value);
    return url.protocol === "http:" && ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname);
  } catch {
    return false;
  }
}

function isHttps(value: string | undefined) {
  try {
    return Boolean(value && new URL(value).protocol === "https:");
  } catch {
    return false;
  }
}

const localMode =
  process.env.NEXT_PUBLIC_LOCAL_AUTHOR_MODE === "true" && isLoopbackHttp(AUTHOR_API_URL);
const cognitoConfigured = Boolean(poolId && clientId && isHttps(apiUrl));

export const authorAuthMode = cognitoConfigured ? "cognito" : localMode && !poolId && !clientId ? "local" : "unconfigured";

let cognito: CognitoAuth | undefined;

export function getCognitoAuth() {
  if (authorAuthMode !== "cognito" || !poolId || !clientId) {
    throw new Error("Author sign-in is not configured.");
  }
  // Sessions live only in this tab. FastAPI verifies the access token and Authors group.
  return (cognito ??= new CognitoAuth({ userPoolId: poolId, clientId, tokenStorage: sessionStorageAdapter }, undefined, false));
}

export async function signInLocally() {
  if (authorAuthMode !== "local") throw new Error("Local author mode is disabled.");
  const response = await fetch(`${AUTHOR_API_URL}/api/auth/local-session`, {
    method: "POST",
    cache: "no-store",
  });
  if (!response.ok) throw new Error("Local author mode is unavailable. Check the backend setup.");
  const session = (await response.json()) as { access_token: string };
  window.sessionStorage.setItem(LOCAL_TOKEN_KEY, session.access_token);
}

export async function getAuthorToken() {
  if (authorAuthMode === "local") return window.sessionStorage.getItem(LOCAL_TOKEN_KEY);
  if (authorAuthMode !== "cognito") return null;
  const { tokens } = await getCognitoAuth().fetchAuthSession();
  return tokens?.accessToken.toString() ?? null;
}

export async function endAuthorSession() {
  window.sessionStorage.removeItem(LOCAL_TOKEN_KEY);
  if (authorAuthMode === "cognito") await getCognitoAuth().signOut();
}

export type AuthorSignInStep = "credentials" | "new-password" | "totp" | "sms" | "email";

export function nextAuthorSignInStep(result: SignInOutput): AuthorSignInStep | null {
  if (result.isSignedIn) return null;
  switch (result.nextStep.signInStep) {
    case "CONFIRM_SIGN_IN_WITH_NEW_PASSWORD_REQUIRED":
      if (result.nextStep.missingAttributes?.length) {
        throw new Error("The author account is missing required profile fields. Complete its setup in Cognito.");
      }
      return "new-password";
    case "CONFIRM_SIGN_IN_WITH_TOTP_CODE":
      return "totp";
    case "CONFIRM_SIGN_IN_WITH_SMS_CODE":
      return "sms";
    case "CONFIRM_SIGN_IN_WITH_EMAIL_CODE":
      return "email";
    default:
      throw new Error("The author account needs additional setup in Cognito before you can sign in.");
  }
}
