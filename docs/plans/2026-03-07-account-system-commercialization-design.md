# Account System Commercialization Design

Date: 2026-03-07
Status: Approved

## Overview

Upgrade the account system from prototype to production-ready for a developer-facing SaaS public launch. Covers security hardening, email verification, password reset, and infrastructure additions (Redis + Alibaba Cloud DirectMail).

## Current State

- Email + password registration (no verification)
- JWT access token (30min) + refresh token (7d), both stored in localStorage
- No rate limiting, no token revocation, no password reset flow
- Password policy: >= 6 characters only
- SSE endpoints receive access token via query param
- No terms of service tracking

## Design

### 1. Infrastructure: Redis

Add Redis as a shared infrastructure component for rate limiting, token blacklist, and temporary token storage.

**Docker Compose:**
```yaml
redis:
  image: redis:7-alpine
  ports:
    - "6379:6379"
  volumes:
    - redis_data:/data
```

**Backend module:** `app/redis.py`
```python
import redis.asyncio as redis
from app.config import settings

pool = redis.ConnectionPool.from_url(settings.redis_url)

async def get_redis() -> redis.Redis:
    return redis.Redis(connection_pool=pool)
```

**Config addition:**
```
redis_url: str = "redis://localhost:6379/0"
```

### 2. Infrastructure: Alibaba Cloud DirectMail

Email service for verification and password reset emails.

**New module:** `app/services/email_service.py`

- Uses `alibabacloud-dm20151123` SDK
- Template-based: verification email, password reset email
- Config: `aliyun_dm_access_key_id`, `aliyun_dm_access_key_secret`, `aliyun_dm_sender` (e.g. `noreply@domain.com`)
- HTML email templates stored in `app/templates/` (verification, reset)

**Prerequisites (manual, one-time):**
1. Enable DirectMail in Alibaba Cloud console
2. Add and verify sender domain (DNS TXT/MX records)
3. Create sender address (e.g. noreply@yourdomain.com)
4. Get AccessKey ID/Secret (recommend RAM sub-account with DirectMail-only permissions)

### 3. Security: Login Rate Limiting

Redis-based sliding window rate limit on `/auth/login`.

**Rules:**
- Per IP: max 10 attempts per 5 minutes
- Per email: max 5 attempts per 5 minutes
- On limit exceeded: return 429 Too Many Requests with `Retry-After` header

**Implementation:** FastAPI middleware or dependency that checks Redis counters before processing login. Key pattern: `rate:login:ip:{ip}`, `rate:login:email:{email}`. Use Redis INCR + EXPIRE.

### 4. Security: Password Policy

Strengthen from ">=6 chars" to:
- Minimum 8 characters
- Must contain at least 2 of: uppercase, lowercase, digit, special character

**Implementation:** Validation function in `auth.py`, called from register and change-password endpoints. Frontend mirrors the same rules for immediate feedback.

### 5. Security: Token Revocation (Redis Blacklist)

When a user changes password or deletes account, blacklist their active tokens.

**Mechanism:**
- On password change: store `blacklist:user:{user_id}:{timestamp}` in Redis. All tokens issued before this timestamp are invalid.
- On token verification: check if token's `iat` (issued-at) is before the blacklist timestamp.
- TTL: set Redis key TTL to match access token max lifetime (30 min), so keys auto-expire.

**Changes to JWT payload:** Add `iat` claim (issued-at timestamp) to both access and refresh tokens.

**Changes to `decode_token`:** After decoding, check Redis blacklist. If `iat < blacklist_timestamp`, reject token.

### 6. Security: Refresh Token in httpOnly Cookie

Move refresh token from localStorage to httpOnly cookie to prevent XSS theft.

**Backend changes:**
- `/auth/login` and `/auth/register`: set refresh token as httpOnly, Secure, SameSite=Lax cookie instead of returning in response body.
- `/auth/refresh`: read refresh token from cookie instead of request body.
- `/auth/logout` (new endpoint): clear the refresh token cookie.
- Cookie name: `refresh_token`
- Cookie path: `/api/v1/auth` (restrict to auth endpoints only)
- `Secure` flag: true in production (HTTPS), false in dev (HTTP)

