# Issue tracker: Local Markdown

Issues and specs for this repo live as Markdown files under `.scratch/`.

## Conventions

- Use one directory per feature: `.scratch/<feature-slug>/`.
- Store the feature spec as `.scratch/<feature-slug>/spec.md`.
- Store each implementation ticket in its own file under `.scratch/<feature-slug>/issues/`, numbered from `01` in dependency order.
- Include a `Status:` line when the skill creating the ticket requires one.
- Append issue comments under a `## Comments` heading.

## Publishing

When a skill says to publish a spec or tickets, create the corresponding Markdown files under `.scratch/<feature-slug>/`.

## Fetching

When a skill asks to fetch a ticket, read the referenced file. The user will normally provide its path or issue number.
