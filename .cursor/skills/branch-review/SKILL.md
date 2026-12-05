---
name: branch-review
description: Review branch changes against `master` using a diff-to-master workflow that emphasizes correctness, regressions, API breaks, side effects, and missing tests. Use when the user asks to review a branch against `master`, compare branch changes, perform pre-merge code review, or review a pull request.
---

# Branch Review

Use this skill when reviewing a feature branch against `master`.

## Prerequisites

1. Verify you are not already on `master`:
   - `git rev-parse --abbrev-ref HEAD`
   - If the result is `master`, ask the user which branch to review.
2. Refresh the base branch:
   - `git fetch origin master`

## 1) Scope the change

The review scope is the committed branch diff in `origin/master...HEAD`.
Do not treat uncommitted local changes as part of the branch review.

- `git rev-parse --abbrev-ref HEAD` - confirm you are on the feature branch, not `master`
- `git diff --name-status origin/master...HEAD`
- `git diff --stat origin/master...HEAD`
- `git status --short` - if non-empty, note that uncommitted work exists locally and was not included in the review

## 2) Inspect code diffs deeply

Review behavior-changing files first, especially core code and tests.

Check for:

- correctness bugs
- regressions
- breaking API behavior
- hidden side effects such as I/O, DB, network, or CLI changes
- neighbouring cases: for each behavior the change adds or fixes, list the
  similar inputs, callers and paths, and check that each is handled. For
  example: other reserved names, other credential or config sources, other
  entry points such as `ctx.invoke` callers and PsyNet's wrappers, other
  modes such as ingress types, and other docs, skills or commands that state
  the same rule.

## 3) Validate test coverage

Behavior changes should typically be covered by tests, including:

- positive paths
- error paths
- edge cases

Look for missing tests around:

- mixed or invalid types
- empty or `None` values
- filename or path normalization
- platform-specific behavior

Avoid bloated tests, though: unless the area is particularly high risk,
recommend avoiding tests that are overly complex or long compared to the original code.

## 4) Refactoring opportunities

Flag:

- repetitive code
- mixed concerns in the same function or module
- unclear naming or missing docstrings
- dead code
- compatibility shims that may no longer be needed

## 5) Verification

- Run focused tests for changed areas when practical.
- If tests cannot run, say why and state the residual risk.

## 6) Report format

Present findings first, ordered by severity. Tag each finding, missing test
and refactoring item high, medium or low: high for serious correctness,
data-loss or security problems; medium for other likely bugs, misleading
behavior or docs, and changed behavior that no test exercises or where a
likely regression with real consequences would pass the tests; low for
wording, style, optional refactors, and tests that could be stronger, such
as a contrived code change that no test catches.

Use this structure:

1. Findings
2. Missing tests
3. Refactoring opportunities
4. Residual risks / assumptions

Keep summaries brief and make the primary feedback actionable.

## 7) Update the pull request

Always update the open pull request title and description to match the committed
branch diff. Do this even if the current title or description looks close.

- Find the PR: `gh pr view --json number,title,url,body`
- For findings left for later, first apply "Recording follow-ups" in
  `AGENTS.md`
- Title: a concise, accurate summary of the committed change
- Description: follow `.github/PULL_REQUEST_TEMPLATE.md` and keep every section
  current (LLM use, motivation, behavior, implementation details, risks &
  benefits with verdict, known limitations, testing, automatic review)
- Record that `/branch-review` was run in **Automatic code review**
- If `gh pr edit` fails (classic Projects GraphQL deprecation), use
  `gh api repos/Dallinger/Dallinger/pulls/<n> -X PATCH` instead
- If no pull request exists, say so and skip this step
