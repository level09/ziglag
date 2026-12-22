#!/usr/bin/env bash
# Official validation of sample e-invoices: KoSIT for the XML, Mustang (with veraPDF)
# for PDF/A-3 and the embedded XML. Run it before a release that touches e-invoices.
# Downloads a portable Java and both tools once, into ~/.cache/einvoice-validate.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=$(mktemp -d)
uv run python -m tests.einvoice_samples "$OUT"

C="$HOME/.cache/einvoice-validate"
mkdir -p "$C"
cd "$C"
case "$(uname -s)" in Darwin) os=mac ;; *) os=linux ;; esac
case "$(uname -m)" in arm64 | aarch64) arch=aarch64 ;; *) arch=x64 ;; esac
[[ -d jre ]] || { curl -fsSL "https://api.adoptium.net/v3/binary/latest/21/ga/$os/$arch/jre/hotspot/normal/eclipse" | tar xz && mv jdk-*-jre jre; }
[[ -f kosit.jar ]] || curl -fsSL -o kosit.jar https://github.com/itplr-kosit/validator/releases/download/v1.6.3/validator-1.6.3-standalone.jar
[[ -d cfg ]] || { curl -fsSL -o cfg.zip https://github.com/itplr-kosit/validator-configuration-xrechnung/releases/download/v2026-08-31/xrechnung-3.0.2-validator-configuration-2026-08-31.zip && unzip -qo cfg.zip -d cfg; }
[[ -f mustang.jar ]] || curl -fsSL -o mustang.jar https://github.com/ZUGFeRD/mustangproject/releases/download/core-2.26.0/Mustang-CLI-2.26.0.jar
java=$(find "$C/jre" -name java -path '*bin/java' | head -1)

fail=0
mkdir "$OUT/reports"
"$java" -jar kosit.jar -s cfg/scenarios.xml -r cfg -o "$OUT/reports" "$OUT"/*.xml >"$OUT/kosit.log" 2>&1 || fail=1
grep -E 'Acceptable|Rejected' "$OUT/kosit.log" || { cat "$OUT/kosit.log"; fail=1; }
for pdf in "$OUT"/*.pdf; do
  report=$("$java" -jar mustang.jar --no-notices --action validate --source "$pdf" 2>/dev/null || true)
  # Fail closed: a crash or an empty report is not a pass.
  if grep -q 'status="valid"' <<<"$report" && ! grep -q 'status="invalid"' <<<"$report"; then
    echo "PASS $(basename "$pdf")"
  else
    echo "FAIL $(basename "$pdf")"
    echo "$report" >"${pdf%.pdf}.report.xml"
    fail=1
  fi
done
echo "Files and reports: $OUT"
exit $fail
