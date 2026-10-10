# Web Application Security Checks

Selected browsing correction execution report — 2026-10-10: default Content
queries use a fixed native creation range and existing fixed-origin/session
boundaries. Existing escaped owner/type/sharing clauses, bounded paging, no-store
responses, account switching and cancellation remain intact. Access adds optional
safe sharing/type metadata; absent/unavailable evidence stays unknown. Frontend
renders plain React text, isolates mixed-direction names, and uses only validated
local item/account inspection links plus the existing Portal item URL. No hidden
ACL completeness, impersonation, effective service access or mutation authority
is inferred. Backend scoped gate: 187 tests, Ruff/format passed; frontend 57 tests,
lint/format/types/build and independent source review passed. Mounted/live proof
is pending. This is a scoped report, not a full deployment/security acceptance;
parked logging-settings changes are excluded. No live Portal or host changes.
**Version 2.0 — Agent-Ready Edition**

> **Authoritative References:**
> [OWASP Top 10 (2021)](https://owasp.org/Top10/) · [OWASP ASVS v4.0](https://owasp.org/www-project-application-security-verification-standard/) · [OWASP Cheat Sheet Series](https://cheatsheetseries.owasp.org/) · [NIST SP 800-63B](https://pages.nist.gov/800-63-3/sp800-63b.html) · [Mozilla Web Security Guidelines](https://infosec.mozilla.org/guidelines/web_security) · [CWE/SANS Top 25](https://cwe.mitre.org/top25/) · [OWASP API Security Top 10](https://owasp.org/www-project-api-security/) · [OWASP DevSecOps Guideline](https://owasp.org/www-project-devsecops-guideline/)

---

## How to Use This Document

This file is structured for both **human review** and **automated agent execution**.

### Severity Legend

| Badge | Level | Definition |
| 🔴 CRITICAL | Immediate exploitation risk | Direct data exposure or full system compromise |
| 🟠 HIGH | Significant impact | Exploitable with moderate effort; major damage |
| 🟡 MEDIUM | Conditional risk | Requires specific conditions to exploit |
| 🟢 LOW | Hardening / Best Practice | Reduces attack surface or information leakage |

### Check Status Symbols

| Symbol | Meaning |
|--------|---------|
| `[ ]` | Not checked yet |
| `[x]` | PASS — requirement met |
| `[!]` | FAIL — issue found, action required |
| `[-]` | N/A — not applicable to this project |

### Agent Instructions (read before executing)

1. **Scan before assuming.** Read every relevant source file before marking a check as PASS or FAIL.
2. **Apply fixes directly** in the codebase — do not just report issues.
3. **Never break existing functionality.** Test after every change.
4. **Never hardcode secrets.** Use `.env.example` with placeholder values for any new env vars.
5. **Document every change** in the `## Execution Report` section at the bottom of this file.
6. **Run all existing tests** after applying fixes and record results.
7. **Mark each check** with `[x]` (pass) or `[!]` (fail/fixed) after inspection.

---

## Table of Contents

1. [Secrets & Environment Variables](#1-secrets--environment-variables)
2. [HTTPS & TLS/SSL](#2-https--tlsssl)
3. [Input Validation & Sanitization](#3-input-validation--sanitization)
4. [SQL Injection Prevention](#4-sql-injection-prevention)
5. [Output Encoding & API Response Safety](#5-output-encoding--api-response-safety)
6. [Rate Limiting & Brute-Force Protection](#6-rate-limiting--brute-force-protection)
7. [Password Policy](#7-password-policy)
8. [Password Storage](#8-password-storage)
9. [CAPTCHA & Bot Protection](#9-captcha--bot-protection)
10. [CORS Policy](#10-cors-policy)
11. [Security Headers](#11-security-headers)
12. [Directory Listing & File Access Control](#12-directory-listing--file-access-control)
13. [Dependency Management](#13-dependency-management)
14. [Error Handling & Logging](#14-error-handling--logging)
15. [Authentication & Authorization](#15-authentication--authorization)
16. [CSRF Protection](#16-csrf-protection)
17. [Cryptography](#17-cryptography)
18. [File Upload Security](#18-file-upload-security)
19. [Security Testing in CI/CD](#19-security-testing-in-cicd)
20. [Infrastructure & Server Hardening](#20-infrastructure--server-hardening)
21. [Execution Report](#21-execution-report)

---

## 1. Secrets & Environment Variables

**References:** [OWASP Secrets Management Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html) · CWE-312 · CWE-798 · CWE-215
**ASVS:** V14.3

> **Objective:** Ensure no credentials, API keys, or sensitive configuration values exist in source code or version control history.

| ID | Severity | Check | Pass Criteria | Status |
| 1.1 | 🔴 CRITICAL | `.env` file is listed in `.gitignore` and has never been committed | `git ls-files .env` returns empty; `.gitignore` contains `.env` entry | `[ ]` |
| 1.2 | 🟡 MEDIUM | `.env.example` file exists with all required variables using safe placeholder values | File exists; no real secrets; all required keys documented | `[ ]` |
| 1.3 | 🔴 CRITICAL | No secrets, API keys, tokens, or passwords are hardcoded anywhere in source code | Full codebase grep for patterns: `password=`, `secret=`, `api_key=`, `token=` returns no hardcoded real values | `[ ]` |
| 1.4 | 🟠 HIGH | Sensitive config files are in `.gitignore` | `.gitignore` contains entries for `*.pem`, `*.key`, `*.p12`, `config/database.yml`, `*.pfx`, `serviceAccount*.json` | `[ ]` |
| 1.5 | 🔴 CRITICAL | Git history has been scanned for previously committed secrets | `truffleHog` or `gitleaks` scan returns no findings; if found, history has been purged via `git filter-repo` | `[ ]` |
| 1.6 | 🟠 HIGH | In production, secrets are loaded from environment variables or a secrets manager — not from flat files | Code reads from `process.env`, `os.environ`, Vault, AWS Secrets Manager, or equivalent — not from hardcoded file paths | `[ ]` |
| 1.7 | 🟠 HIGH | Secrets are never printed to logs or stdout | No `console.log`, `print()`, or `logger.*` calls output secret values; log scrubbing middleware is in place if needed | `[ ]` |
| 1.8 | 🟡 MEDIUM | Different secrets are used per environment (dev / staging / production) | Environment-specific `.env` files or Vault paths are configured; no shared secrets across environments | `[ ]` |

**Agent Actions:**
- Run: `git ls-files --error-unmatch .env 2>&1` — should error (file not tracked)
- Run: `grep -rn "password\s*=\s*['\"][^$]" --include="*.js" --include="*.py" --include="*.php" .` for hardcoded secrets
- Run: `gitleaks detect --source . --report-format json --report-path gitleaks-report.json`
- Scan `.gitignore` and add any missing sensitive file patterns
- Add all required env vars to `.env.example` with values like `your-value-here`

---

## 2. HTTPS & TLS/SSL

**References:** [OWASP TLS Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Transport_Layer_Security_Cheat_Sheet.html) · [Mozilla Server Side TLS](https://wiki.mozilla.org/Security/Server_Side_TLS) · NIST SP 800-52r2 · CWE-319 · CWE-326
**ASVS:** V9.1, V9.2

> **Objective:** Ensure all data in transit is encrypted using modern, properly configured TLS.

| ID | Severity | Check | Pass Criteria | Status |
| 2.1 | 🔴 CRITICAL | All production traffic uses HTTPS — no plaintext HTTP endpoints | No HTTP-only endpoints; server rejects or redirects HTTP | `[ ]` |
| 2.2 | 🟠 HIGH | HTTP requests are automatically redirected to HTTPS with HTTP 301 | `curl -I http://yourdomain.com` returns `301 Moved Permanently` with `Location: https://...` | `[ ]` |
| 2.3 | 🟠 HIGH | TLS version is 1.2 minimum; TLS 1.3 preferred; TLS 1.0 and 1.1 are disabled | `nmap --script ssl-enum-ciphers` or SSL Labs shows only TLS 1.2+ | `[ ]` |
| 2.4 | 🟠 HIGH | SSL certificate is valid, not expired, and issued by a trusted CA | Certificate CN/SAN matches domain; expiry > 30 days; issuer is trusted | `[ ]` |
| 2.5 | 🟠 HIGH | Only strong cipher suites are enabled (Mozilla Intermediate or Modern profile) | No RC4, DES, 3DES, EXPORT, NULL ciphers; SSL Labs grade A or A+ | `[ ]` |
| 2.6 | 🟠 HIGH | No self-signed certificates in production | Certificate chain validates to a public CA root | `[ ]` |
| 2.7 | 🟠 HIGH | All cookies have the `Secure` attribute set | Every `Set-Cookie` response header includes `; Secure` | `[ ]` |
| 2.8 | 🟡 MEDIUM | Certificate auto-renewal is configured (e.g. Let's Encrypt + Certbot cron) | Renewal cron/systemd timer exists and has run successfully | `[ ]` |
| 2.9 | 🟡 MEDIUM | HSTS is enabled (see Section 11 for full header spec) | `Strict-Transport-Security` header present in all HTTPS responses | `[ ]` |

**Agent Actions:**
- Add server-level HTTP → HTTPS redirect in nginx/Apache/app config
- Verify TLS config in `nginx.conf` or `apache2.conf`: `ssl_protocols TLSv1.2 TLSv1.3;`
- Add `Secure` flag to all cookie-setting middleware
- Check cert expiry: `echo | openssl s_client -connect yourdomain.com:443 2>/dev/null | openssl x509 -noout -dates`
- External validation: [https://www.ssllabs.com/ssltest/](https://www.ssllabs.com/ssltest/) — target A+

---

## 3. Input Validation & Sanitization

**References:** [OWASP Input Validation Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Input_Validation_Cheat_Sheet.html) · [OWASP XSS Prevention Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Cross_Site_Scripting_Prevention_Cheat_Sheet.html) · CWE-20 · CWE-79 · CWE-22
**ASVS:** V5.1, V5.2, V5.3

> **Objective:** All untrusted input is validated server-side and sanitized before use, preventing XSS, injection, and path traversal attacks.

| ID | Severity | Check | Pass Criteria | Status |
| 3.1 | 🔴 CRITICAL | All user input is validated on the server — never trust client-side validation alone | Every request handler validates inputs independently of any frontend checks | `[ ]` |
| 3.2 | 🟠 HIGH | Input is validated for type, length, format, and range for every field | Schema validation library in use (e.g. Zod, Joi, Pydantic, Cerberus, Laravel Validator) on all endpoints | `[ ]` |
| 3.3 | 🟠 HIGH | Allowlist (whitelist) approach used — reject anything not explicitly permitted | Validation rules define what IS allowed, not just what is blocked | `[ ]` |
| 3.4 | 🟠 HIGH | User-supplied HTML is sanitized with a trusted library before storage or rendering | DOMPurify (frontend), Bleach (Python), HtmlSanitizer (.NET), or equivalent in use; `sanitize()` called before any HTML is stored | `[ ]` |
| 3.5 | 🔴 CRITICAL | User input is never rendered in HTML without output encoding | No raw `innerHTML`, `dangerouslySetInnerHTML`, `{!! !!}`, `|raw`, or `v-html` with unsanitized user data | `[ ]` |
| 3.6 | 🟠 HIGH | File path inputs are validated to prevent Path Traversal (`../`) | Inputs used in file operations are canonicalized and checked to be within the allowed directory | `[ ]` |
| 3.7 | 🟡 MEDIUM | Request body size is limited to prevent memory exhaustion | Max body size configured in server (e.g. `client_max_body_size` in nginx; `limit_req` or framework-level body parser limit) | `[ ]` |
| 3.8 | 🟡 MEDIUM | Query string and URL parameter values are validated server-side | Route/query params pass through the same validation pipeline as body params | `[ ]` |
| 3.9 | 🟡 MEDIUM | JSON/XML payloads are validated against a strict schema | No schema-less `JSON.parse()` feeding directly into DB or business logic | `[ ]` |
| 3.10 | 🟡 MEDIUM | XXE (XML External Entity) injection is prevented | XML parsers have external entity processing disabled; `libxml_disable_entity_loader(true)` or equivalent | `[ ]` |

**Agent Actions:**
- Identify all route handlers; add schema validation middleware to those missing it
- Search for `innerHTML =`, `dangerouslySetInnerHTML`, `eval(`, `document.write(` with user-controlled data
- Search for `../` or `path.join(userInput)` without canonicalization check
- Add body size limit in server config or framework middleware

---

## 4. SQL Injection Prevention

**References:** [OWASP SQL Injection Prevention Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/SQL_Injection_Prevention_Cheat_Sheet.html) · [OWASP Query Parameterization Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Query_Parameterization_Cheat_Sheet.html) · CWE-89 · OWASP Top 10 A03:2021
**ASVS:** V5.3

> **Objective:** Eliminate all SQL injection vectors by using parameterized queries or a safe ORM throughout the entire codebase.

| ID | Severity | Check | Pass Criteria | Status |
| 4.1 | 🔴 CRITICAL | All database queries use Parameterized Queries or Prepared Statements | No query is constructed by string concatenation or interpolation with user input | `[ ]` |
| 4.2 | 🔴 CRITICAL | No raw string concatenation used to build SQL queries | Grep for `"SELECT" +`, `f"SELECT`, `"WHERE id=" + userInput` returns no results | `[ ]` |
| 4.3 | 🟠 HIGH | ORM usage is verified to be safe — no unsafe Raw Query escape hatches | All `.raw()`, `query()`, `execute()` calls are reviewed; user input not interpolated | `[ ]` |
| 4.4 | 🟠 HIGH | Database user account follows Least Privilege Principle | App DB user has only SELECT/INSERT/UPDATE/DELETE on its own schema; no DROP, CREATE, or system table access | `[ ]` |
| 4.5 | 🔴 CRITICAL | Database error messages are never shown to end users | Catch blocks return generic errors; raw DB errors logged server-side only | `[ ]` |
| 4.6 | 🟡 MEDIUM | Stored Procedures are parameterized internally (not using dynamic SQL inside) | Any stored procedures reviewed for internal EXEC or sp_executesql with concatenation | `[ ]` |
| 4.7 | 🟡 MEDIUM | NoSQL injection is prevented for MongoDB/Redis/Elasticsearch-based queries | User input is never passed directly as query operators (`$where`, `$regex`); input is typed and validated | `[ ]` |

**Agent Actions:**
- Run: `grep -rn "query\s*=\s*['\"]SELECT\|['\"]INSERT\|['\"]UPDATE\|['\"]DELETE" . | grep -v "?"` to find raw SQL
- Review every `db.query()`, `connection.execute()`, `cursor.execute()` call
- Migrate any unsafe queries to parameterized form
- Verify DB user permissions: `SHOW GRANTS FOR 'appuser'@'localhost';`

---

## 5. Output Encoding & API Response Safety

**References:** [OWASP API Security Top 10](https://owasp.org/www-project-api-security/) · [OWASP Mass Assignment Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Mass_Assignment_Cheat_Sheet.html) · CWE-200 · CWE-359 · CWE-213
**ASVS:** V5.3, V13.2

> **Objective:** API responses expose only the minimum required data; sensitive fields are never leaked; output is correctly encoded.

| ID | Severity | Check | Pass Criteria | Status |
| 5.1 | 🟠 HIGH | API responses never include sensitive fields not required by the client | Fields like `password`, `password_hash`, `secret`, `internal_id`, `ssn`, `cvv` are excluded from all API responses | `[ ]` |
| 5.2 | 🟠 HIGH | Response serializers use explicit field allowlists, not full model dumps | Serializer/DTO explicitly lists returned fields; `to_json()` or `model.toObject()` not used raw | `[ ]` |
| 5.3 | 🟠 HIGH | Mass Assignment is prevented — users cannot update protected fields via API | Framework-level protection in place (`$fillable`/`$guarded` in Laravel; `attr_accessible` in Rails; DTO binding in Spring) | `[ ]` |
| 5.4 | 🟡 MEDIUM | Response headers do not reveal stack, framework version, or server version | `X-Powered-By`, `Server` headers are removed or neutralized | `[ ]` |
| 5.5 | 🟠 HIGH | All text data rendered in HTML context passes through context-aware output encoding | Template engine auto-escaping is enabled (never disabled globally); raw output only for pre-sanitized content | `[ ]` |
| 5.6 | 🟡 MEDIUM | API responses include correct `Content-Type` header to prevent MIME sniffing | Every JSON response returns `Content-Type: application/json`; file responses return correct MIME types | `[ ]` |
| 5.7 | 🟡 MEDIUM | Paginated endpoints do not expose total record counts that leak sensitive user data | Pagination metadata limited to what the requesting user is authorized to know | `[ ]` |
| 5.8 | 🟡 MEDIUM | Error responses use consistent status codes and generic messages | 404 vs 403 not used interchangeably in ways that confirm resource existence to unauthorized users | `[ ]` |

**Agent Actions:**
- Audit all serializer/response builder files
- Search for `JSON.stringify(user)`, `res.json(user)`, `jsonify(model)` — verify only safe fields returned
- Remove `X-Powered-By` and `Server` headers in server config
- Enable template auto-escaping if not already active

---

## 6. Rate Limiting & Brute-Force Protection

**References:** [OWASP Blocking Brute Force Attacks](https://owasp.org/www-community/controls/Blocking_Brute_Force_Attacks) · [OWASP Authentication Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html) · CWE-307 · CWE-799 · NIST SP 800-63B §5.2.2
**ASVS:** V2.2, V13.4

> **Objective:** Prevent automated brute-force, credential stuffing, and enumeration attacks on all sensitive endpoints.

| ID | Severity | Check | Pass Criteria | Status |
| 6.1 | 🟠 HIGH | Login endpoint is rate-limited per IP | Max 5 attempts per 15 minutes per IP; subsequent attempts return 429 Too Many Requests | `[ ]` |
| 6.2 | 🟠 HIGH | After repeated failures, exponential backoff or lockout is applied | Response delay increases after each failure, or account is temporarily locked after threshold | `[ ]` |
| 6.3 | 🟠 HIGH | Password reset endpoint has its own independent rate limit | Max 3-5 reset requests per hour per email and per IP | `[ ]` |
| 6.4 | 🟠 HIGH | Registration endpoint is protected against automated mass registration | Rate limit applied; CAPTCHA enforced (see Section 9) | `[ ]` |
| 6.5 | 🟠 HIGH | Login failure messages are generic — do not reveal whether email or password was wrong | Response is always: "Invalid credentials" — never "Email not found" or "Wrong password" | `[ ]` |
| 6.6 | 🟡 MEDIUM | Sensitive action endpoints have independent rate limits | Endpoints for email change, password change, 2FA setup, etc. are individually rate-limited | `[ ]` |
| 6.7 | 🟡 MEDIUM | Repeated failures are logged and trigger alerts | Failed login bursts are recorded in security logs; alerting configured for anomalous patterns | `[ ]` |
| 6.8 | 🟡 MEDIUM | Rate limiting is applied on both IP and User ID dimensions | Rate limit stores state per-IP AND per-user to prevent distributed attacks | `[ ]` |
| 6.9 | 🟡 MEDIUM | Rate limit headers are returned to clients | `Retry-After`, `X-RateLimit-Limit`, `X-RateLimit-Remaining` headers returned on 429 responses | `[ ]` |

**Agent Actions:**
- Add rate limiting middleware to: `/login`, `/register`, `/forgot-password`, `/reset-password`, `/api/sensitive/*`
- Libraries: `express-rate-limit` (Node), `flask-limiter` (Python), `rack-attack` (Rails), `throttle_requests` (Laravel)
- Verify error messages do not enumerate emails/users
- Add rate limit logging to security event log

---

## 7. Password Policy

**References:** [NIST SP 800-63B §5.1.1](https://pages.nist.gov/800-63-3/sp800-63b.html) · [OWASP Authentication Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html) · CWE-521
**ASVS:** V2.1

> **Objective:** Enforce a modern evidence-based password policy aligned with NIST SP 800-63B. Note: NIST no longer recommends mandatory complexity rules — focus on length and breach detection instead.

| ID | Severity | Check | Pass Criteria | Status |
| 7.1 | 🟠 HIGH | Minimum password length is 8 characters (12+ recommended) | Registration and password-change endpoints enforce `minLength >= 8`; 12 strongly preferred | `[ ]` |
| 7.2 | 🟡 MEDIUM | Maximum password length allows at least 64 characters | No artificial cap below 64 characters (NIST requirement); bcrypt/Argon2 handles this internally | `[ ]` |
| 7.3 | 🟡 MEDIUM | All printable ASCII characters including spaces are accepted in passwords | No character-type restrictions that silently strip or reject valid characters | `[ ]` |
| 7.4 | 🟠 HIGH | Common and breached passwords are rejected | Integration with HaveIBeenPwned Passwords API (`k-Anonymity` model) or local blocklist of top 10,000 passwords | `[ ]` |
| 7.5 | 🟢 LOW | Mandatory periodic password expiration is NOT enforced without cause | No forced rotation unless breach is detected; aligns with NIST 800-63B §5.1.1.2 | `[ ]` |
| 7.6 | 🟢 LOW | Visual password strength meter displayed during creation | Strength meter present on registration and password-change screens | `[ ]` |
| 7.7 | 🟡 MEDIUM | Passwords containing username or email are rejected | Server-side check prevents `password.includes(username)` or `password.includes(email)` | `[ ]` |
| 7.8 | 🟡 MEDIUM | Password confirmation field validated server-side as well as client-side | Both `password` and `password_confirmation` sent and compared on server | `[ ]` |

---

## 8. Password Storage

**References:** [OWASP Password Storage Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html) · CWE-916 · CWE-312 · CWE-261
**ASVS:** V2.4

> **Objective:** Passwords must be stored using a modern adaptive hashing algorithm. Plain text or weak hashing (MD5, SHA-1, SHA-256 unsalted) is an automatic CRITICAL failure.

| ID | Severity | Check | Pass Criteria | Status |
| 8.1 | 🔴 CRITICAL | Passwords are never stored in plain text | Database password column contains hashed values only; verified by inspecting actual DB values | `[ ]` |
| 8.2 | 🔴 CRITICAL | Hashing algorithm is Argon2id, bcrypt, or scrypt — no others | `password_hash()` with `PASSWORD_ARGON2ID`; `argon2-cffi`; `bcrypt` library; or equivalent | `[ ]` |
| 8.3 | 🔴 CRITICAL | MD5, SHA-1, SHA-256, or SHA-512 are NOT used for password hashing | Grep for `md5(`, `sha1(`, `sha256(`, `hashlib.md5`, `crypto.createHash('sha')` applied to passwords | `[ ]` |
| 8.4 | 🟠 HIGH | Argon2id parameters meet minimum requirements | `m >= 19456` (19 MB memory), `t >= 2` iterations, `p = 1` parallelism (OWASP 2024 recommendation) | `[ ]` |
| 8.5 | 🟠 HIGH | bcrypt work factor is 12 or higher | `bcrypt.hash(password, 12)` or equivalent; factor verified in code | `[ ]` |
| 8.6 | 🟠 HIGH | A unique cryptographically random salt is used per password | Library handles this automatically (Argon2, bcrypt); no manual salt reuse | `[ ]` |
| 8.7 | 🔴 CRITICAL | Passwords are never logged anywhere | No `logger.info(password)`, no `console.log(req.body)` that includes password fields | `[ ]` |
| 8.8 | 🔴 CRITICAL | Passwords are never returned in API responses or URLs | API responses and URL parameters never contain password values in any form | `[ ]` |
| 8.9 | 🟡 MEDIUM | Work factor upgrade mechanism exists (re-hash on login) | On successful login, if hash was created with old parameters, it is re-hashed with current parameters and saved | `[ ]` |
| 8.10 | 🟡 MEDIUM | Password reset uses a secure token, not the password itself in emails | Reset emails contain a one-time token (URL), not the user's current or new password | `[ ]` |

**Agent Actions:**
- Audit password hashing code; replace any insecure algorithms
- Search: `grep -rn "md5\|sha1\|sha256" . | grep -i "pass"`
- Verify bcrypt rounds: `grep -rn "bcrypt" . | grep "rounds\|saltRounds\|genSalt"`
- Check for password logging: `grep -rn "console.log\|logger\." . | grep -i "password\|pass\|pwd"`

---

## 9. CAPTCHA & Bot Protection

**References:** [OWASP Automated Threats to Web Applications](https://owasp.org/www-project-automated-threats-to-web-applications/) · OAT-012 · OAT-019 · CWE-799
**ASVS:** V12.1

> **Objective:** Protect public-facing forms and APIs from automated abuse, scraping, and account creation bots.

| ID | Severity | Check | Pass Criteria | Status |
| 9.1 | 🟠 HIGH | CAPTCHA on the registration form | reCAPTCHA v3 / hCaptcha / Cloudflare Turnstile token verified server-side before account creation | `[ ]` |
| 9.2 | 🟠 HIGH | CAPTCHA on the password reset form | CAPTCHA token required and validated server-side before sending reset email | `[ ]` |
| 9.3 | 🟡 MEDIUM | CAPTCHA or bot protection on the login form after threshold | CAPTCHA triggered after N failed attempts, or Turnstile applied passively | `[ ]` |
| 9.4 | 🟡 MEDIUM | CAPTCHA on contact / feedback forms | Any public form that sends emails or creates records has bot protection | `[ ]` |
| 9.5 | 🔴 CRITICAL | CAPTCHA verification happens server-side — never client-side only | Server calls CAPTCHA provider API to verify token; client-side token alone is never trusted | `[ ]` |
| 9.6 | 🟡 MEDIUM | Honeypot fields used as supplemental bot detection | Hidden form fields that only bots fill in; submissions with those fields populated are rejected | `[ ]` |
| 9.7 | 🟢 LOW | CAPTCHA provider's privacy implications considered | If GDPR/privacy compliance required, Cloudflare Turnstile or hCaptcha preferred over Google reCAPTCHA | `[ ]` |

**Agent Actions:**
- Add CAPTCHA widget to registration, password reset, and contact forms
- Add server-side CAPTCHA verification before processing those forms
- Example: POST to `https://www.google.com/recaptcha/api/siteverify` with secret key and response token
- Add honeypot field: `<input type="text" name="website" style="display:none" tabindex="-1" autocomplete="off">`

---

## 10. CORS Policy

**References:** [OWASP CORS Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/CORS_Cheat_Sheet.html) · [MDN CORS documentation](https://developer.mozilla.org/en-US/docs/Web/HTTP/CORS) · CWE-942 · CWE-346
**ASVS:** V14.5

> **Objective:** CORS policy must be explicitly configured to allow only trusted origins with only the required methods and headers.

| ID | Severity | Check | Pass Criteria | Status |
| 10.1 | 🔴 CRITICAL | `Access-Control-Allow-Origin: *` is NOT used for authenticated APIs | Wildcard origin only acceptable for fully public, read-only, non-credentialed APIs | `[ ]` |
| 10.2 | 🟠 HIGH | Allowed origins are explicitly defined in a server-side allowlist | `CORS_ALLOWED_ORIGINS` env var or config contains explicit list; no pattern matching on untrusted parts of the Origin header | `[ ]` |
| 10.3 | 🟡 MEDIUM | Only required HTTP methods are listed in `Access-Control-Allow-Methods` | Does not include `PUT`, `PATCH`, `DELETE` if those are not actually used cross-origin | `[ ]` |
| 10.4 | 🟡 MEDIUM | `Access-Control-Allow-Headers` is restricted to only required headers | Does not use `*`; lists only headers the API actually reads | `[ ]` |
| 10.5 | 🔴 CRITICAL | `Access-Control-Allow-Credentials: true` is NEVER combined with `Access-Control-Allow-Origin: *` | This combination is both invalid per spec and a security failure if misconfigured | `[ ]` |
| 10.6 | 🟡 MEDIUM | Preflight `OPTIONS` requests are handled correctly | Server responds to `OPTIONS` with appropriate CORS headers and `204 No Content` | `[ ]` |
| 10.7 | 🟡 MEDIUM | CORS configuration is applied in the backend — not faked by a client-side proxy | CORS headers set in server middleware; no client-side CORS bypass proxies in use for production | `[ ]` |
| 10.8 | 🟢 LOW | `Access-Control-Max-Age` is set to reduce preflight requests | Value set to `86400` (24h) or appropriate value to cache preflight responses | `[ ]` |

**Agent Actions:**
- Locate CORS configuration (middleware or server config)
- Verify `origin` is validated against an explicit allowlist
- Confirm no `*` on credentialed APIs
- Test: `curl -H "Origin: https://evil.com" -I https://yourdomain.com/api/user` — should NOT reflect back the evil origin

---

## 11. Security Headers

**References:** [OWASP Secure Headers Project](https://owasp.org/www-project-secure-headers/) · [Mozilla Observatory](https://observatory.mozilla.org/) · CWE-1021 · CWE-116
**ASVS:** V14.4

> **Objective:** All HTTP responses include appropriate security headers that instruct browsers to enforce security policies.

| Header | Required Value | Severity | Status |
| `Strict-Transport-Security` | `max-age=31536000; includeSubDomains; preload` | 🟠 HIGH | `[ ]` |
| `Content-Security-Policy` | Explicitly defined per app; minimum: `default-src 'self'` | 🟠 HIGH | `[ ]` |
| `X-Content-Type-Options` | `nosniff` | 🟠 HIGH | `[ ]` |
| `X-Frame-Options` | `DENY` or `SAMEORIGIN` | 🟠 HIGH | `[ ]` |
| `Referrer-Policy` | `strict-origin-when-cross-origin` | 🟡 MEDIUM | `[ ]` |
| `Permissions-Policy` | `camera=(), microphone=(), geolocation=(), payment=()` (customize per app) | 🟡 MEDIUM | `[ ]` |
| `Cache-Control` | `no-store` on all authenticated / sensitive pages | 🟡 MEDIUM | `[ ]` |
| `X-Powered-By` | **Must be removed** — not sent | 🟡 MEDIUM | `[ ]` |
| `Server` | **Removed or neutralized** — no version info | 🟡 MEDIUM | `[ ]` |

**Additional Security Header Checks:**

| ID | Severity | Check | Pass Criteria | Status |
| 11.1 | 🟠 HIGH | CSP does not include `unsafe-inline` for scripts | `script-src` does not contain `'unsafe-inline'`; use nonces or hashes instead | `[ ]` |
| 11.2 | 🟠 HIGH | CSP does not include `unsafe-eval` | `script-src` does not contain `'unsafe-eval'`; eliminates eval-based XSS | `[ ]` |
| 11.3 | 🟡 MEDIUM | CSP is validated with a CSP evaluation tool | [https://csp-evaluator.withgoogle.com/](https://csp-evaluator.withgoogle.com/) returns no critical findings | `[ ]` |
| 11.4 | 🟡 MEDIUM | HSTS preload list submission is considered for high-value domains | Domain submitted to [https://hstspreload.org/](https://hstspreload.org/) after HSTS is confirmed stable | `[ ]` |

**Agent Actions:**
- Add security headers middleware (e.g. `helmet` for Express, `django-csp` for Django, `secure` gem for Rails)
- Example nginx config block:
  ```nginx
  add_header Strict-Transport-Security "max-age=31536000; includeSubDomains; preload" always;
  add_header X-Content-Type-Options "nosniff" always;
  add_header X-Frame-Options "DENY" always;
  add_header Referrer-Policy "strict-origin-when-cross-origin" always;
  server_tokens off;
  ```
- Validate with: [https://securityheaders.com/](https://securityheaders.com/) — target grade A
- Validate with: [https://observatory.mozilla.org/](https://observatory.mozilla.org/) — target 85+

---

## 12. Directory Listing & File Access Control

**References:** [OWASP Testing Guide OTG-CONFIG-004](https://owasp.org/www-project-web-security-testing-guide/) · CWE-548 · CWE-552 · CWE-538
**ASVS:** V12.5

> **Objective:** The web server must not expose directory contents, source files, configuration files, or backup files to HTTP requests.

| ID | Severity | Check | Pass Criteria | Status |
| 12.1 | 🟠 HIGH | Directory listing is disabled on the web server | `curl https://yourdomain.com/uploads/` returns 403, not an HTML directory listing | `[ ]` |
| 12.2 | 🔴 CRITICAL | `.env`, `.git`, and config files are inaccessible via URL | `curl https://yourdomain.com/.env` returns 403 or 404; never 200 with file contents | `[ ]` |
| 12.3 | 🔴 CRITICAL | `.git` directory is blocked from public access | `curl https://yourdomain.com/.git/config` returns 403/404; never exposes repo | `[ ]` |
| 12.4 | 🟠 HIGH | Backup and temporary files not present in web root | No `*.bak`, `*.old`, `*.sql`, `*.zip`, `*.tar.gz`, `*~`, `*.orig` accessible via HTTP | `[ ]` |
| 12.5 | 🟠 HIGH | User-uploaded files are not stored inside the public web root | Uploads stored in a directory outside the document root or in object storage (S3/GCS) | `[ ]` |
| 12.6 | 🔴 CRITICAL | Uploaded files cannot be executed as scripts by the web server | Server configured to prevent PHP/Python/Node execution in upload directories | `[ ]` |
| 12.7 | 🟡 MEDIUM | Source code files and dotfiles are blocked | `.php`, `.py`, `.rb`, `.env`, `.htaccess` source is never served raw | `[ ]` |
| 12.8 | 🟡 MEDIUM | Log files are not accessible via URL | `/logs/`, `/var/log/`, `debug.log` return 403; never 200 | `[ ]` |

**Agent Actions:**
- nginx: Add `autoindex off;` and deny rules for sensitive paths:
  ```nginx
  location ~ /\. { deny all; }
  location ~* \.(env|git|sql|bak|log)$ { deny all; }
  ```
- Apache: Add `Options -Indexes` and `<FilesMatch>` blocks in `.htaccess`
- Move upload directory outside document root or configure `location /uploads { ... php_admin_flag engine off; }`

---

## 13. Dependency Management

**References:** [OWASP A06:2021 – Vulnerable and Outdated Components](https://owasp.org/Top10/A06_2021-Vulnerable_and_Outdated_Components/) · [OWASP Dependency Check](https://owasp.org/www-project-dependency-check/) · CWE-1035 · CWE-829
**ASVS:** V14.2

> **Objective:** All third-party dependencies are tracked, pinned to known versions, and regularly audited for known vulnerabilities.

| ID | Severity | Check | Pass Criteria | Status |
| 13.1 | 🟠 HIGH | All dependencies are pinned to specific versions | `package.json`/`requirements.txt`/`Gemfile.lock` uses exact versions; no `*`, `^latest`, `~` floating ranges in lockfiles | `[ ]` |
| 13.2 | 🟠 HIGH | Dependency audit is run and returns no Critical or High CVEs | `npm audit --audit-level=high` / `pip-audit` / `bundle-audit` exits 0 | `[ ]` |
| 13.3 | 🔴 CRITICAL | No dependencies with known Critical severity CVEs are in use unmitigated | All Critical CVEs either patched, or formally risk-accepted with compensating controls | `[ ]` |
| 13.4 | 🟡 MEDIUM | Automated dependency scanning is integrated in CI/CD | Dependabot, Snyk, or OWASP Dependency-Check runs on every PR | `[ ]` |
| 13.5 | 🟡 MEDIUM | Frontend CDN-loaded libraries use Subresource Integrity (SRI) hashes | Every `<script src="https://cdn...">` includes `integrity="sha384-..."` and `crossorigin="anonymous"` | `[ ]` |
| 13.6 | 🟡 MEDIUM | No abandoned or unmaintained packages are used | All packages have had a release or commit within the last 2 years | `[ ]` |
| 13.7 | 🟡 MEDIUM | Security patches are applied within 30 days of disclosure | Process exists to receive CVE notifications and apply patches promptly | `[ ]` |
| 13.8 | 🟢 LOW | License compliance is checked alongside security audits | No GPL/AGPL licenses in commercial dependencies unless legally cleared | `[ ]` |

**Agent Actions:**
- Run: `npm audit --json > audit-report.json` and review
- Run: `pip-audit --output audit-report.json`
- Fix Critical/High findings: `npm audit fix` (verify no breaking changes)
- Add SRI to CDN scripts: [https://www.srihash.org/](https://www.srihash.org/)
- Add Dependabot config: `.github/dependabot.yml`

---

## 14. Error Handling & Logging

**References:** [OWASP Error Handling Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Error_Handling_Cheat_Sheet.html) · [OWASP Logging Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html) · CWE-209 · CWE-532 · OWASP A09:2021
**ASVS:** V7.1, V7.2, V7.4

> **Objective:** Internal errors are logged in full detail server-side; users receive generic error messages. No sensitive data appears in logs.

| ID | Severity | Check | Pass Criteria | Status |
| 14.1 | 🔴 CRITICAL | Error messages shown to users are generic — no Stack Traces, SQL errors, or file paths | User-facing error messages say only what is necessary; no technical details whatsoever | `[ ]` |
| 14.2 | 🟠 HIGH | Full error details (stack trace, cause) are logged server-side only | Catch blocks log full error to server log; return sanitized message to client | `[ ]` |
| 14.3 | 🔴 CRITICAL | Debug mode / development mode is OFF in production | `DEBUG=False`, `APP_ENV=production`, `RAILS_ENV=production`; verified in deployment config | `[ ]` |
| 14.4 | 🟠 HIGH | Security-relevant events are logged with sufficient detail | Log entries for: login success/failure, logout, password change, password reset, permission denied, account lockout | `[ ]` |
| 14.5 | 🔴 CRITICAL | Logs never contain passwords, tokens, session IDs, credit card numbers, or PII | Log scrubbing/masking in place; verified by inspecting sample log output | `[ ]` |
| 14.6 | 🟡 MEDIUM | Logs are protected from tampering (append-only, write-protected) | Log files written by a dedicated log user; no application-level delete permission on log files | `[ ]` |
| 14.7 | 🟡 MEDIUM | Alerting is configured for anomalous security event patterns | Alerts fire on: N failed logins, admin actions, unexpected 500 errors, unusual geographic logins | `[ ]` |
| 14.8 | 🟠 HIGH | Each log entry includes: timestamp (UTC), IP address, user ID, event type, result | Log format verified to include all required fields; no anonymous security events | `[ ]` |
| 14.9 | 🟡 MEDIUM | Log rotation is configured to prevent disk exhaustion | `logrotate` or equivalent configured; daily/size-based rotation with retention policy | `[ ]` |
| 14.10 | 🟡 MEDIUM | Log injection (CRLF injection into logs) is prevented | User-supplied strings are sanitized before being written to logs (strip `\r\n`) | `[ ]` |

**Agent Actions:**
- Add global error handler middleware that: (a) logs full error with stack trace, (b) returns generic 500 to client
- Search for `res.send(err)`, `res.json(error)`, `print(traceback)` returning raw errors to clients
- Verify `NODE_ENV=production` / `DEBUG=False` in production `.env`
- Implement log sanitization: strip CRLF from any user input written to logs

---

## 15. Authentication & Authorization

**References:** [OWASP Authentication Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html) · [OWASP Authorization Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html) · [OWASP Session Management Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html) · NIST SP 800-63B · CWE-287 · CWE-285 · CWE-862 · CWE-613
**ASVS:** V2.1, V2.2, V3.1, V3.2, V3.3, V4.1, V4.2

> **Objective:** Users can access only their own data and authorized functions. Sessions are properly managed and invalidated.

### 15.1 Session Management

| ID | Severity | Check | Pass Criteria | Status |
| 15.1.1 | 🟠 HIGH | Session tokens are cryptographically random and unpredictable | Session IDs have at least 128 bits of entropy; generated by CSPRNG | `[ ]` |
| 15.1.2 | 🟠 HIGH | Session token is regenerated after successful login (prevents Session Fixation) | `req.session.regenerate()` or equivalent called immediately after login success | `[ ]` |
| 15.1.3 | 🟠 HIGH | Sessions expire after a defined period of inactivity (Idle Timeout) | Sessions invalidated after 15–30 minutes of inactivity for sensitive apps | `[ ]` |
| 15.1.4 | 🟡 MEDIUM | Absolute session timeout exists regardless of activity | Maximum session lifetime of 8–24 hours enforced even for active sessions | `[ ]` |
| 15.1.5 | 🟠 HIGH | Logout invalidates the session server-side immediately | Server deletes or blacklists the session token; client-side cookie deletion alone is insufficient | `[ ]` |
| 15.1.6 | 🟠 HIGH | Session cookie attributes: `HttpOnly`, `Secure`, `SameSite` all set | `Set-Cookie: session=...; HttpOnly; Secure; SameSite=Strict` (or `Lax`) | `[ ]` |
| 15.1.7 | 🟡 MEDIUM | MFA / 2FA is supported for sensitive accounts | TOTP (Authenticator app) or SMS OTP available; enforced for admin accounts | `[ ]` |
| 15.1.8 | 🟠 HIGH | Password reset tokens expire (15–60 minutes) and are single-use | Token is deleted or marked used after first use; expiry checked server-side | `[ ]` |

### 15.2 Authorization & Access Control

| ID | Severity | Check | Pass Criteria | Status |
| 15.2.1 | 🔴 CRITICAL | Every endpoint verifies the current user's authorization before executing | No endpoint relies solely on being "logged in" — it also checks if the user owns/has access to the specific resource | `[ ]` |
| 15.2.2 | 🔴 CRITICAL | Insecure Direct Object Reference (IDOR) is prevented | Changing `/api/orders/123` to `/api/orders/124` does not return another user's data | `[ ]` |
| 15.2.3 | 🔴 CRITICAL | Authorization checks ownership, not just authentication | Code explicitly verifies `resource.user_id === currentUser.id` before returning/modifying | `[ ]` |
| 15.2.4 | 🟠 HIGH | Admin endpoints require explicit role check in addition to authentication | Middleware checks `user.role === 'admin'`; authentication alone does not grant admin access | `[ ]` |
| 15.2.5 | 🟠 HIGH | Principle of Least Privilege applied to all user roles | Each role has only the permissions needed; no role grants blanket access | `[ ]` |
| 15.2.6 | 🟠 HIGH | Authorization is re-checked on every request — not cached from login | No "pre-authorized" flag stored in session that bypasses per-request checks | `[ ]` |
| 15.2.7 | 🟡 MEDIUM | Horizontal privilege escalation is tested | User A cannot access User B's profile, orders, messages, or settings | `[ ]` |
| 15.2.8 | 🟡 MEDIUM | Vertical privilege escalation is tested | Regular user cannot perform admin-only actions by crafting requests | `[ ]` |

**Agent Actions:**
- Review every route/endpoint for: (a) authentication check, (b) ownership/authorization check
- Test IDOR manually: create two test accounts; attempt to access one's data with the other's token
- Add authorization middleware that verifies resource ownership before every data-returning endpoint
- Confirm logout deletes session server-side: check session store after logout

---

## 16. CSRF Protection

**References:** [OWASP CSRF Prevention Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html) · CWE-352
**ASVS:** V4.2, V13.2

> **Objective:** State-changing requests cannot be forged by malicious third-party websites.

| ID | Severity | Check | Pass Criteria | Status |
| 16.1 | 🟠 HIGH | CSRF tokens are required on all state-changing HTML forms (POST/PUT/DELETE) | Every form has a hidden `_csrf` token field; server validates it | `[ ]` |
| 16.2 | 🟠 HIGH | CSRF token is validated server-side on every state-changing request | Middleware rejects requests with missing or invalid CSRF token with 403 | `[ ]` |
| 16.3 | 🟠 HIGH | Session cookies use `SameSite=Strict` or `Lax` as defense-in-depth against CSRF | `SameSite` attribute set on all session cookies | `[ ]` |
| 16.4 | 🟡 MEDIUM | API endpoints using custom headers (e.g. `X-Requested-With`) are protected | API-only endpoints that rely on custom headers verify the header is present | `[ ]` |
| 16.5 | 🟡 MEDIUM | CSRF tokens are per-session or per-request (not per-user globally) | Token tied to session; rotation after use optional but preferred for sensitive actions | `[ ]` |
| 16.6 | 🟢 LOW | CSRF protection is documented and covered by integration tests | At least one test verifies that a request without a CSRF token is rejected | `[ ]` |

---

## 17. Cryptography

**References:** [OWASP Cryptographic Storage Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Cryptographic_Storage_Cheat_Sheet.html) · CWE-327 · CWE-330 · CWE-328 · NIST SP 800-57
**ASVS:** V6.1, V6.2, V6.3

> **Objective:** Only modern, vetted cryptographic algorithms are used. Weak or deprecated algorithms are completely absent.

| ID | Severity | Check | Pass Criteria | Status |
| 17.1 | 🔴 CRITICAL | Weak algorithms (MD5, SHA-1, DES, RC4, 3DES) are not used for security purposes | Grep finds no `md5`, `sha1`, `DES`, `RC4` in cryptographic contexts | `[ ]` |
| 17.2 | 🟠 HIGH | Cryptographically Secure Pseudo-Random Number Generator (CSPRNG) used for all security tokens | `crypto.randomBytes()` (Node), `secrets.token_bytes()` (Python), `SecureRandom` (Java) — not `Math.random()` | `[ ]` |
| 17.3 | 🟠 HIGH | Sensitive data at rest (PII, payment data, SSN) is encrypted with AES-256-GCM or AES-256-CBC | Encryption in place for sensitive fields; key stored separately from data | `[ ]` |
| 17.4 | 🟠 HIGH | Encryption keys are stored separately from encrypted data | Keys in environment variables, KMS, or HSM — not in the same database or file | `[ ]` |
| 17.5 | 🟡 MEDIUM | JWTs use strong algorithms — HS256 minimum, RS256/ES256 preferred | No `"alg": "none"` JWTs accepted; algorithm pinned server-side, not taken from token header | `[ ]` |
| 17.6 | 🟡 MEDIUM | JWT secrets are strong (256+ bits for HMAC; 2048-bit RSA or 256-bit EC for asymmetric) | Token secret/key meets length requirements and is stored securely | `[ ]` |
| 17.7 | 🟡 MEDIUM | Encrypted data includes authentication (AES-GCM or HMAC) to prevent tampering | Encryption is authenticated; padding oracle attacks not possible | `[ ]` |
| 17.8 | 🟢 LOW | Key rotation policy exists and is documented | Procedure for rotating encryption keys without data loss is defined | `[ ]` |

**Agent Actions:**
- Run: `grep -rn "Math.random\(\)" . | grep -v "test\|spec"` — replace with CSPRNG
- Run: `grep -rn "createHash\|md5\|sha1" .` — verify none used for security-critical purposes
- Verify JWT: `grep -rn "alg.*none\|algorithm.*none" .`
- Check JWT secret length in `.env.example`

---

## 18. File Upload Security

**References:** [OWASP File Upload Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html) · CWE-434 · CWE-22
**ASVS:** V12.1, V12.2, V12.3, V12.4, V12.5

> **Objective:** File uploads cannot be used to execute malicious code, perform path traversal, or exhaust server resources.

| ID | Severity | Check | Pass Criteria | Status |
| 18.1 | 🟠 HIGH | Maximum file size limit is configured and enforced server-side | Uploads above the limit are rejected with 413; limit is appropriate for use case | `[ ]` |
| 18.2 | 🟠 HIGH | Allowed file types are defined by an explicit allowlist | Server rejects any file type not in the allowed list; not just checking extension | `[ ]` |
| 18.3 | 🔴 CRITICAL | File type is verified by content (Magic Bytes / MIME detection), not extension alone | Library like `python-magic`, `file-type`, `mime`, `finfo` used to verify actual content type | `[ ]` |
| 18.4 | 🔴 CRITICAL | Uploaded files are renamed to random UUIDs before storage | Original filename is never used for storage; `uuid4()` or `crypto.randomUUID()` used | `[ ]` |
| 18.5 | 🔴 CRITICAL | Uploaded files cannot be executed as server-side scripts | Upload directory has script execution disabled at the server level | `[ ]` |
| 18.6 | 🟠 HIGH | Uploaded files are stored outside the web-accessible document root | Storage path is not publicly accessible via URL; access goes through a controlled download endpoint | `[ ]` |
| 18.7 | 🟡 MEDIUM | Uploaded files are scanned for malware if feasible | ClamAV or cloud-based malware scanning integrated into upload pipeline | `[ ]` |
| 18.8 | 🟡 MEDIUM | SVG uploads are sanitized or disallowed (SVG can contain XSS) | SVG files are either disallowed, or sanitized with SVG sanitizer before serving | `[ ]` |
| 18.9 | 🟡 MEDIUM | Image files are re-processed/re-encoded to strip EXIF and embedded payloads | PIL/Pillow re-save, ImageMagick convert, or equivalent strips metadata | `[ ]` |
| 18.10 | 🟡 MEDIUM | Download endpoint enforces authorization — users can only download their own files | File download endpoint checks that the requesting user owns the requested file | `[ ]` |

---

## 19. Security Testing in CI/CD

**References:** [OWASP DevSecOps Guideline](https://owasp.org/www-project-devsecops-guideline/) · [OWASP Testing Guide](https://owasp.org/www-project-web-security-testing-guide/)
**ASVS:** V14.2

> **Objective:** Security checks are automated and run on every code change, preventing vulnerabilities from reaching production.

| ID | Severity | Check | Pass Criteria | Status |
| 19.1 | 🟠 HIGH | SAST (Static Application Security Testing) is integrated in CI pipeline | Tool like Semgrep, Bandit, ESLint security plugin, or CodeQL runs on every PR | `[ ]` |
| 19.2 | 🟠 HIGH | DAST (Dynamic Application Security Testing) runs against staging environment | OWASP ZAP or Nuclei scans the staging URL on scheduled runs | `[ ]` |
| 19.3 | 🟠 HIGH | Secret scanning runs on every commit via pre-commit hook or CI step | `gitleaks` or `truffleHog` in CI; pre-commit hook for local development | `[ ]` |
| 19.4 | 🟠 HIGH | Dependency vulnerability scanning runs in CI | `npm audit`, `pip-audit`, `trivy`, or Snyk blocks merge on Critical/High findings | `[ ]` |
| 19.5 | 🟡 MEDIUM | Security tests are part of the test suite | At least basic security regression tests: CSRF, auth bypass, IDOR, input validation | `[ ]` |
| 19.6 | 🟡 MEDIUM | Docker images scanned for vulnerabilities if containerized | `trivy image` or `docker scout` runs in CI on built images | `[ ]` |
| 19.7 | 🟢 LOW | Security findings block merge — CI fails on new Critical/High issues | Pipeline is configured to fail (non-zero exit) on security findings above threshold | `[ ]` |

**Agent Actions:**
- Add `.github/workflows/security.yml` or equivalent CI config
- Add `gitleaks` as a pre-commit hook: `pre-commit install`
- Add Semgrep to CI: `semgrep --config=auto .`
- Add dependency audit to CI: `npm audit --audit-level=critical`

---

## 20. Infrastructure & Server Hardening

**References:** [CIS Benchmarks](https://www.cisecurity.org/cis-benchmarks/) · [Mozilla Web Security Guidelines](https://infosec.mozilla.org/guidelines/web_security) · CWE-250 · CWE-16
**ASVS:** V14.4

> **Objective:** The server environment itself is hardened beyond the application layer.

| ID | Severity | Check | Pass Criteria | Status |
| 20.1 | 🟠 HIGH | Application does not run as root in production | Process runs as a dedicated non-root service user with minimal permissions | `[ ]` |
| 20.2 | 🟠 HIGH | Unused ports and services are closed | `netstat -tlnp` or `ss -tlnp` shows only necessary ports open | `[ ]` |
| 20.3 | 🟡 MEDIUM | Server OS and software packages are up to date | Unattended security upgrades enabled; `apt list --upgradable` or `yum check-update` reviewed | `[ ]` |
| 20.4 | 🟡 MEDIUM | Firewall is configured — only required ports open to the internet | UFW / iptables / Security Group allows only 80, 443, and SSH from trusted IPs | `[ ]` |
| 20.5 | 🟡 MEDIUM | SSH root login is disabled | `/etc/ssh/sshd_config`: `PermitRootLogin no` | `[ ]` |
| 20.6 | 🟡 MEDIUM | SSH uses key-based authentication; password auth disabled | `PasswordAuthentication no` in `sshd_config` | `[ ]` |
| 20.7 | 🟡 MEDIUM | Admin/maintenance interfaces (phpMyAdmin, Adminer, Kibana) are not publicly exposed | Admin tools accessible only from VPN or specific IP; not on public internet | `[ ]` |
| 20.8 | 🟢 LOW | Application is containerized with minimal base image (if applicable) | Docker images use `alpine` or `distroless` base; not `latest` tag | `[ ]` |

---

## Progress Summary

```
Section                                  Completed / Total
1.  Secrets & Environment                    __ / 8
2.  HTTPS & TLS/SSL                          __ / 9
3.  Input Validation & Sanitization          __ / 10
4.  SQL Injection Prevention                 __ / 7
5.  Output Encoding & API Safety             __ / 8
6.  Rate Limiting & Brute-Force              __ / 9
7.  Password Policy                          __ / 8
8.  Password Storage                         __ / 10
9.  CAPTCHA & Bot Protection                 __ / 7
10. CORS Policy                              __ / 8
11. Security Headers                         __ / 13
12. Directory & File Access                  __ / 8
13. Dependency Management                    __ / 8
14. Error Handling & Logging                 __ / 10
15. Authentication & Authorization           __ / 16
16. CSRF Protection                          __ / 6
17. Cryptography                             __ / 8
18. File Upload Security                     __ / 10
19. Security Testing in CI/CD                __ / 7
20. Infrastructure & Server Hardening        __ / 8
TOTAL                                        __ / 178
```

---

## Severity Priority Matrix

Use this to prioritize which checks to fix first:

| Priority | Fix Timeline | Checks |
| **P0 — Fix Immediately** | Before next deployment | All 🔴 CRITICAL items |
| **P1 — Fix This Sprint** | Within 1 week | All 🟠 HIGH items |
| **P2 — Fix Next Sprint** | Within 2–4 weeks | All 🟡 MEDIUM items |
| **P3 — Scheduled Hardening** | Next quarter | All 🟢 LOW items |

**Critical Items Quick Reference:**

| ID | Check |
|----|-------|
| 1.1 | `.env` not in git |
| 1.3 | No hardcoded secrets |
| 1.5 | Git history scanned |
| 3.5 | No raw HTML output of user input |
| 4.1 | Parameterized queries everywhere |
| 4.2 | No string-concatenated SQL |
| 8.1 | Passwords not stored in plain text |
| 8.2 | Argon2id / bcrypt only for passwords |
| 8.3 | No MD5/SHA-1 for passwords |
| 8.7 | Passwords never logged |
| 8.8 | Passwords never in API responses |
| 9.5 | CAPTCHA verified server-side |
| 10.1 | No `*` CORS on authenticated APIs |
| 12.2 | `.env` not accessible via URL |
| 12.3 | `.git` not accessible via URL |
| 12.6 | Uploads not executable |
| 14.1 | No stack traces to users |
| 14.3 | Debug mode OFF in production |
| 15.2.1 | Every endpoint checks authorization |
| 15.2.2 | IDOR prevention verified |
| 15.2.3 | Ownership check on every resource |
| 17.1 | No MD5/SHA-1/DES in use |
| 18.3 | File type by content (Magic Bytes) |
| 18.4 | Uploaded files renamed to UUID |
| 18.5 | Uploads not executable |

---

## 21. Execution Report

### Foundation increment — 2026-10-07

Scope: initial localhost-only, read-only Console. This is a focused implementation
review, not completion of the 178-check production audit. Untested deployment,
authentication, database, upload, and administration controls remain unchecked.

| Check | Status | Inspected evidence |
|---|---|---|
| 1.2 Environment example | `[x]` | Root `.env.example` contains public connection settings and no credentials. |
| 1.3 Hardcoded secrets | `[x]` | Source search found only a synthetic unsafe-URL test; no ArcGIS credentials are present. |
| 1.4 Sensitive file exclusions | `[x]` | Root `.gitignore` excludes environment, key, certificate, and sensitive configuration files. |
| 1.7 Secret-safe logs | `[x]` | No credentials are loaded; external exception details and ArcGIS response messages are not logged or returned. |
| 5.1 / 5.2 Response fields | `[x]` | Explicit Pydantic response models return observed health evidence, without raw ArcGIS bodies. |
| 5.5 HTML encoding | `[x]` | React text rendering; no raw HTML insertion found in source. |
| 5.6 Response content type | `[x]` | FastAPI JSON endpoints; API integration test confirms successful JSON responses. |
| 13.1 Dependency pinning | `[x]` | Exact frontend dependencies plus npm lock; backend pinned project dependencies and development lock. |
| 13.2 Dependency audits | `[x]` | npm audit: zero vulnerabilities. pip-audit: no known vulnerabilities after upgrading workspace pip to 26.2.1. |
| 14.1 User-facing errors | `[x]` | API and probe errors are sanitized; tests verify raw external details are absent. |
| 14.5 Sensitive log content | `[x]` | No secret-bearing requests; exception logger records only the exception class. |

Additional verified controls: verified TLS for outbound requests, no redirect
following, an HTTPS-only backend Portal base URL, fixed probe paths, connection
limits of two, eight-second timeouts, coalesced 30-second caching, loopback server
bindings, host validation, no wildcard CORS middleware, no Portal write routes,
and no API documentation endpoint exposed by the application.

Files added or changed: project guidance and entry instructions; backend core
configuration, external Portal client, health domain/models, API routes, and app
factory; feature-based React pages, components, hooks, API types, layout and
styles; environment/dependency files; Windows startup/check scripts; focused
backend tests; README, PRODUCT.md, and implementation status documentation.

Verification: 31 backend tests passed; backend lint and formatting passed;
frontend lint, TypeScript and production build passed; formatter passed; real
Portal Health and Sharing API probes returned HTTP 200 with expected JSON.
Manual retries bypass the normal cache only after a five-second minimum interval;
concurrent requests share one probe cycle. Malformed Sharing API field values
remain Unknown. The browser refresh action and contained mobile table scrolling
were verified against the running local application.

Pending before shared/production use: Console sign-in and authorization,
production HTTPS/headers, authenticated ArcGIS monitoring, durable audit/history,
database and workers, and deployment-specific checks. No full production
security approval is claimed. At this foundation review the workspace had no Git
repository. A local checkpoint has since been created; a dedicated Git-history
secret scanner has not been run.

Environment keys added (all documented in `.env.example`): `CONSOLE_PORTAL_URL`,
`CONSOLE_EXPECTED_ARCGIS_VERSION`, `CONSOLE_TARGET_OS`,
`CONSOLE_PROBE_TIMEOUT_SECONDS`, `CONSOLE_HEALTH_CACHE_SECONDS`,
`CONSOLE_SLOW_THRESHOLD_MS`, and `CONSOLE_CA_BUNDLE`.

### Content, dependencies, and access increment — 2026-10-07

Scope: focused review of the next localhost-only read-only increment. This does
not complete the production audit or approve shared deployment.

| Check | Status | Inspected evidence |
|---|---|---|
| 1.2 / 1.3 Environment and source secrets | `[x]` | `.env.example` adds an empty optional Portal token; tests use synthetic tokens only. |
| 1.7 / 14.5 Secret and subject logging | `[x]` | `SecretStr` configuration; token only in the Esri authorization header; startup disables Uvicorn access logs so username queries are not logged. |
| 3.1 / 3.2 / 3.8 Input validation | `[x]` | API validates 32-hex item IDs, input lengths, search range, sharing enum, and inspection depth. Invalid requests perform no external calls. |
| 5.1 / 5.2 Safe responses | `[x]` | Allowlisted DTOs; no raw item data, description HTML, credentials, URL query/fragment, or ArcGIS error messages returned. |
| 5.5 HTML encoding | `[x]` | React text rendering and safe HTTP(S) link construction; unsafe schemes and embedded userinfo rejected. |
| 5.7 Visibility scope | `[x]` | Counts and metadata reflect the configured Portal identity. Zero anonymous results do not claim an empty organization. |
| 14.1 Error interpretation | `[x]` | HTTP-200 ArcGIS error bodies, malformed pagination, response-size limits, timeouts, and connection errors remain failures or partial evidence. |

Verified controls: fixed HTTPS Portal origin, verified TLS, redirects disabled,
four concurrent content requests, two concurrent graph inspections, 20-second
graph budget including queue time, depth/node/edge bounds, and 2 MB response
limit. External references are never contacted and never receive the token.
All new Console routes are GET-only. Public health requests do not receive the
optional token. Responses retain no-store headers and safe exception handling.

Files added or changed: content models/extractor/service, Sharing client,
dependency and access services, API routes, app configuration/lifespan, typed
frontend data clients, feature pages/components/styles, startup helpers,
synthetic test fixture, regression tests, environment example, README, PRODUCT,
implementation status, and design documentation.

Verification: 64 backend tests passed; backend lint and formatting, frontend lint,
formatter, TypeScript and production build passed. Real anonymous search returned
zero visible indexed items. Synthetic UI inspection verified desktop/mobile
evidence and public/named-user distinctions. Dependency versions are unchanged
from the preceding clean audits.

Pending: Console authentication/authorization before any shared use; token
acquisition/renewal, actual user sessions and group checks, service authorization,
durable audit storage, production deployment controls, and a dedicated history
secret scan. Usernames remain in local browser navigation URLs; do not share an
investigation URL containing a real subject unnecessarily. No effective user
access or full production security approval is claimed.

### Portal sign-in and local sessions increment — 2026-10-07

Scope: focused review of built-in Portal sign-in on a trusted localhost Console.
This does not complete the production audit or approve shared deployment.

| Check | Status | Inspected evidence |
|---|---|---|
| 1 / 8 / 14 Secrets and logging | `[x]` | Passwords exchanged once and never retained; SecretStr tokens in a backend-only map; safe identity DTOs and generic failures; synthetic log tests exclude credentials, subjects, and cookie values. |
| 3 Input validation | `[x]` | Stream-bounded 8 KiB JSON, username/password limits, strict fields, no validation-value echo, no automatic credential retry. |
| 6 Attempt limits | `[x]` | Five failures per 15 minutes per local client; reservations before exchange, Retry-After, concurrent sign-in guard, and controlled-clock regression. |
| 10 / 16 Origin and CSRF | `[x]` | Exact validated loopback CONSOLE_ORIGIN; custom status-read header, Fetch Metadata checks, per-session CSRF, no wildcard CORS. |
| 15 Identity and lifecycle | `[x]` | Community Self verifies actual enabled identity; opaque rotated cookie, hashed store key, 15-minute idle/one-hour absolute cap, earlier token expiry and restart invalidation. |
| 15 Read isolation | `[x]` | Session-scoped clients; invalid/expired cookies cannot fall back to CONSOLE_PORTAL_TOKEN; late responses withheld; session context in query keys and transition cache removal. |

Verification: backend lint/format and 101 tests passed; frontend lint/format,
type checking and build passed, plus two frontend cache regressions. Synthetic
browser evidence confirms invalid sign-in, reload, account switching, sign-out,
and expired-session/anonymous recovery. Same-context polled expiry cancels/removes
all four private query families; its regression uses the real query client.
The real configured sign-in
screen was inspected without submitting credentials. No successful live login
is claimed. Existing tests and dependency versions are unchanged.

Boundaries: sessions are per-process/in-memory (16 signed-in and 256 other
contexts). The proxy shares one local attempt budget. HTTP loopback cookies omit
Secure and host cookies cross ports; HTTPS origins set Secure. Console logout
destroys its copy but does not promise Portal-wide revocation. Any Portal role
may use these read-only views; no administration writes or role-based Console
permissions exist yet. SSO/MFA, shared deployment/HTTPS, durable audit/history,
user/group evidence, and a dedicated Git-history secret scan remain pending.
Environment change: CONSOLE_ORIGIN added to .env.example; CONSOLE_PORTAL_TOKEN
restricted to CLI reads. Public health never uses account credentials.

### Users, groups, and roles increment — 2026-10-07

Scope: focused review of authenticated read-only directory evidence on the trusted
localhost Console. No blanket production approval or successful live login is claimed.

| Check | Status | Inspected evidence |
|---|---|---|
| 3 Input validation | `[x]` | Literal search length, start/num bounds, validated encoded usernames and hex group IDs; safe 422 without value echo or upstream requests. |
| 5 Safe responses and visibility | `[x]` | Allowlisted user/group/member/role DTOs; omitted facts remain unknown; malformed required fields/counts fail closed; search follows operator visibility. |
| 14 Subject and secret logging | `[x]` | Outbound HTTP informational URLs suppressed; access logging disabled; regression checks exclude query subjects and synthetic tokens. |
| 15 Authenticated read isolation | `[x]` | All six routes require a verified session; no CLI-token fallback, shared request gate, separate-session tests, and late logout responses withheld. |
| 15 Browser cache lifecycle | `[x]` | All ten Portal query families cancel/remove on expiry or identity changes; anonymous state clears six directory families even with an unchanged context. |

Controls retained: fixed HTTPS destination, verified TLS, no redirects/retries,
header-only backend token, 2 MiB response ceiling, no-store responses, and origin
checks. Directory routes cannot mutate Portal. Unknown membership attribution,
role privilege omissions, and member-list denials never become access grants.

Verification: backend lint/format and 228 tests passed; frontend lint/format,
TypeScript/build and three cache regressions passed. Synthetic browser checks
covered owner/reader isolation, privacy/permission limits, exact lookup, pages,
unknown/empty/failure evidence, logout, and expired directory recovery. Live
authenticated reads remain unverified. No dependencies or environment keys added.
New production code is in the directory domain/client/API and frontend directory
features, with small shared transport/session seams; fixtures and focused tests
exercise the boundaries. See docs/directory-increment.md for detailed bounds.

Pending: membership-aware investigation joins, service authorization, durable
audit/history, Console administration permissions, production deployment checks,
and a dedicated Git-history secret scan. Usernames/search terms remain in local
browser URLs. This focused report does not mark unrelated audit rows passed.

### Membership-aware access increment — 2026-10-08

Scope: authenticated read-only sharing prerequisites on the trusted localhost
Console. No effective-access test, live Portal validation, or production approval.

| Check | Status | Inspected evidence |
|---|---|---|
| 3 Validated subjects and targets | `[x]` | Username normalization precedes graph reads; invalid input gets a safe 422 without upstream requests. Item-group paths use validated hex IDs. |
| 5 Safe facts and attribution | `[x]` | Allowlisted subject/group summaries exclude tokens, emails, full profiles, and privileges. Item-group buckets classify the operator; subject membership comes from the validated profile. Conflicts and absent matches stay unknown. |
| 14 Safe failures and logging | `[x]` | Ordinary Portal failures preserve partial graph facts without raw external errors. Existing request-log suppression retained; redaction sentinel tests cover the response. |
| 15 Session isolation and cancellation | `[x]` | Only verified-session composition adds evidence. Token rejection outranks sibling failures; sign-out/expiry withholds late and timed-out responses. Cancellation leaves no orphan reads. |
| Resource bounds | `[x]` | Existing four-request gate and 2 MiB responses retained; first 100 profile memberships, 100 unique item groups, 25 graph nodes; evidence budget 15 seconds including queue time. |

Verification: root reran backend lint/format and 324 tests (228 existing unchanged,
96 new access cases); frontend lint/format, TypeScript/build, and three cache tests
passed. Six synthetic browser captures cover positive group/org facts, disabled
accounts, unavailable profiles, anonymous recovery, and desktop/mobile/643px layout.
No dependencies, environment keys, or Portal write routes added. Changed production
files are access service/evidence/client, allowlisted content contracts, shared
session composition/late-check seam, and small access UI components; fixtures and
tests verify the actual production join.

Independent fresh finish review returned Ship for the bounded source and synthetic
captures, with no material fixes. Design comparison and local checkpoint are recorded
in the increment documentation.

Pending: real private
Portal examples, service/session authorization, durable audit/history, Console
administration permissions, shared deployment, and a dedicated history secret scan.
Usernames remain in browser URLs. Unrelated production audit rows remain unchecked.

### Durable operations and public collectors increment — 2026-10-08

Scope: trusted localhost Console records/jobs, not production or Portal-write approval.

| Check | Status | Inspected evidence |
|---|---|---|
| 1 Secret configuration and record minimization | `[x]` | Database URL uses SecretStr, sanitized validation/logging; safe templates/fixed messages and allowlisted IDs/results exclude tokens, raw subjects/search/parameters/bodies. Ignored runtime stores/test credentials are not staged. |
| 3 Validated local mutations | `[x]` | Strict job kind, schedule interval/enabled schemas, bounded paging/hex IDs, capped JSON and safe non-echoing validation errors. |
| 4 Parameterized storage and runtime privilege separation | `[x]` | SQLAlchemy expressions bind values; versioned migrations; actual local PostgreSQL runtime lacks schema CREATE but runs CRUD/collection. Production grants/TLS remain external setup. |
| 5 Safe response and history ownership | `[x]` | Exact verified actor plus canonical Portal predicates on all lists/details/actions; foreign IDs give safe 404; unavailable storage is not empty/zero evidence. |
| 14 Accurate recorded failures | `[x]` | HTTP-200 ArcGIS errors, received headers on stalled/oversized bodies, fixed classifications/recovery; trace steps stored before/after actual requests; source/error sentinels remain excluded. |
| 15 Session lifetime and private caches | `[x]` | Private response confirmed after final trace write; real PostgreSQL sign-out race regression. Five operation query families cleared on expiry/account changes; polling does not extend inactivity. |
| 16 CSRF/origin and account switch | `[x]` | Every job/schedule mutation verifies session, Origin and CSRF; browser actions reject a changed initiating context before writing. |
| Resource and recovery bounds | `[x]` | Admission gate serializes caps; Portal-specific worker claims, leases/CAS, bounded timeouts/retries/results; cancelled expired work does not replay; real late-snapshot PostgreSQL regression. |

Root final checks: 387 backend tests passed, eight opt-in PostgreSQL skips;
84-file formatting and lint passed. Separate eight actual PostgreSQL tests passed
under owned loopback fixtures, including revoked runtime DDL. Ten frontend tests,
lint/format/type/build and both dependency audits passed. Integrated synthetic UI
checks and ten valid captures cover history, jobs/schedules, cancellation/retry,
restart, account isolation, and actual storage schema failure. Fresh UI finish
verdict Ship; independent code review scored its two corrections Resolved.

Added environment keys: CONSOLE_DATABASE_URL, CONSOLE_DATABASE_MIGRATE_ON_START,
CONSOLE_WORKER_ENABLED, CONSOLE_TRACE_RETENTION_DAYS, with safe .env.example values.
Exact reproducible dependencies add SQLAlchemy, asyncpg, aiosqlite, Alembic, and
APScheduler. See docs/operations-increment.md for setup and bounds.

Pending: live private reads/credentials, production database/TLS/backup grants,
shared-session deployment, Console administration authorization, authenticated
collectors, Portal writes, and dedicated Git-history secret scanning. This report
does not mark unrelated production audit rows passed. No host settings, real
Portal mutations, deployment, reset credits or paid API usage were used.

### Inventory target primitive — partial step 5, 2026-10-08

Scope: unconnected backend URL trust primitive; no inventory outbound request or
browser/configuration integration exists yet. This does not approve operational SSRF
defenses, DNS behavior or production network trust.

| Check | Status | Inspected evidence |
|---|---|---|
| 3 Input and path validation for this primitive | `[x]` | Strict HTTPS authority, port and ASCII configured base path; rejects user info, control characters, delimiters, percent escapes, dot segments and oversized input. Safe errors omit supplied configuration. Endpoint segments are separately validated and encoded. |
| Discovery matching for this primitive | `[x]` | Exact canonical origin/port/base equality; host suffix, path prefix/case, alternate port, traversal and credential URL tests reject new destinations. No resolver or HTTP client is invoked. |

Verification: 52 new cases within the full backend gate, **439 passed, eight opt-in
PostgreSQL skips**, Ruff lint and 87-file formatting clean. No dependencies or
environment keys added. TLS verification, redirects, response bounds, secrets,
session lifetime and real client composition remain required when wiring inventory.

### Connected Enterprise inventory — step 5 checkpoint 44bf10b, 2026-10-08

Scope: bounded local authenticated inventory, private snapshots, actual traces and
separate backend collectors; supersedes the earlier unconnected-primitive scope.

| Check | Status | Inspected evidence |
|---|---|---|
| 1, 2, 3, 5 Configured outbound trust and privacy | `[x]` for this slice | Exact configured public/admin registration matching precedes Server-token exchange; verified TLS/no redirects, fixed endpoint segments, 12-second gate/body limit and 2 MiB cap. No discovery expands trust. Projected DTOs and fixed errors; shared HTTP cookie forwarding removed. |
| 14, 15 Identity lifetime and records | `[x]` for this slice | Real session confirmation around transport and storage; actual safe request traces; private case-sensitive Portal/actor snapshots, transactional caps, read cutoffs and idle pruning. Separate expiring backend identity verified each run; browser tokens never retained by collectors. |
| 19 Regression proof | `[x]` for this slice | Full618-test gate, later52 focused folder-count cases and10 actual owned PostgreSQL17.11 tests with schema CREATE revoked; frontend10 tests/lint/types/build and fixture account/restart/expiry/collector evidence. Independent bounded source/UI reviews recorded in inventory-review.md. |

No production TLS/backup/shared-session approval; no credentials, live mutations,
deployment, host changes or dedicated history secret-scan proof. Inventory limits and
unsupported sources remain explicit. Template audit rows remain unverified.

### Monitoring readers — partial step 6, 2026-10-08

Scope: private backend log/usage readers and configured current-registration resolution,
not HTTP routes/UI, live tail, persistence, collectors or external agents.

| Check | Status | Inspected evidence |
|---|---|---|
| 1, 3, 5, 14 Private input/output | `[x]` for reader slice | Typed bounded time/filter/reference contracts; fixed diagnostic patterns and opaque private aliases; no raw messages, subjects, report metadata/names/paths in DTOs or actual endpoint trace templates. Counts finite/integral; huge integers bounded before conversion; null samples never zero. |
| 2, 15 Outbound/session boundary | `[x]` for reader slice | Reuses verified InventoryClient/SessionStore; empty Portal federated aggregation, exact configured registration before exchange, distinct Server token; rejected/missing/duplicate/oversized registration and sign-out prohibit downstream contact. |
| 19 Correctness/security regressions | `[x]` for reader slice | Full718 passed/10 optional PostgreSQL skips, Ruff/122-file format;99 new reader/source cases replace only remote HTTP. Independent review fixes for large integers, page multiplicity/uncertain overlap, native component semantics, large-definition retention, Unicode and ambiguous registrations. |

The reader checkpoint above is historical. The following connected increment
supersedes its missing routes/UI/transport statements; collectors/rollups remain open.

### Connected monitoring and read-only agent — partial step 6, 2026-10-08

| Check | Status | Inspected evidence |
|---|---|---|
| 3, 5, 14 Input/output privacy | `[x]` for this increment | Safe bounded request contracts/422 projection; projected DTOs/private aliases; 2MiB collection and 1MiB raw agent limits; strict duplicate-key/body/content handling; exact int64 text; no source path, raw message, SQL or native error output. |
| 2, 15 Privileged source authorization | `[x]` for this increment | Exact configured Portal and case-sensitive account grants precede database/agent configuration and credentials/contact. Verified TLS/fixed targets/no redirects; fresh session confirmation before/after reads. Source visibility and native units remain explicit. |
| 6, 15, 16 Tail lifecycle | `[x]` for this increment | Live cookie and exact Origin before accept; eight global/two actor slots; bounded input/frame/time/queue; stop/disconnect/expiry cancels and releases; watchers do not extend idle sessions; browser4401 purges cached private results. |
| 12 Local native file boundary | `[!]` fixed for this increment | Synthetic review found mapped-drive/descendant locality gap. Disk sources now require volume roots, fresh DRIVE_FIXED/direct hard-disk mappings before every disk I/O. IIS checks locality before pinned reparse-rejecting handle traversal. Rejected sources prove zero file/disk I/O in injected Win32 tests. Native deployment checks remain pending. |
| 4, 15 Database read boundary | `[x]` for this increment | PostgreSQL fresh verified-TLS connection, fixed aggregate SQL/read-only transaction/query deadline/cleanup; native SQL Server/Oracle query protocols tested but default transports still unfinished at this checkpoint. |
| 13, 19 Increment regression proof | `[x]` for this increment | Root full1,034passed/13skipped, Ruff/162-file format; frontend16 tests/lint/format/types/build; both audits0knownvulnerabilities; actual synthetic browser account/expiry/tail/storage/source workflows. Independent bounded review evidence in monitoring-review.md. |

No full178-check template audit, dedicated history secret scan, production TLS,
native Windows handles/ACLs, live database/Portal, shared deployment or whole-product
approval is claimed. Monitoring collectors, long-term rollups and further sources
remain implementation work, separate from missing real-environment setup.

### Fixed monitoring collection extension — 2026-10-08

| Check | Status | Inspected evidence |
|---|---|---|
| 2, 6, 15 Backend identity and lifecycle | `[x]` for this extension | Shared exact Portal/case-sensitive owner admission, separate expiring backend credential, fresh community/self verification every run; queued expiry/changed identity stop before native contact. Actual logout/restart/pause/resume/coalescing and competing-worker cases use migrated temporary storage. |
| 3, 5, 14 Input/output and retained coverage | `[x]` for this extension | Backend-only typed selections, one per kind/source, eight maximum; existing report opaque references, fixed WARNING/SEVERE windows; no arbitrary URLs/SQL/browser tokens. Actual retention omissions propagate incomplete saved coverage into job results; prior sources remain private on later timeout. |
| 19 Regression and review | `[x]` for this extension | Root monitoring152 passed and shared inventory228 passed; Ruff/172-file format, frontend16 tests/lint/format/types/build; actual synthetic two-source run and paused schedule. Independent backend scheduler review and bounded UI review cleared material findings. |

No native Oracle/SQL Server safety, rollup integration, live credentials or
whole-product audit is established by this extension. Those remain separate work.

### Native history and metric collection extension — 2026-10-09

Scope: the verified local native service history and fixed database/host metric
collector increment, following the committed optional Oracle transport `9768beb`.
Console/IIS integration into Logs Center is separate draft work. Earlier reports
above describe their dated checkpoints; this report supersedes their statements
that metric schedules and native service rollups are unimplemented.

| Check | Status | Inspected evidence |
|---|---|---|
| 3, 5, 14 History input/output and coverage | `[x]` for this extension | Strict source/report/resource/metric and aware aligned UTC windows of at most 4096 buckets; safe private references and DTOs. Raw 14-day/materialized 365-day cutoffs and finite row/work caps are explicit. Null differs from zero; disjoint native intervals, matching request-count weights and exact previous-bucket reconstruction prevent fabricated coverage, stale replacement and guessed expired siblings. Latest capture time is separate from the requested window. |
| 2, 15 Current visibility and private namespaces | `[x]` for this extension | Every history read verifies a fresh unfiltered native report with the current session before retained lookup. Exact configured registration precedes native Server contact. Private Portal/case-sensitive actor/source/report/series namespaces include an excluded backend-only configured-source fingerprint; alias remaps cannot expose old-target history. Lease confirmation and cache-family cleanup withhold expired/signed-out results. |
| 3, 5, 14 Native metric retention | `[x]` for this extension | Fixed maximum-eight database/host selections reuse actual interactive runtimes; no caller SQL, destination or credentials. Safe projected snapshots retain exact int64 text, native zeros/nulls and explicit age omissions; 2 MiB/14-day and 80-account-kind/1000-Portal-kind bounds. Physical source fingerprints exclude secrets/public responses and are rechecked before commit/retained response. |
| 6, 15 Collector identity and lease fencing | `[x]` for this extension | Separate expiring backend identity and exact Portal/account/source grants checked before configuration/contact and commit. Held-read expiry, token rotation, selection/grant/source remaps and cancellation are covered. Snapshot transactions lock the current running job before metric admission and validate exact unexpired lease ownership; recovered workers cannot commit old-attempt evidence. |
| 19 Regression and independent review | `[x]` for this extension | Final history 71-case gate and independent 71-case rerun; metric 30-case gate and independent source/lease review. Combined backend 1,294 passed/13 environment skips/one existing TestClient warning in 151.63 seconds, Ruff/187-file formatting. Frontend 19 tests/lint/format/types/build, with a further format/build check after narrow label changes. Actual synthetic history, saved exact counters, two-source job and paused schedule; fresh bounded UI review cleared source/captures. |

The optional Oracle transport has a fixed query/IPC boundary, separate required
trusted server-subject configuration and bounded owned-process cleanup. Earlier
synthetic Oracle tests and review establish those local boundaries, not native
Oracle TLS, NUMBER/time compatibility or deployment grants. Its driver/overlay
is uninstalled and unaudited; SQL Server's native transport remains unfinished.
The latest clean dependency audits belong to `09e7b95` and were not repeated for
the uninstalled optional overlay.

The new history table has a focusable contained mobile scroll region; horizontal
keyboard movement was not established by the immediate ArrowRight measurement.
No full 178-check template audit, dedicated Git-history secret scan, live database,
Portal mutation, native Windows deployment, shared-use TLS/backup approval or
whole-roadmap final verification is claimed. Those remain separate requirements.

### Optional Oracle dependency/composition follow-up — 2026-10-09

Scoped checks 3/5/13/15/19: `[x]` for inspected source and metadata only. The exact
Windows CPython3.14 overlay pins five official wheel hashes; root independently
verified hashes and dependency closure against PyPI/wheel metadata. Driver
detection accepts only26.0.0. Current exact Portal/account grants precede private
configuration and worker contact. Catalog/read refusal now agree for absent
drivers, invalid usernames/service descriptors and required server subjects;
31 composition cases intercept every worker start and inspect safe public DTOs.
Root and independent updated oracle-setup gates passed175cases with Ruff and
nine-file format clear. No installation, optional-overlay vulnerability audit,
native Oracle connection or whole-product security approval is claimed.

### Console/IIS Logs Center extension — 2026-10-09

| Check | Status | Inspected evidence |
|---|---|---|
| 2, 15 Private source admission | `[x]` for this extension | Console rows use exact Portal/case-sensitive actor scope. IIS catalog/read/retained results require current host grants before private configuration or native contact. Opaque source selectors bind the granted host reference and canonical destination; queued remaps and revoked grants/sign-out withhold responses and roll back newly inserted saved collections. |
| 3, 5, 14 Projection and coverage | `[x]` for this extension | Console selects minimal fields and emits fixed safe wording, at most newest200 candidates. IIS projects already validated agent records with a600-record work bound and always limited snapshot coverage. Raw messages, filenames/URLs, actors/subjects and native errors are withheld; exact zero/null elapsed values remain distinct. Source-specific unsupported filters fail before agent contact. |
| 6, 15 Lifecycle | `[x]` for this extension | Lease/source confirmation surrounds transaction admission, native reads, saved collection insertion and retained response. Console/IIS are excluded from the remote polling-tail allowlist. Their unattended log plans remain unimplemented; existing host metric schedules retain separate snapshots. |
| 19 Regression and review | `[x]` for this extension | Root37Console/39IIS/34integration cases and independent reruns; independent backend/API and fresh bounded UI reviews clear. Combined backend1418passed/13skipped/one known TestClientwarning164.99s, Ruff194-file format. Frontend19tests/lint/format and post-label TypeScript/build clear. Actual synthetic desktop/mobile source/filter/trace/saved-warning checks, contained keyboard-scroll proof. |

This gate precedes the new performance draft. It does not establish native Windows
deployment, live Portal/database connections, optional Oracle dependency audit,
shared-use security or the whole178-check template. Earlier dated reports retain
their own narrower scope; whole-roadmap verification remains owed.

### Private Console performance diagnosis — 2026-10-09

| Check | Status | Inspected evidence |
|---|---|---|
| 3, 4, 15 Input and private storage | `[x]` for this extension | Session resolution precedes strict lowercase32hex identifiers. Actual owned lookup uses exact canonical Portal/case-sensitive account before related reads; malformed/foreign/expired traces share private404. Parameterized consistent snapshot reads enforce500steps/200prior candidates and configured completion-time retention before pruning. |
| 5, 14 Safe evidence | `[x]` for this extension | Fixed allowlisted labels/findings exclude summaries, raw messages, actors, targets, URLs and configuration. Exact decimal-string milliseconds preserve zero/null/int64; incomplete steps and inconsistent timing withhold gap claims. Baseline is at most50 distinct strictly earlier same-operation records; no invented phases or cross-source causality. |
| 6, 15 Session lifecycle | `[x]` for this extension | Confirmation surrounds lookup/related reads/projection/commit/return; real sign-out/idle expiry withhold responses. No upstream contact, new audit trace or idle refresh. Frontend performance queries are scoped, cancelled and purged on anonymous/account/expiry transitions; no-store responses. |
| 19 Regression and review | `[x]` for this extension | Root42focused cases and independent rerun, full1460passed/13skipped/one known TestClientwarning168.11s, Ruff202-file format. Frontend19tests/lint/format/types/build and actual synthetic success/failure desktop/mobile flows; fresh bounded source/capture UI review clear. |

This combined gate predates the separate SQL Server transport draft. No live/native
connection, deployment, new external Claude execution, optional dependency audit
or whole178-check security approval is established. Whole-roadmap verification
remains owed. At320px UI no-overflow remains unverified.

### Optional SQL Server and shared native startup correction — 2026-10-09

Scoped checks3/5/13/14/15/19: `[x]` for inspected local source/metadata only.
The worker admits fixed SQL auth/TLS/expected-host options and two fixed SELECT
plans once each. Native import, ODBC18 enumeration and blocking calls occur only
inside an owned child, pooling disabled before enumeration. SQL access mode is
documented as a hint; least-privilege monitoring grants remain required. Bounded
framing and exact typed scalar/UTC conversion reject malformed/native raw text;
the SQL query selects datetimeoffset(6), with submicrosecond/offset mismatches
rejected instead of silently truncated. Grant/case/Portal checks precede private
configuration/contact; catalog/read failure precedence agrees.

The shared startup owner corrects an actual asyncio Windows creation cleanup
gap for both SQL Server and Oracle. Caller deadlines/cancellation never await
unbounded creation cleanup; pending starts remain strongly owned/quarantined
with credentials withheld. Late children are killed before bounded held-cancel
reap; unconfirmed known handles remain retained and new starts are refused.
Synchronous OS launch and backend/OS crashes are explicit guarantee exclusions.
Actual synthetic Windows pipe-gate regressions verify these states and late exit;
Oracle readiness now requires boolean True before any credentials are sent.

SQL setup183passed, independent SQL gate152passed plus composition source review;
root and independent Oracle setup178passed. Ruff/format clear. Root independently
verified the official pyodbc5.3.0 CPython3.14 Windows x64 wheel SHA256, ABI and
METADATA (no Python runtime dependencies). No optional install/audit, host ODBC
installation, native TLS/query/Portal contact, new external Claude payload or
whole178-check product security approval occurred. The earlier1460full gate
predates this separate correction; whole-roadmap verification remains owed.

### 2026-10-09 — Fixed Portal performance probe foundation

Two signed-in fixed routes reuse the configured HTTPS client, shared admission,
backend credential headers, no redirects and2MiB response bound. Submitted URL,
token or query overrides are ignored. Current-session confirmation and existing
private durable trace completion withhold late results. Shape validation occurs
inside the recorded request, so failed safe DTOs agree with failed request steps.
An admission timeout is logicalTIMEOUT, with no fabricated transport-failure
claim. Actual attempted network failures retain their existing classification.

Native callback information is never inspected/retained; allowlisted events,
bounded64event/16cycle observations and exact native durations/UTC project only
safe metadata. Dedicated localhost test trust uses a public PSF fixture key;
host trust is unchanged. Actual TLS/name/default-CA refusal, no-follow redirects,
streaming response bounds and reuse were observed. Production httpcore1.0.9 is
directly pinned to the already-installed/dev-locked vocabulary; no new dependency.

22domain + independent22,207focused probes/existing reads,5ownedHTTPS + independent5,
85connected cases (18new) passed; Ruff/format clear. Independent review cleared
the two corrected findings. Native phase payload persistence and UI remain pending
at this foundation;1460full gate predates it, full final verification remains owed.
No live contact, deployment, new Claude egress or complete178-check audit occurred.

### 2026-10-09 — Retained fixed probe evidence and manual controls

Scoped checks3/4/5/6/14/15/19: source and focused local proof passed.
Migration0006 adds one immutable typed32768UTF8-byte payload per private trace.
Exact actor/operation and retention checks precede the bounded SQL payload lookup;
strict allowlisted JSON rejects duplicate/nonfinite/oversized/malformed fields.
Trace pruning cascades rows. Actual sign-out/expiry/storage failures withhold late
responses. A reproduced ASGI cancellation cleanup leak was corrected only within
PerformanceService using the existing bounded shielded helper; cancelled write/read
tests show zero checked-out connections. Root103 and independent103storage/API
cases,207probe regressions and migration preservation proof passed.

The owned HTTPS fixture110case gate proves actual native callbacks/reuse, finite
requests and stream cleanup, private result reopening, TLS refusal before receiving
synthetic credentials and safe projection. Trust is confined to the dedicated test
client. Frontend22tests and final143file lint/format/types/build passed. Disabled
probe queries require an explicit action; identity changes purge/cancel private
evidence. Actual desktop/mobile/manual/double-click/account/reuse/failure/reload
checks and four saved captures were reviewed. Review corrected misleading inherited
success wording: Console recording status and fixed Portal read outcome are now
explicit. Final source review cleared the correction.

Post-correction visual proof and clean fresh browser logs remain unverified after
the saved internal error page was refused by browser security. No workaround was
attempted. The operator was asked to reopen the allowed local preview; earlier
captures predate the wording change. At320px the inherited body minimum plus
scrollbar leaves a narrow overflow limit. No PostgreSQL migration execution, live
Portal contact, host trust/security change, deployment, new Claude payload, full
178check audit or whole-roadmap completion is established.

> **Agent: Fill this section out after completing all checks.**

### Summary

| Metric | Value |
|--------|-------|
| Date of audit | |
| Agent / Auditor | |
| Total checks | 178 |
| Passed `[x]` | |
| Failed / Fixed `[!]` | |
| Not Applicable `[-]` | |
| Critical issues found | |
| Critical issues fixed | |

### Files Modified

| File | Change Description | Checks Addressed |
| | | |

### Issues Found & Fixed

| ID | Severity | Issue Description | Fix Applied | Verified |
| | | | | |

### Issues Requiring Manual Action or External Setup

> List any items that cannot be automated and require a human decision or external configuration (e.g. "SSL cert renewal cron", "CAPTCHA API key registration", "Vault setup").

| ID | What Is Needed | Who Handles It |
| | | |

### Test Results

```
[ paste test suite output here ]
```

### New Environment Variables Added

| Variable Name | Purpose | Added to `.env.example` |
| | | |

---

### Retained hourly comparison increment — 2026-10-09

Scope: fixed read-only native-hour comparison and cancellation-safe projected
collection completion. This is focused local proof, not the full production audit.

| Check | Status | Inspected and executed evidence |
|---|---|---|
| 3.1 / 3.2 / 3.8 Input and work bounds | `[x]` | Fixed metric/unit/resolution, aware completed UTC hour, opaque refs, 12 prior slots/min5, 13 exact SQL endpoints; datetime extremes refused before contact. |
| 4.1 Private storage query | `[x]` | Bound SQLAlchemy criteria for exact Portal/case-sensitive actor/source fingerprint/report/resource/metric; native-age retention before lookup. |
| 5.1 / 5.7 Safe projection and visibility | `[x]` | Current native registration/report/seconds series before retained lookup; no raw names/source hash; strict duplicate/nonfinite/Unicode/oversized JSON and independent coverage/value validation. Oversized integer overflow corrected and regression passed. |
| 15 Account/session fences | `[x]` | Lease confirmation around work and after transaction exit; actual late sign-out withholds DTO; React context-keyed manual query abort/purge tests passed. |
| 14 Cancellation cleanup | `[x]` | Only local CollectionStorage/ComparisonStorage transaction exit is shielded within the existing five-second deadline. Actual ASGI cancellation during capture/lookup rolls back and releases all checked-out connections. Source/projection work remains cancellable. |

Backend comparison152 tests and independent152 rerun passed with Ruff/six-file
formatting. Root19 fixture checks and frontend26 tests/lint/format/types/build
passed. Independent backend and React source review cleared the corrected issues.
Idle-expiry/storage-outage execution specific to this comparison, PostgreSQL query
execution and mounted/responsive UI proof remain unverified. No dependency/schema,
production env, live source or host security changes. Test-only opt-in synthetic
seeding preserves earlier fixture databases and captured corrections.

Whole-roadmap consolidated verification and the178-check production audit remain
unfinished. No deployment or live mutation approval is implied.

### Configured public Server information probe — 2026-10-09

Scoped checks2/3/4/5/6/14/15/19 passed for inspected local source and synthetic
proof. A strict configured alias and exactly one current public/admin registration
precede a fixed anonymous GET. No credential exchange/retry, inherited cookie,
returned-address destination, redirects or caller URL/query is admitted. Native
callbacks and DTO HTTP/ArcGIS facts belong only to the final target; a ten-second
budget includes registration and shared admission. Safe422 validation withholds
submitted values; review corrected logical admission TIMEOUT trace classification.

Private immutable typed retention, operation/actor bounds, actual sign-out/idle
expiry, cancellation cleanup and required-storage failure withholding passed in
the real migrated ASGI composition. Legacy Portal payloads remain compatible and
the Portal two-kind whitelist is explicit. Every new Server operation skips
baseline lookup because legacy history lacks physical-target cohort provenance.
Owned HTTPS tests cover actual TLS/name/default-trust refusal, reuse, no-follow
redirects and bounded transfer. Dedicated test trust does not change host trust;
test trust_env=False does not prove production environment-proxy exclusion.

Owner512 tests36.71s and independent512 tests37.05s passed with Ruff/20-file format.
Root frontend30 tests/lint152/format/types/build passed. Mounted/responsive/manual
visual acceptance remains pending under the existing saved-page security block.
No live/native connection, external Claude payload, deployment, schema/dependency
or host-setting changes occurred. Full-roadmap verification and178-check audit
remain unfinished.

### Configured fixed service query — 2026-10-09

Scoped checks2/3/4/5/6/14/15/19 passed for inspected source and local synthetic proof.
Default-empty backend selections cap16 fixed configured paths/layers, reject model
validation bypasses, and expose only safe catalog aliases/labels. Signed catalog
reads create no trace or idle activity. Current registration and distinct Server
credential exchange precede exact current layer ID/type/capability admission.
Final GET has fixed empty-count parameters and accepts strict integer zero only.
No caller query, URL/path/token, returned address, auth retry, redirect or inherited
cookie expands contact. Actual Portal credential rejection ends its own session;
Server refusal preserves a valid Portal session.

Native phases and response facts describe only the final query; logical admission
timeouts remain distinct from transport failure. Shared observation extraction
preserves existing Portal/Server behavior. Safe failures, required typed private
storage, exact actor/operation/retention fences, actual expiry/sign-out and ASGI
cancellation rollback/pool cleanup are covered. Raw SQLite/WAL scans contain no
synthetic native/private-path/Portal-token/Server-token sentinels. Baseline lookup
is skipped for every Server/service operation without physical cohort provenance.

Owner666 tests51.52s and independent666 tests51.58s passed, Ruff/22-file format clear.
Root frontend34 tests/lint155/format/types/build and independent React source review
passed. Actual isolated HTTPS covers query-only intervals/reuse without borrowed
connect/TLS phases, trust/name refusal, redirects and response bounds. Dedicated
test trust does not alter host trust or establish production proxy exclusion.
Mounted/responsive/manual visual proof remains pending. No live/native contact,
deployment, optional installation, external Claude payload, schema or host-setting
change. Full-roadmap verification and178-check audit remain unfinished.

### Source-admission diagnosis correction — 2026-10-09

Scoped checks5/14/15/19 passed for the inspected correction. Exactly two controlled
OperationsError codes (SERVER_SOURCE_NOT_VERIFIED and SERVICE_PROBE_NOT_VERIFIED)
now retain SOURCE_UNVERIFIED and fixed current-admission recovery guidance. A
refused probe still records failed operation status and actual admission steps;
it creates no invented target exchange or native payload. Timeout, session,
storage and unrelated policy classifications are unchanged. The existing32-character
storage column accommodates the new value; no migration is required.

Root667 service-probes tests52.77s/Ruff22-fileformat passed. Independent source
review and isolated78 performance-admission tests20.27s/Ruff3-fileformat passed.
The earlier full2132-case regression predates this correction and unfinished
preview fixture. No live contact, schema/dependency change, external transfer,
deployment or host-setting change occurred. Full-roadmap verification and the
complete security audit remain unfinished.

### Synthetic Server/service preview fixture — 2026-10-09

Scoped checks2/3/5/6/14/15/19 passed for the inspected test-only extension. Exact
lowercase true enables it; default behavior remains unchanged. Fixed mock Portal
admission cannot contact a live destination. Only exact owned localhost HTTPS
Server paths cross the isolated real transport; info is anonymous and service
metadata/query require distinct synthetic Server-scoped credentials. Test trust
does not modify host trust. Bounded safe request facts retain no raw headers or
credentials. The actual signed-in catalog advertises disabled native capabilities
for the synthetic selection; existing inventory/report/collector identities remain.

Builder35 tests14.01s and independent source review/35 tests13.94s passed, Ruff and
four-file formatting clear. Actual ASGI/TLS proof covers final-only callbacks and
reuse, exact private retention/reopening/reader refusal, valid-session ArcGIS
failure, cancellation without payload publication, pool/handler/client cleanup
and fixed-input refusals. Expiry retention uses prior production/API proof; no new
mounted browser acceptance is claimed. No live contact, preview launch, existing
database reset, external transfer, deployment, dependency/schema or host-setting
change occurred. Full-roadmap verification and the complete audit remain owed.

### Unattended Console/IIS log snapshots — 2026-10-09

This is scoped local proof for the existing monitoring job/schedule system, not
completion of the full production audit.

| Check | Status | Inspected and executed evidence |
|---|---|---|
| 3.1 / 3.2 / 3.3 Fixed inputs and work bounds | `[x]` | Existing typed fixed backend plans, eight selections, exact current opaque IIS selector, bounded warning windows and native readers; no caller URL/path/SQL. |
| 4.1 / 4.3 Private storage | `[x]` | Bound SQLAlchemy owner/current-job criteria; the running lease, owner, expiry and cancellation state are checked before and after insertion in the same transaction. Job locking precedes collection admission. Current trace exclusion occurs in SQL before the newest201 limit. |
| 5.1 / 5.7 / 14.1 Safe evidence and diagnostics | `[x]` | Existing safe private projections and retention/payload/caps are reused. Native readable-empty/partial acquisition remains distinct from unavailable history and complete coverage. PERMISSION guidance now describes required access without inventing a Portal refusal for local grant/rotation failures; actual private Console projection regressions passed. |
| 15.2.1 / 15.2.2 / 15.2.3 Current authorization | `[x]` | Exact configured backend identity and case-sensitive durable owner; both configuration/runtime IIS grants precede credential-bearing lookup. Physical selector/current source, captured collector credential/expiry and transient agent key are rechecked through admission/read/storage. No credential fingerprint is persisted. Remote/mixed Portal verification is preserved; local-only current Portal validity explicitly remains unverified. |
| 14 / 19 Cancellation and regression proof | `[x]` | Actual worker cancellation during Console SQL and insertion rolls back/releases the pool; subsequent collection succeeds. Expired/replaced credentials, grant/source replacement, stale competing leases and schedule restart/coalescing are exercised. Existing remote/read/trace/storage/history and owned preview regressions pass. |

Owner240 tests46.07s and independent source review/corrected240 tests46.19s passed,
with Ruff and14-fileformat clear. The initial independent run failed an existing
0.2s first-commit assumption; the corrected regression expires a real timeout at
the second source after the first commit. Production deadlines are unchanged.
Already committed historical evidence can remain if cancellation or replacement
occurs later; no unconditional postcommit erasure is promised. Only bounded local
transaction completion is shielded. No speculative global database change was made.

Environment example comments and runtime/status composition were updated; no new
environment variable, schema/dependency, live Portal/agent contact, external
transfer, deployment, native file or host-setting change occurred. Mounted UI/live
compatibility and full-roadmap consolidated verification remain unfinished. The
broader backend run passed2,206 tests259.66s with13 environment skips and one
existing Starlette/httpx TestClient warning, Ruff/247-fileformat clear. The final
success sentinel was observed in .runtime/backend-check-all.log. This is local
regression proof and does not complete the178-check production audit.

### Fresh Server logs for a native usage hour — 2026-10-10

This is scoped local source/API/test proof for a transient manual context view;
the full production audit and whole-roadmap verification remain unfinished.

| Check | Status | Inspected and executed evidence |
|---|---|---|
| 3.1 / 3.2 / 3.3 Fixed inputs and bounded work | `[x]` | Typed configured Server alias, opaque report/resource and one completed aligned UTC hour within90days; fixed WARNING/SEVERE query, three pages/600 scanned rows, typed half-open filtering, one90-second admission/read/storage/revalidation budget. No URL/path/SQL input or host/database inference. |
| 4.1 / 4.3 Private transaction boundaries | `[x]` | Existing bound owner/source/retention queries and collection storage; actual ASGI cancellation in native reads, retained lookup and insertion proves rollback and zero checked-out connections. Previously committed snapshots may remain; no atomic composite or unconditional erase claim. |
| 5.1 / 5.2 / 5.5 Safe evidence | `[x]` | Raw organization/registration IDs, canonical endpoints, token and private witness stay out of DTOs, saved collections and diagnostics. Existing safe log projection/pattern grouping and missing native values are preserved. React uses plain text, validates returned selection/half-open events and links only valid actual Console trace headers. |
| 6 / 15.2.1 / 15.2.2 Current authorization | `[x]` | The current factory registry and original session/credential are confirmed after shared admission before lookup/contact. Actual unchanged-endpoint org/reg changes, retargeting while queued, final native resource visibility, registration-only recheck and late expiry/sign-out withhold combined results. Account purge aborts private requests. |
| 14 / 19 Safe failure and independent proof | `[x]` | Exact source/timeout/not-visible codes retain fixed guidance. Guarded no-contact source refusal now classifies both operation and step SOURCE_UNVERIFIED; actual recorder has no exchange/HTTP/ArcGIS facts. Unrelated policy retains CONSOLE_INTERNAL. Owner517 tests58.81s and independent517 tests62.75s passed, Ruff/eleven-fileformat clear. |

Frontend40 tests, lint161 files, format check, TypeScript and production build
passed. The composite is transient; legacy endpoint history is not a lifecycle or
physical identity. Service association, causality and clock synchronization remain
unknown. Source/test/UI review cleared the corrected classification. The test-only
fixture passed 40 owner tests in 17.40 seconds and 40 independent tests in 17.61
seconds. The consolidated backend gate passed 2,267 tests with 13 environment
skips and the existing warning in 280.40 seconds; Ruff and 254-file formatting
passed and the background runner recorded its success sentinel. Mounted/live
compatibility and optional PostgreSQL execution remain unverified. No schema,
dependency, source trust, live contact, external transfer, deployment or host-setting
change occurred in this production increment.

### Manual native log-code filters — 2026-10-10

Scoped checks 3/4/5/6/14/15/19 passed for this inspected local increment. Original
inputs are bounded before normalization; source-specific exact codes/ranges never
expand into unbounded arrays. Manual repeated singleton fields and unsupported
Console/IIS selectors are refused before source grants, configuration, history or
agent contact; direct readers and tail rejection are covered. Native returned
codes must be strict matching integers. Omitted malformed/contradictory rows retain
scanned counts and force incomplete coverage; only kept events form groups.

Canonical `applied_codes` is bounded/revalidated in private retained payloads;
legacy absence stays empty and is never inferred from events. Existing actor/source
SQL boundaries and session fences remain. Actual expiry/sign-out, cancelled reads
and insertion, storage rollback and zero checked-out connections are tested.
Raw messages, subject/free-text filters and credentials remain withheld. React
labels captured selectors as plain text and preserves source/account cache scope.

Owner 378 tests in 60.53s and independent 378 in 60.79s passed, with Ruff and
13-file formatting clear. Frontend 43 tests, lint, format, TypeScript and build
passed; final production/test/frontend source review is clear. Mounted/live proof,
the complete production audit and whole-roadmap verification remain unfinished.
No schema/dependency, live contact, external source transfer or host-setting change.

### User-selected browsing and investigation controls — 2026-10-10

Scoped checks 3/5/14/15/19 for the changed source are clear. Typed, source-specific
sort/order allowlists preserve literal bounded queries and fixed Portal origin;
invalid and repeated selectors are refused before contact. Authentication is
checked before private directory reads. Frontend API methods forward only known
parameters and fixed page size. Card metadata is escaped React text, usernames
are encoded in local links, and no discovered destination becomes a request.

Expanded privileges and choosers reuse verified account/context query families,
consume AbortSignal and are removed/cancelled on account change. Actual pending
profile cancellation is tested. Selecting a subject never impersonates the user;
privileges/sharing matches do not claim effective access. No Portal write control,
credential transfer or source trust expansion is introduced.

Backend directory-browse 152 tests37.54s/Ruff/five-file formatting passed; root
reviewed the backend. Separate local frontend source review cleared after both
Clear controls reset same-key form drafts. Final frontend53 tests, lint179 files,
format check, TypeScript and Vite build passed. Mounted/manual/responsive and
live source proof remain pending. This is not the complete production audit or
whole-roadmap verification; parked logging-settings work is outside this check.

### Explicit named investigation audience — 2026-10-10

Scoped checks 3/5/14/15/19 are clear for the inspected frontend correction. The
verified identity supplies the default subject; invalid/duplicate URL choices,
missing identity and expiry cannot fall back to anonymous reads. Public checks
require an explicit advanced selection. Item changes and blank advanced inputs
preserve a selected named subject. Existing context keys, no-store API requests,
AbortSignal and account-switch/expiry cache purging remain intact. Eight actual
API/audience tests cover refusal, encoded usernames, navigation and cancellation.
Names render as React text with bidirectional isolation. Selecting another user
does not impersonate them or infer effective feature access or write authority.

Independent local source review is clear. Current-tree frontend 66 tests passed,
with lint, formatting, TypeScript and production build clear. These include parked
logging-settings tests, whose backend is not accepted here. No backend security
boundary changed for this correction. Full suite/security acceptance and mounted,
responsive and live compatibility checks remain unfinished. No live Portal writes,
external source transfer, host change or dependency change occurred in this slice.

### Current native logging settings and owned storage cancellation — 2026-10-10

Scoped inspected checks [x]3.1/3.2/3.3/3.8/3.9, [x]5.1/5.2/5.5/5.8,
[x]14.1/14.5, [x]15.2.1/15.2.2/15.2.3/15.2.5/15.2.6 and [x]19.5 are clear
for this increment. Exact source alias and duplicate/extra-field refusal precede
native contact. Fixed paths, verified TLS transport/shared admission and original
session confirmation remain effective. Portal organization and unique Server
registration witnesses are checked around the read; current configuration changes
or ended sessions withhold results. No browser-supplied destination, native setting
or raw payload becomes a public response or storage row. Portal credential rejection
ends only its owning session; separate Server-token rejection cannot expire it.

Frontend current-result selection withholds stale values/trace links while rereading,
after errors or on account/source changes. AbortSignal and private context/source
keys are retained; values render as React text and trace IDs must match their format.
The scoped approved Claude finding is fixed with an actual QueryObserver regression.
No write control or new administration authority is added.

Short durable trace writes drain an owned deadline-bound task before caller
cancellation exits. Ordinary transactions and native requests remain cancellable.
Only deliberately discarded expired-deadline traceback frames are cleared after
session unwind, releasing retained driver resources without logging sensitive SQL,
changing drivers or suppressing global exception handling. Actual held-SQLite
rollback/healthy-next-transaction/disposal and real ASGI trace cancellation are
covered. Independent final production/test review is clear.

Full backend2519 passed/13 environment skips/one existing TestClient warning312.35s,
Ruff/268-file formatting clear. Settings535/76.83s; cancellation73/24.21s;
fixture12/5.60s passed. Frontend66 tests/lint/format/types/build passed. Mounted/live,
fresh dependency audits, production infrastructure and whole-roadmap security
acceptance remain pending. No live contact/mutation, deployment, host setting,
credential transfer or dependency/schema change occurred in this increment.

### Temporary detailed logging foundation — 2026-10-10

Scoped source review: disabled-by-default exact Console grants bind canonical
configured Portal, exact case-sensitive verified operator and Portal/configured
Server alias. Unknown/gateway sources, another tenant and duplicate grants are
refused. No role or successful native read implies this Console permission. Grant
configuration must be recreated for each admission and still confers no native
mutation authority, endpoint, session or restoration capability.

The pure private native baseline refuses incomplete/invalid settings, preserves
OFF/zero and explicit supported fields, excludes raw directory from serialization/
repr; serialized recovery facts contain only its directory digest. Snapshot matching detects source/level/path/
retention/count drift. No network, filesystem access or public response is added.
Durable storage, actual native authority/identity/session fences, CSRF/origin,
preview/replay/physical-target overlap, apply/audit/recovery and API/UI are unfinished.

Independent local production/test review is clear. Full backend2580 passed/13
existing environment skips/one existing TestClient warning307.13s; Ruff/273-file
formatting clear. No frontend/dependency/schema, real configuration, live contact,
mutation, deployment, host setting or new external transfer occurred. These scoped
foundation checks do not accept the eventual governed workflow or full product.

### Admitted private native logging baseline — 2026-10-10

Internal complete baseline capture reuses fixed native paths, configured trusted
TLS client, credential separation, cookie suppression, shared admission and original
session confirmation. Current configuration and final organization/unique Server
registration fences withhold captured settings on drift, expiry, timeout or
cancellation. Invalid/incomplete/unavailable native settings refuse a baseline
without exposing raw text. Request-local state isolates concurrent captures.

Physical native admin base and separate registration identity are hashed into safe
snapshots. Aliases for one base share a physical key; hashing provides neither a
storage lock nor native write authorization. Existing public settings projection
and unavailable/missing evidence behavior are preserved. No new API or mutation
transport, schema, dependency, real setting, live contact or external transfer.

Independent local production/test review clear; all backend2619 passed/13 environment
skips/one existing TestClient warning308.46s; Ruff/eight-file formatting clear for
changed source/tests. Frontend unchanged at prior66-test proof. Durable preview/
replay/overlap/action audit/restoration, grants at admission, actual native write
authority, CSRF/origin and API/UI remain unfinished; full security acceptance pending.

*Last Updated: 2025 — Built on OWASP Top 10 (2021), OWASP ASVS 4.0, NIST SP 800-63B, Mozilla Web Security Guidelines, CIS Benchmarks*
