# Ownership and control

## Owner and authorized accounts

FVF TECH owns the NEXUS codebase. The only accounts authorized
to approve changes to its ownership declaration are:

- [FVFtech](https://github.com/FVFtech)
- [FVF-GLOBAL](https://github.com/FVF-GLOBAL)

Either account may give FVF TECH's approval. No other contributor, reviewer,
administrator, bot, or AI agent is delegated ownership-change authority by
this policy. Code review or repository access does not grant intellectual
property ownership.

Ownership declarations, copyright notices, licensing, authorized-account lists,
CODEOWNERS, and the policies and workflows that enforce them require explicit
approval from one of these two accounts. Repository transfer, deletion, and
changes to repository administrative access also require FVF TECH authorization.

## Repository review controls

[CODEOWNERS](.github/CODEOWNERS) lists both accounts for all files, including
the ownership documents and enforcement configuration. GitHub accepts a required
code-owner approval from either listed account. A pull-request author cannot
approve their own pull request; an owner-authored change needs the other
authorized account's code-owner approval.

The included [proposed main ruleset](policy/ruleset-main.proposed.json) requires
code-owner review, two approving reviews in total, dismissal of stale reviews,
approval after the last push, resolved review threads, required CI checks,
and protection against deletion and force pushes, with no bypass actors.
The second review does not delegate ownership authority to another reviewer.

## Activation required in GitHub

These files document and configure the intended controls. They do not activate
GitHub branch protection or prevent an administrator from changing settings.

At inspection on 2026-11-04, `main` was unprotected. GitHub returned HTTP 403
for repository rulesets with the message: "Upgrade to GitHub Pro or make this
repository public to enable this feature." The connected integration has
content-write access but no repository administration permission. Enforcement
has therefore not been activated or verified.

An authorized repository administrator must:

1. Keep the repository private and select a GitHub plan supporting rulesets for
   private repositories.
2. Confirm both authorized accounts have the access GitHub requires to be valid
   code owners, and accept any outstanding invitations.
3. Activate the proposed ruleset for `main` and equivalent protection for any
   other release or default branch. Preserve required code-owner reviews, stale
   review dismissal, approval after the latest push, CI requirements, and an empty
   bypass list. Do not grant collaborators permission to bypass these controls.
4. Keep repository administration and transfer authority under FVF TECH control.
   Use the minimum necessary collaborator and GitHub App permissions.
5. Secure both authorized accounts with two-factor authentication or passkeys,
   protect recovery methods, and review account sessions and installed apps.
6. Verify a contributor cannot push directly, force-push, delete a protected
   branch, or merge changes without an authorized code-owner approval. Push a
   further commit and confirm that stale approval no longer satisfies the rule.

GitHub permissions govern repository transfers; CODEOWNERS and CI do not.
This repository currently belongs to the personal GitHub account `FVFtech`.
Listing `FVF-GLOBAL` as a code owner does not make it a second platform owner.
Do not transfer the repository merely to implement this policy.

## Limits

A Git repository cannot make ownership notices immutable, prevent edits in
copies or forks, or override GitHub's account recovery and platform authority.
A repository administrator who can remove protection remains a trust boundary.
Legal ownership and GitHub repository ownership are distinct; a repository
transfer does not itself transfer FVF TECH's intellectual property rights.
