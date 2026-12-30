"""Package only project sources and synthetic samples. Omit local state, secrets and dependencies."""
import argparse
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
root=Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--windows", action="store_true", help="Name the portable copy ResilienceIQ-Windows.zip")
args = parser.parse_args()
archive = root / ("ResilienceIQ-Windows.zip" if args.windows else "ResilienceIQ-Source.zip")
files = ['Start.bat','Check.bat','scripts/windows.bat','WINDOWS.txt','.gitattributes','AGENTS.md','README.md','PROGRESS.md','Start.command','ResilienceIQ.html',
         'Dockerfile','docker-compose.yml','.gitignore','.dockerignore','.env.example',
         'frontend/tsconfig.json','frontend/index.html','frontend/build.mjs','frontend/package.json']
files.extend([
    "scripts/check.sh", "backend/requirements.txt", "docs/openapi.json",
    "uipath/RecordSimulation.vb.txt", "uipath/MonitorCheckpoint.vb.txt", "uipath/contracts/instruction.json",
    "uipath/contracts/result.json", "uipath/contracts/receipt.json",
    "data/emails/new-signal.txt", "data/emails/seed.json", "data/ground_truth/notices.json",
    "data/synthetic/orders.json", "data/synthetic/shared.json", "data/synthetic/import.json",
    "data/synthetic/import.csv", "data/synthetic/import.xlsx",
])
for pattern in ("frontend/src/*.tsx", "frontend/src/*.ts", "frontend/src/*.css",
                "frontend/tests/*.test.mjs", "frontend/tests/*.tsx", "backend/*.py", "backend/tests/*.py",
                "scripts/*.py", "docs/*.md", "uipath/agent_prompts/*.md"):
    files.extend(path.relative_to(root).as_posix() for path in root.glob(pattern)
                 if not path.name.startswith("."))
for name in files:
    path = root / name
    if not path.is_file() or path.resolve() != path:
        raise ValueError(f"Missing file or symbolic link: {name}")

launchers = ("Start.command", "scripts/check.sh")
with ZipFile(archive, "w", ZIP_DEFLATED) as z:
    for name in sorted(files):
        # Preserve executable bits for teammates extracting a Windows-built ZIP on macOS.
        info = ZipInfo.from_file(root / name, "ResilienceIQ/" + name)
        info.create_system = 3
        info.external_attr = (0o100755 if name in launchers else 0o100644) << 16
        z.writestr(info, (root / name).read_bytes(), compress_type=ZIP_DEFLATED)
with ZipFile(archive) as z:
    assert z.testzip() is None
    for name in launchers:
        assert z.getinfo("ResilienceIQ/" + name).external_attr >> 16 & 0o100
    print(archive.name, len(z.namelist()), "files archived and checked.")
