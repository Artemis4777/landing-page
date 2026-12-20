import { expect, test, type Page } from "@playwright/test";

const cognito = "https://cognito-idp.us-east-1.amazonaws.com/**";
const api = "http://127.0.0.1:3215";
const email = "author@example.test";
const password = "Temporary!123";
const newPassword = "NewPassword!123";
const cors = { "access-control-allow-origin": "*", "access-control-allow-headers": "*" };

function authResult(lifetime = 3600) {
  const now = Math.floor(Date.now() / 1000);
  function token(use: "access" | "id") {
    // Test fixture only. The API is intercepted; real FastAPI verifies Cognito signatures.
    const payload = { token_use: use, sub: "fixture-author", username: "fixture-author", "cognito:username": "fixture-author", iat: now, exp: now + lifetime };
    return `eyJhbGciOiJSUzI1NiJ9.${Buffer.from(JSON.stringify(payload)).toString("base64url")}.fixture`;
  }
  return { AccessToken: token("access"), IdToken: token("id"), RefreshToken: "fixture-refresh", ExpiresIn: lifetime, TokenType: "Bearer" };
}

async function startSignIn(page: Page) {
  await page.goto("/author/sign-in");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
}

async function mockCognito(page: Page, options: { forceNewPassword?: boolean; deny?: boolean; refresh?: boolean } = {}) {
  await page.route(cognito, async (route) => {
    const req = route.request();
    if (req.method() === "OPTIONS") return route.fulfill({ status: 204, headers: cors });
    const target = req.headers()["x-amz-target"];
    const body = req.postDataJSON();
    if (target === "AWSCognitoIdentityProviderService.InitiateAuth" && body.AuthFlow === "USER_SRP_AUTH") {
      expect(body.AuthParameters.USERNAME).toBe(email);
      expect(body.AuthParameters.SRP_A).toMatch(/^[0-9a-f]+$/i);
      expect(body.AuthParameters).not.toHaveProperty("PASSWORD");
      if (options.deny) {
        return route.fulfill({ status: 400, headers: cors, json: { __type: "NotAuthorizedException", message: "Fixture denied" } });
      }
      return route.fulfill({ headers: cors, json: {
        ChallengeName: "PASSWORD_VERIFIER", Session: "fixture-srp",
        ChallengeParameters: {
          USER_ID_FOR_SRP: "fixture-author", USERNAME: "fixture-author",
          SALT: "abcdef01", SRP_B: "123456789abcdef", SECRET_BLOCK: "Zml4dHVyZQ==",
        },
      } });
    }
    if (target === "AWSCognitoIdentityProviderService.RespondToAuthChallenge") {
      if (body.ChallengeName === "PASSWORD_VERIFIER") {
        expect(body.ChallengeResponses.PASSWORD_CLAIM_SIGNATURE).toBeTruthy();
        if (options.forceNewPassword) {
          return route.fulfill({ headers: cors, json: {
            ChallengeName: "NEW_PASSWORD_REQUIRED", Session: "fixture-password",
            ChallengeParameters: { requiredAttributes: "[]", userAttributes: "{}" },
          } });
        }
      } else {
        expect(body.ChallengeName).toBe("NEW_PASSWORD_REQUIRED");
        expect(body.ChallengeResponses.NEW_PASSWORD).toBe(newPassword);
      }
      return route.fulfill({ headers: cors, json: { AuthenticationResult: authResult(options.refresh ? 20 : 3600) } });
    }
    if (options.refresh && (target === "AWSCognitoIdentityProviderService.GetTokensFromRefreshToken" ||
      (target === "AWSCognitoIdentityProviderService.InitiateAuth" && body.AuthFlow === "REFRESH_TOKEN_AUTH"))) {
      return route.fulfill({ headers: cors, json: { AuthenticationResult: authResult() } });
    }
    throw new Error(`Unexpected Cognito request: ${target}`);
  });
}