**Frontend changes:**
- Remove all `localStorage.getItem/setItem("refresh_token")` calls
- Axios client: add `withCredentials: true` for auth requests
- Remove refresh token from login/register response handling
- Logout calls new `/auth/logout` endpoint

### 7. Security: SSE Token Improvement

Current: access token passed as `?token=` query param (logged in URLs, referrer headers).

**Improvement:** Use a short-lived SSE ticket system:
1. Client calls `POST /auth/sse-ticket` with Bearer token -> returns a one-time `ticket` (UUID, stored in Redis with 30s TTL, mapped to user_id)
2. Client connects to SSE with `?ticket={ticket}`
3. Server validates ticket from Redis, deletes it (one-time use), extracts user_id
4. Access token never appears in URL

### 8. Security: Frontend Refresh Race Condition Fix

When multiple requests get 401 simultaneously, they all try to refresh the token.

**Fix:** Queue concurrent refresh attempts behind a single promise.

```typescript
let refreshPromise: Promise<string> | null = null;

async function refreshAccessToken(): Promise<string> {
  if (refreshPromise) return refreshPromise;
  refreshPromise = doRefresh().finally(() => { refreshPromise = null; });
  return refreshPromise;
}
```

### 9. Feature: Email Verification (Inline Code)

Verification code entered on the same page (no redirect), similar to Notion/Linear.

**Flow:**
1. User fills email + password + display name, clicks register
2. `POST /auth/register` creates account with `is_email_verified = false`, generates 6-digit code, stores in Redis with 10min TTL: `verify_code:{user_id} -> code`, sends code via DirectMail
3. Frontend shows code input UI on the same page (no navigation)
4. User checks email, enters 6-digit code
5. `POST /auth/verify-email` with `{code}` — server validates against Redis, sets `is_email_verified = true`

**Restrictions for unverified accounts:**
- Can log in and view the app
- Cannot trigger pipeline analysis (main paid feature)
- Shown a banner: "Please verify your email to unlock full features"

**Resend:** `POST /auth/resend-verification` — rate limited to 1 per minute per user. Generates new code, invalidates old one.

**Model change:** Add `is_email_verified: bool = False` to User model. New Alembic migration.

### 10. Feature: Forgot Password / Reset

