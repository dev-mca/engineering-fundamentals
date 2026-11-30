---
name: frontend
description: Engineering basics for user interfaces on web and mobile. Use when building or changing components, pages, forms, styles (CSS), client-side state or data fetching, or when the user mentions accessibility, responsive layout or front-end performance. Covers engineering quality, not visual design.
---

# Frontend

## Structure

- Separate what is shown (components), what is true (state and domain logic) and
  how data arrives (API client). Business rules live outside components so they
  can be tested without a UI.
- Keep state as local as possible; derive values instead of storing copies.
- Follow the project's framework, styling approach and design tokens.

## Every view has more than one state

Handle loading, empty, error, partial and success. Prevent double submission.
Cancel or ignore outdated requests so a slow answer cannot overwrite a newer one.

## Accessibility

- Semantic HTML first (`button`, `a`, `label`, headings in order); ARIA only when
  no native element fits.
- Everything works with the keyboard and shows visible focus.
- Inputs have labels, images have meaningful or empty `alt`, colour is never the
  only signal, text contrast is at least 4.5:1.

## Layout and performance

- Design for narrow screens too; avoid fixed pixel widths for content.
- Reserve space for images and late content to avoid layout jumps.
- Measure (browser devtools, Lighthouse) before optimising; watch bundle size.

## Security

The client cannot be trusted: validate and authorise on the server. Don't inject
untrusted strings as HTML. No secrets in client code. See `security`.

## Testing

Unit-test logic; test components by what the user sees and does (roles and labels,
not CSS selectors); keep a few end-to-end tests for the critical paths. Look at
the result in a real browser before calling it done.
