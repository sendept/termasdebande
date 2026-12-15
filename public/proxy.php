<?php
// Server-side proxy for embalses.net (browsers can't fetch it directly: CORS).
// Lives at termasdebande.com/proxy.php
// Usage: /proxy.php?url=https://www.embalses.net/pantano-706-las-conchas.html
//
// The page is cached on the server, so embalses.net is contacted at most once
// every CACHE_SECONDS no matter how many people visit. If embalses.net fails,
// the last good copy is served instead.

header('Access-Control-Allow-Origin: *');
header('Content-Type: text/html; charset=UTF-8');

const CACHE_SECONDS = 3 * 60 * 60; // 3 hours (official data is weekly)

$url = isset($_GET['url']) ? $_GET['url'] : 'https://www.embalses.net/pantano-706-las-conchas.html';

// Security: only allow fetching from embalses.net
$host = parse_url($url, PHP_URL_HOST);
if (!$host || !preg_match('/(^|\.)embalses\.net$/', $host)) {
    http_response_code(403);
    echo json_encode(['error' => 'Only embalses.net URLs are allowed']);
    exit;
}

$cacheFile = __DIR__ . '/.cache-' . md5($url) . '.html';
$cacheAge = file_exists($cacheFile) ? time() - filemtime($cacheFile) : PHP_INT_MAX;

// Fresh cache: serve it without contacting embalses.net
if ($cacheAge < CACHE_SECONDS) {
    header('X-Proxy-Cache: HIT');
    readfile($cacheFile);
    exit;
}

$ch = curl_init();
curl_setopt($ch, CURLOPT_URL, $url);
curl_setopt($ch, CURLOPT_RETURNTRANSFER, true);
curl_setopt($ch, CURLOPT_FOLLOWLOCATION, true);
curl_setopt($ch, CURLOPT_TIMEOUT, 15);
curl_setopt($ch, CURLOPT_ENCODING, ''); // accept gzip/deflate
curl_setopt($ch, CURLOPT_USERAGENT, 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36');
curl_setopt($ch, CURLOPT_HTTPHEADER, [
    'Accept: text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    'Accept-Language: es-ES,es;q=0.9,gl;q=0.8,en;q=0.7',
    'Referer: https://www.embalses.net/',
    'Cache-Control: no-cache',
]);

$response = curl_exec($ch);
$httpCode = curl_getinfo($ch, CURLINFO_HTTP_CODE);
$error = curl_error($ch);
curl_close($ch);

$ok = $response !== false && $httpCode < 400 && strpos($response, 'embalses') !== false;

if ($ok) {
    @file_put_contents($cacheFile, $response, LOCK_EX);
    header('X-Proxy-Cache: MISS');
    echo $response;
    exit;
}

// embalses.net failed: fall back to the last good copy if we have one
if (file_exists($cacheFile)) {
    header('X-Proxy-Cache: STALE');
    header('X-Proxy-Upstream-Status: ' . $httpCode);
    readfile($cacheFile);
    exit;
}

http_response_code(502);
echo json_encode([
    'error' => 'Failed to fetch source site',
    'details' => $error,
    'http_code' => $httpCode,
    'body_start' => is_string($response) ? substr(strip_tags($response), 0, 200) : '',
]);
