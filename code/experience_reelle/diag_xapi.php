<?php
/*
 * Diagnostic des déclarations xAPI que Chamilo n'arrive pas à envoyer.
 *
 * Sans option : lecture seule. Affiche les déclarations en attente (adresse et nom masqués).
 * Avec --envoyer : envoie en plus chaque déclaration en attente au LRS, comme le fait la tâche
 *   chamilo_cron, et affiche la réponse complète du LRS (code HTTP et message). Une déclaration
 *   acceptée est marquée comme envoyée, exactement comme le ferait chamilo_cron ; une déclaration
 *   refusée reste en attente. Les identifiants du LRS ne sont jamais affichés.
 *
 * docker compose --env-file .env -f experience_reelle/docker-compose.yml cp experience_reelle/diag_xapi.php chamilo:/tmp/diag_xapi.php
 * docker compose --env-file .env -f experience_reelle/docker-compose.yml exec -u www-data chamilo php /tmp/diag_xapi.php --envoyer
 */

use Chamilo\PluginBundle\Entity\XApi\SharedStatement;

require_once '/var/www/html/main/inc/global.inc.php';

if (php_sapi_name() !== 'cli') {
    exit;
}

$envoyer = in_array('--envoyer', $argv ?? [], true);

function masquer(array $s): array
{
    foreach ($s as $cle => $val) {
        if ($cle === 'mbox' && is_string($val)) {
            $s[$cle] = preg_replace('/^mailto:(.).*@/', 'mailto:$1***@', $val);
        } elseif ($cle === 'name' && is_string($val)) {
            $s[$cle] = '(nom masqué)';
        } elseif (is_array($val)) {
            $s[$cle] = masquer($val);
        }
    }

    return $s;
}

$em = Database::getManager();
$depot = $em->getRepository(SharedStatement::class);
$attente = $depot->findBy(['uuid' => null, 'sent' => false], ['id' => 'ASC'], 50);
$envoyees = count($depot->findBy(['sent' => true]));

echo 'Déclarations envoyées : '.$envoyees.' ; en attente : '.count($attente).PHP_EOL;

$http = null;
if ($envoyer) {
    $plugin = XApiPlugin::create();
    $url = $plugin->get('cron_lrs_url') ?: $plugin->get('lrs_url');
    $user = $plugin->get('cron_lrs_auth_username') ?: $plugin->get('lrs_auth_username');
    $pass = $plugin->get('cron_lrs_auth_password') ?: $plugin->get('lrs_auth_password');
    $url = rtrim(trim($url), "/ \t\n\r\0\x0B").'/statements';
    $http = new GuzzleHttp\Client(['verify' => false, 'http_errors' => false, 'timeout' => 30]);
    echo 'Envoi vers : '.preg_replace('#^(https?://[^/]+).*$#', '$1/…/statements', $url).PHP_EOL;
}

foreach ($attente as $ligne) {
    $declaration = $ligne->getStatement();
    echo PHP_EOL.'=== Déclaration en attente n° '.$ligne->getId().PHP_EOL;
    echo 'verbe : '.($declaration['verb']['id'] ?? '?').PHP_EOL;
    echo 'objet : '.($declaration['object']['id'] ?? '?').PHP_EOL;
    echo json_encode(masquer($declaration), JSON_PRETTY_PRINT | JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES).PHP_EOL;

    if ($http) {
        $reponse = $http->post($url, [
            'auth' => [trim($user), trim($pass)],
            'headers' => ['X-Experience-API-Version' => '1.0.3', 'Content-Type' => 'application/json'],
            'body' => json_encode($declaration, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE),
        ]);
        $code = $reponse->getStatusCode();
        $corps = (string) $reponse->getBody();
        echo '--> réponse du LRS : HTTP '.$code.PHP_EOL.mb_substr($corps, 0, 1500).PHP_EOL;

        if ($code === 200) {
            $ids = json_decode($corps, true);
            if (is_array($ids) && !empty($ids[0])) {
                $ligne->setUuid($ids[0])->setSent(true);
                $em->persist($ligne);
                $em->flush();
                echo '--> acceptée : marquée comme envoyée.'.PHP_EOL;
            }
        }
    }
}
