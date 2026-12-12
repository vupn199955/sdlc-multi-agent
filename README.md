# SDLC-MultiAgent

SDLC-MultiAgent is a local development workspace that helps developers turn a requirement into a GitHub pull request. Three Codex agents share the same project context, with developers reviewing the requirements and implementation tickets before coding begins.

- **Requirements Agent** reads the repository and drafts a story for the developer to review and save.
- **Technical Lead Agent** reviews the story and proposes frontend and backend tickets.
- **Coding Agent** implements a ticket in an isolated Git worktree, runs relevant unit tests, and opens a pull request for review.

## Engineering highlights

A Next.js and TypeScript frontend streams progress from a FastAPI backend. PostgreSQL stores agent runs and their ordered events, so developers can close the browser and reconnect without losing the activity history. Each coding session keeps its worktree, allowing follow-up changes to update the same open pull request.

[Local setup and development guide](backend/README.md) · [MIT License](LICENSE)
