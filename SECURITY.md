# Security Policy

## Supported versions

Only the latest released version of mockfeed receives security updates.

## Reporting a vulnerability

If you discover a security issue in mockfeed, please report it privately rather than opening a public issue.

**Preferred method:** [GitHub Security Advisories](https://github.com/mockfeed/mockfeed/security/advisories/new)

Reports are acknowledged within 72 hours where possible.

## Scope

mockfeed is a CLI tool that runs on the user's own machine and invokes FFmpeg. Relevant security concerns include:

- Command injection via unvalidated input
- Server-side request forgery (SSRF) through destination URLs
- Path traversal in config file loading
- Insecure default permissions on generated files

Out of scope:

- Vulnerabilities in FFmpeg itself (report upstream)
- Vulnerabilities in cloud video services being targeted (report to the service operator)