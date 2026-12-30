# ResilienceIQ progress

## 2026-12-30 — Windows launch and keyboard navigation

The desktop setup now uses Start.bat. The standalone page gives launch instructions and remains separate from the authenticated workspace. The search shortcut and its help text use Ctrl + K. The packaging script retains the Windows launchers and Git Bash checks.

Git Bash ran scripts/check.sh and rebuilt ResilienceIQ.html (303,018 bytes). All 65 backend tests passed in 21.005 seconds and all 38 frontend tests passed in 2.309 seconds. A Windows npm ci dry run resolved 25 packages offline. Future dependency updates may regenerate optional packages for other platforms.

The tests used disposable MongoDB data and rendered markup. No live tenant, production database or interactive keyboard test was used. The Starlette TestClient deprecation warning remains.
