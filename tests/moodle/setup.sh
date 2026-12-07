#!/bin/sh
# Wartet auf das Test-Moodle, legt Testdaten an und prüft die erlaubten Funktionen am Quellcode.
set -e
cd "$(dirname "$0")"
for i in $(seq 120); do
  curl -sf -o /dev/null http://localhost:8045/login/index.php && break
  sleep 5
done
docker compose exec -T moodle php /tmp/m/setup.php
FNS=$(python3 -c "import ast, re; s = open('../../moodle_mcp/client.py').read(); print(' '.join(sorted(ast.literal_eval(re.search(r'ALLOWED = (\{.*?\})', s, re.S)[1]))))")
docker compose exec -T moodle php /tmp/m/pruefen.php $FNS || bad=1
# Die PHP-Aufrufe liefen als root: Cache-Dateien wieder dem Webserver geben.
docker compose exec -T moodle sh -c 'chown -R daemon:daemon /bitnami/moodledata'
exit ${bad:-0}