test("temporary password, draft privacy, publish and unpublish, and tab sign-out", async ({ page }) => {
  await mockCognito(page, { forceNewPassword: true, refresh: true });
  let post: { version: string; status: string; slug_locked: boolean } | null = null;
  let delivery = "pending";
  let live: Record<string, string> | null = null;
  const writes: string[] = [];
  await page.route(`${api}/api/**`, async (route) => {
    const req = route.request();
    if (req.method() === "OPTIONS") return route.fulfill({ status: 204, headers: cors });
    const path = new URL(req.url()).pathname;
    if (path.startsWith("/api/author/")) {
      expect(req.headers()["authorization"]).toMatch(/^Bearer /);
      if (path.endsWith("/release")) return route.fulfill({ json: { state: delivery, release_id: "release-test" } });
      if (req.method() === "GET") return route.fulfill({ headers: cors, json: post ? [post] : [] });
      if (post) expect(new URL(req.url()).searchParams.get("version")).toBe(post.version);
      writes.push(req.method() + " " + path);
      const data = req.postDataJSON();
      if (path.endsWith("/publish")) live = data;
      if (path.endsWith("/unpublish")) live = null;
      post = { ...data, id: "fixture-post", version: String(writes.length),
        status: live ? "published" : "draft", slug_locked: Boolean(live || post?.slug_locked),
        has_private_changes: Boolean(live && req.method() === "PUT") };
      return route.fulfill({ headers: cors, json: post });
    }
    if (path === "/api/posts/fixture-notes") {
      return live ? route.fulfill({ headers: cors, json: live }) : route.fulfill({ status: 404, headers: cors });
    }
    throw new Error(`Unexpected blog request: ${path}`);
  });
  const refreshRequest = page.waitForRequest((req) => {
    const target = req.headers()["x-amz-target"];
    return target?.endsWith(".GetTokensFromRefreshToken") ||
      (target?.endsWith(".InitiateAuth") && req.postDataJSON()?.AuthFlow === "REFRESH_TOKEN_AUTH");
  });
  await startSignIn(page);
  await page.getByLabel(/Create a new password/).fill(newPassword);
  await page.getByRole("button", { name: "Continue", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Your writing" })).toBeVisible();
  await refreshRequest;
  await page.getByLabel("Title", { exact: true }).fill("Fixture notes");
  await page.getByRole("textbox", { name: "Post in Markdown", exact: true }).fill("A **private** paragraph.");
  await page.getByRole("button", { name: "Save draft" }).click();
  await expect(page.getByRole("main").getByRole("status")).toHaveText("Draft saved.");
  async function publicStatus() {
    return page.evaluate(async (url) => (await fetch(url)).status, `${api}/api/posts/fixture-notes`);
  }
  expect(await publicStatus()).toBe(404);
  await page.getByRole("button", { name: "Publish", exact: true }).click();
  await expect(page.getByRole("main").getByRole("status")).toHaveText("Publication requested.");
  expect(await publicStatus()).toBe(200);
  await page.reload();
  await expect(page.getByRole("heading", { name: "Your writing" })).toBeVisible();
  await page.getByRole("button", { name: /Fixture notes/ }).click();
  const title = page.getByLabel("Title", { exact: true });
  await expect(page.getByText(/Reader update pending/)).toBeVisible();
  delivery = "error";
  await page.getByRole("button", { name: "Check delivery" }).click();
  await expect(page.getByText(/Reader update unconfirmed/)).toBeVisible();
  delivery = "confirmed";
  await page.getByRole("button", { name: "Check delivery" }).click();
  await expect(page.getByText(/Reader checks passed/)).toBeVisible();
  const body = page.getByRole("textbox", { name: "Post in Markdown", exact: true });
  const readPublic = () => page.evaluate(async (url) => (await fetch(url)).json(), `${api}/api/posts/fixture-notes`);
  await expect(page.getByLabel("URL slug")).not.toBeEditable();
  await title.fill("Private revision");
  await body.fill("Revised paragraph");
  await page.getByRole("button", { name: "Save draft" }).click();
  await expect(page.getByRole("main").getByRole("status")).toHaveText("Draft saved.");
  expect(await readPublic()).toMatchObject({ title: "Fixture notes", body_markdown: "A **private** paragraph." });
  await page.reload();
  await page.getByRole("button", { name: /Private revision/ }).click();
  await expect(body).toHaveValue("Revised paragraph");
  await page.getByRole("button", { name: "Publish changes" }).click();
  await expect(page.getByRole("main").getByRole("status")).toHaveText("Publication requested.");
  expect(await readPublic()).toMatchObject({ title: "Private revision", body_markdown: "Revised paragraph" });
  await body.fill("Unsubmitted changes");
  writes.length = 0;
  await page.getByRole("button", { name: "Unpublish" }).click();
  await expect(page.getByRole("main").getByRole("status")).toHaveText(/Withdrawal requested/);
  expect(await publicStatus()).toBe(404);
  expect(writes).toEqual(["POST /api/author/posts/fixture-post/unpublish"]);
  await page.reload();
  await page.getByRole("button", { name: /Private revision/ }).click();
  await expect(body).toHaveValue("Unsubmitted changes");
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL("/author/sign-in");
  await page.goto("/author");
  await expect(page).toHaveURL("/author/sign-in");
});

test("rejected Cognito credentials stay on sign-in", async ({ page }) => {
  await mockCognito(page, { deny: true });
  await startSignIn(page);
  await expect(page.getByRole("main").getByRole("alert")).toHaveText("The email or password was not accepted.");
  await expect(page.getByLabel("Password", { exact: true })).toHaveValue("");
  await expect(page).toHaveURL("/author/sign-in");
});

test("a valid Cognito login without author access cannot enter the editor", async ({ page }) => {
  await mockCognito(page);
  await page.route(`${api}/api/author/posts`, (route) => route.request().method() === "OPTIONS"
    ? route.fulfill({ status: 204, headers: cors })
    : route.fulfill({ status: 403, headers: cors, json: { detail: "Not an author" } }));
  await startSignIn(page);
  await expect(page.getByRole("main").getByRole("alert")).toHaveText("This account does not have access to the private editor.");
  await page.goto("/author");
  await expect(page).toHaveURL("/author/sign-in");
});
