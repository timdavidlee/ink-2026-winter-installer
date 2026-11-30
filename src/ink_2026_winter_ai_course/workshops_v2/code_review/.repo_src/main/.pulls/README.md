# Pull requests

One folder per open pull request, the way the review bot gets them:

- `description.md`: what the author wrote when opening the PR
- `ticket.md`: the linked ticket
- `context.md`: the service-catalog card for the code the PR changes (PR 1 has two cards,
  `context-a.md` and `context-b.md`, for two ways the same endpoint could be used)

The code itself is on the PR's branch: `git diff main...<branch>`.