**Flow:**
1. User clicks "Forgot password" -> enters email
2. `POST /auth/forgot-password` — if email exists, generate reset token (UUID), store in Redis with 1h TTL: `reset:{token} -> user_id`. Send reset email.
3. Always return 200 (don't reveal if email exists)
4. User clicks link: `{frontend_url}/reset-password?token={token}`
5. Frontend shows new password form, calls `POST /auth/reset-password` with token + new password
6. Server validates token, updates password, deletes Redis key, blacklists old tokens

**Rate limit:** Max 3 reset requests per email per hour.

### 11. Feature: Terms of Service Acceptance

**Model change:** Add to User:
- `tos_accepted_at: datetime | None` — when they accepted
- `tos_version: str | None` — which version (e.g. "1.0")

**Flow:**
- Registration endpoint requires `tos_accepted: bool` field (must be true)
- On register, record `tos_accepted_at` and current `tos_version`
- If TOS version changes, frontend shows a modal on next login asking user to accept new version

### 12. New Logout Endpoint

Currently logout is frontend-only. Add server-side logout:

`POST /auth/logout`:
- Clear refresh token cookie
- Blacklist current access token in Redis (TTL = remaining token lifetime)
- Return 200

## Files Changed

**New files:**
- `app/redis.py` — Redis connection pool
- `app/services/email_service.py` — DirectMail email sender
- `app/services/oauth_service.py` — OAuth provider abstraction (Google + GitHub)
- `app/templates/verify_code_email.html` — verification code email template
- `app/templates/reset_password_email.html` — reset link email template
- `alembic/versions/xxx_add_email_verification_oauth_tos.py` — migration

**Modified files:**
- `docker-compose.yml` — add Redis service
- `app/config.py` — Redis URL, DirectMail config, OAuth config, frontend URL
- `app/models/user.py` — add `is_email_verified`, `tos_accepted_at`, `tos_version`, `oauth_provider`, `oauth_provider_id`; `password_hash` nullable
- `app/auth.py` — password policy, token blacklist check, iat claim, SSE ticket
- `app/api/v1/auth.py` — all endpoint changes (rate limit, cookie, verification code, reset, logout, TOS, OAuth routes)
- `frontend/src/api/client.ts` — refresh race fix, withCredentials, remove refresh_token localStorage
- `frontend/src/auth/AuthContext.tsx` — remove refresh_token handling, add logout API call, add OAuth login
- `frontend/src/api/endpoints.ts` — new auth endpoints (verify, reset, OAuth)
- `frontend/src/api/types.ts` — updated types

**New frontend pages/components:**
- OAuth callback page (`/oauth/callback`)
- Forgot password page (`/forgot-password`)
- Reset password page (`/reset-password`)
- Verification code input component (inline in register form)
- Email verification banner component
- OAuth login buttons (Google + GitHub)
- Updated registration form (TOS checkbox, password strength indicator)

### 13. Feature: OAuth Login (Google + GitHub)

Support one-click login/registration via Google and GitHub. OAuth users skip email verification (their email is already verified by the provider).

**Shared OAuth Architecture:**

All OAuth providers share the same backend flow, making it easy to add more providers later.

**Backend module:** `app/services/oauth_service.py`

Each provider implements:
- `get_auth_url(state)` — generate redirect URL to provider
- `exchange_code(code)` — exchange authorization code for access token
- `get_user_info(access_token)` — fetch user email + name + avatar

**Flow:**
1. Frontend redirects to `GET /auth/oauth/{provider}` (provider = `google` | `github`)
2. Backend generates OAuth state token (stored in Redis, 10min TTL), redirects to provider's auth URL
3. User authorizes on provider's page
4. Provider redirects to `GET /auth/oauth/{provider}/callback?code=...&state=...`
5. Backend validates state, exchanges code for token, fetches user info
6. If email exists in DB: log in (issue JWT + refresh cookie)
7. If email is new: create account with `is_email_verified = true`, `oauth_provider = provider`, `oauth_provider_id = provider_uid`
8. Redirect to frontend with a one-time login ticket (same mechanism as SSE ticket, Section 7): `{frontend_url}/oauth/callback?ticket={ticket}`
9. Frontend calls `POST /auth/oauth/ticket` with ticket to receive access token + user data

**Model changes:** Add to User:
- `oauth_provider: str | None` — "google", "github", or null (email registration)
- `oauth_provider_id: str | None` — provider's unique user ID

Users with `oauth_provider` set have no `password_hash` (nullable). They cannot use change-password or email-password login.

**Account linking:** If a user registered via email and later logs in via OAuth with the same email, link the accounts (set `oauth_provider` fields). User can then log in either way.

**Google OAuth config:**
- `google_oauth_client_id`
- `google_oauth_client_secret`
- Auth URL: `https://accounts.google.com/o/oauth2/v2/auth`
- Token URL: `https://oauth2.googleapis.com/token`
- Scopes: `openid email profile`

**GitHub OAuth config:**
- `github_oauth_client_id`
- `github_oauth_client_secret`
- Auth URL: `https://github.com/login/oauth/authorize`
- Token URL: `https://github.com/login/oauth/access_token`
- Scopes: `read:user user:email`

**Frontend changes:**
- Login page: "Sign in with Google" and "Sign in with GitHub" buttons
- Register page: same OAuth buttons
- New `/oauth/callback` page to handle redirect and exchange ticket
- `password_hash` becomes optional in User model (OAuth users have no password)

## Not In Scope (Second Batch)

- Login history / security audit log
- Session management (view/revoke active sessions)
- Phone number binding (requires business license)
- 2FA/MFA
- Data export (GDPR)
