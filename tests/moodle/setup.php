<?php
// Testdaten für das lokale Test-Moodle. Alle Namen erfunden. Aufruf: siehe setup.sh
define('CLI_SCRIPT', true);
require('/bitnami/moodle/config.php');
require_once($CFG->dirroot . '/lib/phpunit/classes/util.php');
require_once($CFG->dirroot . '/mod/assign/locallib.php');
require_once($CFG->dirroot . '/mod/forum/lib.php');
\core\session\manager::set_user(get_admin());
if ($DB->record_exists('user', ['username' => 'schueler'])) {
    exit("schon da\n");
}
// Wie an einer Schule mit freigeschalteter Moodle-App.
set_config('enablewebservices', 1);
set_config('enablemobilewebservice', 1);
set_config('webserviceprotocols', 'rest');
$DB->set_field('external_services', 'enabled', 1, ['shortname' => 'moodle_mobile_app']);
assign_capability('webservice/rest:use', CAP_ALLOW, $CFG->defaultuserroleid, context_system::instance()->id, true);
$gen = phpunit_util::get_data_generator();
$now = time();
$d = '/tmp/m/';

function draft($files) {
    global $USER;
    $fs = get_file_storage();
    $item = file_get_unused_draft_itemid();
    foreach ($files as $name => $path) {
        $fs->create_file_from_pathname(['contextid' => context_user::instance($USER->id)->id, 'component' => 'user',
            'filearea' => 'draft', 'itemid' => $item, 'filepath' => '/', 'filename' => $name], $path);
    }
    return $item;
}

$s = $gen->create_user(['username' => 'schueler', 'password' => 'Schueler-Test-1', 'firstname' => 'Test', 'lastname' => 'Kind']);
$t = $gen->create_user(['username' => 'lehrer', 'password' => 'Lehrer-Test-1', 'firstname' => 'Frau', 'lastname' => 'Test']);
$names = ['Biologie EF', 'Mathematik EF', 'Deutsch EF'];
for ($i = 4; $i <= 30; $i++) {
    $names[] = "Kurs $i";
}
$courses = [];
foreach ($names as $n) {
    $c = $gen->create_course(['fullname' => $n, 'shortname' => $n, 'numsections' => 3]);
    $gen->enrol_user($s->id, $c->id, 'student');
    $gen->enrol_user($t->id, $c->id, 'editingteacher');
    $courses[] = $c;
}
[$bio, $mathe] = $courses;
$gen->create_module('resource', ['course' => $bio->id, 'name' => 'Arbeitsblatt Diffusion', 'files' => draft(['Blatt ä #1.pdf' => $d . 'blatt.pdf'])]);
$gen->create_module('resource', ['course' => $bio->id, 'name' => 'Foto Tafel', 'files' => draft(['Tafel.heic' => $d . 'foto.heic'])]);
$gen->create_module('page', ['course' => $bio->id, 'name' => 'Lernseite Osmose',
    'content' => '<p>Osmose ist die Diffusion durch eine Membran.</p><p><a href="https://example.org/osmose">Mehr dazu</a></p>']);
$book = $gen->create_module('book', ['course' => $bio->id, 'name' => 'Buch Zellbiologie']);
$bg = $gen->get_plugin_generator('mod_book');
$bg->create_chapter(['bookid' => $book->id, 'title' => 'Die Zelle', 'content' => '<p>Kapitel eins über die Zelle.</p>']);
$bg->create_chapter(['bookid' => $book->id, 'title' => 'Zellkern', 'content' => '<p>Kapitel zwei über den Zellkern.</p>']);
$gen->create_module('folder', ['course' => $bio->id, 'name' => 'Material Woche 2',
    'files' => draft(['text.docx' => $d . 'text.docx', 'tabelle.xlsx' => $d . 'tabelle.xlsx', 'scan.png' => $d . 'scan.png'])]);
$gen->create_module('url', ['course' => $bio->id, 'name' => 'Video Zellteilung', 'externalurl' => 'https://example.org/video']);
$gen->create_module('label', ['course' => $bio->id, 'intro' => '<p>Hinweis: Heft mitbringen!</p>']);
$glo = $gen->create_module('glossary', ['course' => $bio->id, 'name' => 'Fachbegriffe']);
$gg = $gen->get_plugin_generator('mod_glossary');
$gg->create_content($glo, ['concept' => 'Diffusion', 'definition' => '<p>Ausbreitung von Teilchen.</p>']);
$gg->create_content($glo, ['concept' => 'Osmose', 'definition' => '<p>Diffusion durch eine Membran.</p>']);
$gen->create_module('assign', ['course' => $bio->id, 'name' => 'Protokoll Versuch', 'duedate' => $now + 3 * 86400,
    'intro' => '<p>Schreibe ein Protokoll zum Versuch.</p>', 'assignsubmission_onlinetext_enabled' => 1]);
$a2 = $gen->create_module('assign', ['course' => $bio->id, 'name' => 'Steckbrief Zelle', 'duedate' => $now - 2 * 86400,
    'intro' => '<p>Erstelle einen Steckbrief.</p>', 'assignsubmission_onlinetext_enabled' => 1, 'assignfeedback_comments_enabled' => 1, 'grade' => 15]);
$cm = get_coursemodule_from_instance('assign', $a2->id);
$assign = new assign(context_module::instance($cm->id), $cm, $bio);
$sub = $assign->get_user_submission($s->id, true);
$DB->set_field('assign_submission', 'status', 'submitted', ['id' => $sub->id]);
$grade = $assign->get_user_grade($s->id, true);
$grade->grade = 12;
$assign->update_grade($grade);
$DB->insert_record('assignfeedback_comments', ['assignment' => $a2->id, 'grade' => $grade->id,
    'commenttext' => '<p>Gut gemacht, aber Quellen fehlen.</p>', 'commentformat' => 1]);
$news = forum_get_course_forum($bio->id, 'news');
$gen->get_plugin_generator('mod_forum')->create_discussion(['course' => $bio->id, 'forum' => $news->id, 'userid' => $t->id,
    'name' => 'Hausaufgabe', 'message' => '<p>Bitte bis Freitag S. 80 lesen.</p>']);
$gen->create_module('quiz', ['course' => $bio->id, 'name' => 'Test Zellen', 'timeclose' => $now + 5 * 86400]);
$gen->create_module('page', ['course' => $mathe->id, 'name' => 'Formelsammlung', 'content' => '<p>a² + b² = c²</p>']);
$gen->create_module('assign', ['course' => $mathe->id, 'name' => 'Übung Brüche', 'duedate' => $now + 86400, 'intro' => '<p>Seite 12, Nr. 3</p>']);
foreach (array_slice($courses, 2) as $c) {
    $gen->create_module('page', ['course' => $c->id, 'name' => 'Infos ' . $c->fullname, 'content' => '<p>Willkommen</p>']);
    $gen->create_module('resource', ['course' => $c->id, 'name' => 'Blatt ' . $c->fullname, 'files' => draft(['blatt.pdf' => $d . 'blatt.pdf'])]);
}
echo "fertig\n";
