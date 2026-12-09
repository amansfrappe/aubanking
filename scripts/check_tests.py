"""Fail when a logic file has no matching test file (CONVENTIONS.md §4 rule 12).

Python: every `<name>.py` under the package that defines a top-level function or class needs
`test_<name>.py` in the same folder or in a sibling `tests/` folder. Skipped: `__init__.py`,
`hooks*.py`, files under `patches/`, and test files themselves.

TypeScript (`--ts DIR`, repeatable): every `.ts`/`.tsx` file that exports a function, class or
const needs `<name>.test.ts` or `<name>.test.tsx` beside it. Skipped: `.d.ts`, `*.config.*`,
test files, and anything under `node_modules`, `dist` or `build`.

Usage: python scripts/check_tests.py <package_dir> [--ts DIR ...]
"""

import argparse
import re
import sys
from pathlib import Path

PY_LOGIC = re.compile(r"^(async\s+def|def|class)\s", re.MULTILINE)
TS_LOGIC = re.compile(r"^export\s+(default\s+)?(async\s+)?(function|class|const)\b", re.MULTILINE)
TS_SKIP_DIRS = {"node_modules", "dist", "build", ".turbo", "coverage"}


def missing_python(package: Path) -> list[Path]:
	missing = []
	for path in sorted(package.rglob("*.py")):
		name = path.name
		if (
			name == "__init__.py"
			or name.startswith(("hooks", "test_"))
			or "patches" in path.parts
			or "tests" in path.parts
			or "node_modules" in path.parts
		):
			continue
		if not PY_LOGIC.search(path.read_text(encoding="utf-8")):
			continue
		test_name = f"test_{name}"
		if not ((path.parent / test_name).exists() or (path.parent / "tests" / test_name).exists()):
			missing.append(path)
	return missing


def missing_typescript(root: Path) -> list[Path]:
	missing = []
	for path in sorted([*root.rglob("*.ts"), *root.rglob("*.tsx")]):
		if TS_SKIP_DIRS.intersection(path.parts):
			continue
		name = path.name
		if name.endswith(".d.ts") or ".test." in name or ".config." in name:
			continue
		if not TS_LOGIC.search(path.read_text(encoding="utf-8")):
			continue
		stem = name.rsplit(".", 1)[0]
		if not any((path.parent / f"{stem}.test.{ext}").exists() for ext in ("ts", "tsx")):
			missing.append(path)
	return missing


def main(argv: list[str] | None = None) -> int:
	parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
	parser.add_argument("package", type=Path)
	parser.add_argument("--ts", type=Path, action="append", default=[])
	args = parser.parse_args(argv)
	missing = missing_python(args.package)
	for root in args.ts:
		missing.extend(missing_typescript(root))
	for path in missing:
		print(f"missing test: {path}")
	if missing:
		print(f"{len(missing)} file(s) without tests")
		return 1
	return 0


if __name__ == "__main__":
	sys.exit(main())
