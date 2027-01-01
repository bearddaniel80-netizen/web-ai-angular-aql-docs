import { createRemoteJWKSet, jwtVerify } from "jose";

const keys = createRemoteJWKSet(new URL(process.env.OAUTH_JWKS_URL));

export async function requireLogin(req, res, next) {
  const [scheme, token] = (req.headers.authorization ?? "").split(" ");
  if (scheme !== "Bearer" || !token) {
    return res.status(401).json({ error: "Sign in required" });
  }

  let claims;
  try {
    ({ payload: claims } = await jwtVerify(token, keys, {
      issuer: process.env.OAUTH_ISSUER,
      algorithms: ["RS256"],
      requiredClaims: ["exp"],
    }));
  } catch (error) {
    console.warn("Token rejected:", error.message);
    return res.status(401).json({ error: "Invalid or expired token" });
  }

  if (
    claims.azp !== "aql-web" ||
    !claims.scope?.split(" ").includes("docs:read") ||
    !claims.preferred_username
  ) {
    return res.status(403).json({ error: "Not allowed" });
  }

  res.locals.username = claims.preferred_username;
  next();
}

export const denyUsers = (...names) => (req, res, next) =>
  names.includes(res.locals.username)
    ? res.status(403).json({ error: "Not allowed" })
    : next();