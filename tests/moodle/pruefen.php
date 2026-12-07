<?php
// Prüft am Moodle-Quellcode, dass jede erlaubte Funktion nur liest. Aufruf: php pruefen.php funktion1 funktion2 ...
define('CLI_SCRIPT', true);
require('/bitnami/moodle/config.php');
require_once($CFG->libdir . '/externallib.php');
$api = class_exists('\\core_external\\external_api') ? '\\core_external\\external_api' : 'external_api';  // vor Moodle 4.2
$bad = 0;
foreach (array_slice($argv, 1) as $fn) {
    try {
        $info = $api::external_function_info($fn);
    } catch (Throwable $e) {
        echo "FEHLT $fn\n";
        $bad++;
        continue;
    }
    $m = new ReflectionMethod($info->classname, $info->methodname);
    $lines = array_slice(file($m->getFileName()), $m->getStartLine() - 1, $m->getEndLine() - $m->getStartLine() + 1);
    $hits = preg_grep('/->trigger\(|set_module_viewed|insert_record|update_record|set_field\(|delete_record|mark_.*read|_viewed\(/', $lines);
    $ok = $info->type === 'read' && !$hits;
    $bad += $ok ? 0 : 1;
    echo ($ok ? "lesend  " : "PRÜFEN  ") . "$fn ({$info->classname}::{$info->methodname}, type={$info->type})\n";
    foreach ($hits as $h) {
        echo "        " . trim($h) . "\n";
    }
}
exit($bad ? 1 : 0);
