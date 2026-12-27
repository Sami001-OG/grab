<?php
// Server-side GeoIP using the *verified* client IP (not a client-sent value).
header('Content-type: application/json; charset=utf-8');
include __DIR__ . '/client_ip.php';

$ip = grab_client_ip();
$out = array('ip' => $ip, 'verified' => $ip !== 'unknown', 'source' => 'server-side ipwho.is');

if ($ip === 'unknown') {
  echo json_encode($out + array('success' => false, 'error' => 'no valid client IP'));
  exit;
}

$ctx = stream_context_create(array('http' => array(
  'timeout' => 8,
  'header' => "User-Agent: Grab/0.4\r\n",
  'ignore_errors' => true,
)));
$raw = @file_get_contents('https://ipwho.is/' . rawurlencode($ip), false, $ctx);
$data = $raw ? json_decode($raw, true) : null;

if (!is_array($data) || empty($data['success'])) {
  echo json_encode($out + array('success' => false, 'error' => 'GeoIP lookup failed'));
  exit;
}

$out['success'] = true;
$out['country'] = isset($data['country']) ? $data['country'] : '';
$out['country_code'] = isset($data['country_code']) ? $data['country_code'] : '';
$out['region'] = isset($data['region']) ? $data['region'] : '';
$out['city'] = isset($data['city']) ? $data['city'] : '';
$out['postal'] = isset($data['postal']) ? $data['postal'] : '';
$out['latitude'] = isset($data['latitude']) ? $data['latitude'] : null;
$out['longitude'] = isset($data['longitude']) ? $data['longitude'] : null;
$out['timezone'] = isset($data['timezone']) ? $data['timezone'] : null;
$out['connection'] = isset($data['connection']) ? $data['connection'] : null;

echo json_encode($out);
?>
