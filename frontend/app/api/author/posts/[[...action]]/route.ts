import { InvokeCommand, LambdaClient } from "@aws-sdk/client-lambda";
import { CognitoJwtVerifier } from "aws-jwt-verify";
import { editor } from "@/lib/editor-server";

export const dynamic = "force-dynamic";

function createVerifier() {
  return CognitoJwtVerifier.create({
    userPoolId: process.env.NEXT_PUBLIC_COGNITO_USER_POOL_ID!,
    clientId: process.env.NEXT_PUBLIC_COGNITO_CLIENT_ID!,
    tokenUse: "access",
    groups: ["Authors"],
  });
}

let verifier: ReturnType<typeof createVerifier>;
let client: LambdaClient;

function handle(request: Request) {
  const arn = process.env.EDITOR_FUNCTION_ARN;
  return editor(request, {
    origin: arn ? process.env.EDITOR_ORIGIN ?? "" : "",
    async verify(token) {
      verifier ??= createVerifier();
      const claims = await verifier.verify(token);
      if (!claims.sub || !claims.exp || !Array.isArray(claims["cognito:groups"])) throw new Error();
    },
    async invoke(event) {
      client ??= new LambdaClient({ maxAttempts: 1 });
      const result = await client.send(new InvokeCommand({
        FunctionName: arn, InvocationType: "RequestResponse", Payload: Buffer.from(JSON.stringify(event)),
      }));
      if (result.StatusCode !== 200 || result.FunctionError || !result.Payload) throw new Error();
      return JSON.parse(Buffer.from(result.Payload).toString());
    },
  });
}

export { handle as GET, handle as POST, handle as PUT, handle as DELETE };
