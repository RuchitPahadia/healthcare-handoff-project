These browser scripts print what they find and assert little. To run one, copy it into `web/e2e/` and, from `web/`:

    AUDIT_OUT=<a folder> npx playwright test design.spec.ts --reporter=line

Delete the copy afterwards, so that it does not become part of the app's own tests.
