# Frontend Test Report

**Status date:** 2026-12-10

## Automated checks

- `npm run typecheck`: passed.
- `npm test -- --run`: **13 tests passed** across API client, page, and formatting test files.
- `npm run lint`: passed with no ESLint warnings/errors. The configured `next lint` command emits a deprecation notice and should be migrated before Next.js 16.
- `npm ls --depth=0`: completed without missing dependencies; it reports two extraneous optional packages in the local `node_modules` tree (`@emnapi/runtime`, `@img/sharp-wasm32`).
- `npm run build`: passed; all eight application routes prerendered successfully.
- Browser sweep: all eight routes at 390px, 768px, and 1280px (24 combinations) returned HTTP 200 with no horizontal overflow, nonempty alerts, console errors, page errors, request failures, or HTTP errors.

## Covered behaviors

- API timeout, transient GET retry, response content-type/object checks, and surfaced backend-health errors.
- Dashboard, evidence, threat, research-label, and synthetic shock-lab rendering.
- Date-only market timestamps are shown without inventing a time; missing timestamp labels remain explicit.
- Saved portfolio capital and risk limits hydrate correctly after reload.

## Limitations

The runtime API client does not validate every response field against a complete endpoint schema. Real-provider UI states cannot be demonstrated without permitted real data sources. See [FULL_STACK_INTEGRATION_REPORT.md](./FULL_STACK_INTEGRATION_REPORT.md).
