---
name: security
description: Security basics for code changes. Use when code handles user input, authentication, authorisation, sessions, passwords, secrets, personal data, file uploads or paths, database or shell commands, HTTP endpoints, cryptography or third-party dependencies, or when the user asks whether something is secure.
---

# Security

Assume every input is hostile and every secret will be looked for. Security is a
requirement: state it, test it, review it.

## Before writing code

Answer briefly: What is worth protecting? Who may do what? Where does untrusted
data enter (request, file, message, environment, another service, model output)?

## Rules

- **Input** – validate at the boundary against what is allowed (type, length,
  range, format), not against a list of bad things.
- **Injection** – never build SQL, shell, HTML, LDAP or paths by concatenating
  input. Use parameterised queries, argument arrays instead of a shell, the
  template engine's auto-escaping, and resolve-then-check for paths.
- **Authentication** – use the framework or an identity provider; don't invent
  one. Store passwords with a slow salted hash (Argon2id, scrypt, bcrypt).
- **Authorisation** – check on the server, for every request and every object
  (may *this* user read *this* record?). Deny by default.
- **Secrets** – from the environment or a secret store; never in code, images,
  logs or URLs. A leaked secret is rotated, not just deleted.
- **Cryptography** – use vetted libraries with their defaults; a
  cryptographically secure random source for tokens; TLS verification stays on.
- **Errors and logs** – no stack traces or internals to the client; no passwords,
  tokens or unnecessary personal data in logs.
- **Web** – protect state-changing requests against CSRF, set cookies
  `HttpOnly`/`Secure`/`SameSite`, restrict CORS, fetch user-supplied URLs only
  from an allow list (SSRF).
- **Dependencies** – few, pinned, from the intended source (watch for look-alike
  names), scanned in CI.
- **Least privilege** – services, tokens and database users get only what they
  need.

## Test it

Write negative tests: not logged in, another user's object, oversized and
malformed input, injection strings, expired token. A security rule without a test
will be lost in the next change.

## Say what you did not cover

You are not a penetration test. Name the assumptions and open risks, and
recommend an expert review for authentication, payments, cryptography or health
data.
