#!/usr/bin/env sh
# Produce the delivery evidence: test log, schema validation output, sample dataset.
# Nothing here touches a real bucket or a real database.
set -eu
cd "$(dirname "$0")/.."
mkdir -p deliver

echo "== python $(python3 --version 2>&1 | cut -d' ' -f2)" > deliver/pytest.log
echo "== installed: jsonschema $(python3 -c "import importlib.metadata as m; print(m.version('jsonschema'))")" >> deliver/pytest.log
python3 -m pytest >> deliver/pytest.log 2>&1

{
  echo "== validate sample"
  python3 scripts/validate_sample.py
  echo
  echo "== regenerate sample from fictional data"
  python3 scripts/make_fictional_data.py
} > deliver/schema-validation.log 2>&1

python3 scripts/acceptance_demo.py > deliver/acceptance.log 2>&1

echo "wrote deliver/pytest.log deliver/schema-validation.log deliver/acceptance.log"
tail -3 deliver/pytest.log
cat deliver/schema-validation.log
