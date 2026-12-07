<?php
// Listet alle Ereignisse, die das Schülerkonto ausgelöst hat. Erlaubt sind nur Anmeldung und Webservice-Protokoll.
define('CLI_SCRIPT', true);
require('/bitnami/moodle/config.php');
$uid = $DB->get_field('user', 'id', ['username' => 'schueler']);
$ok = ['\core\event\webservice_function_called', '\core\event\webservice_token_created', '\core\event\user_loggedin',
    '\core\event\webservice_login_failed', '\core\event\user_login_failed', '\core\event\webservice_token_sent'];
$bad = 0;
foreach ($DB->get_records_sql('SELECT eventname, COUNT(1) AS n FROM {logstore_standard_log} WHERE userid = ? GROUP BY eventname', [$uid]) as $r) {
    $fine = in_array($r->eventname, $ok);
    $bad += $fine ? 0 : 1;
    echo ($fine ? "ok      " : "VERBOTEN") . " {$r->eventname} ({$r->n})\n";
}
$n = $DB->count_records('user_lastaccess', ['userid' => $uid]);
echo ($n ? "VERBOTEN" : "ok      ") . " letzter Kurszugriff gesetzt: $n\n";
exit($bad || $n ? 1 : 0);
