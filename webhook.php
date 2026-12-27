<?php
$raw = file_get_contents('php://input');
$decoded = json_decode($raw, true);
$data = is_string($decoded) ? $decoded : $raw;

if (substr($data, -1) !== "\n") {
  $data .= "\n";
}

header('Content-type: text/html');
file_put_contents('data.txt', $data, FILE_APPEND | LOCK_EX);

// Surface the most accurate GPS fix and map link in the terminal.
// Progressive fixes from watchPosition only replace less accurate ones.
$locFile = 'location.txt';
$existing = file_exists($locFile) ? file($locFile, FILE_IGNORE_NEW_LINES) : array();
$bestGpsAcc = PHP_INT_MAX;
$hasGps = false;
foreach ($existing as $line) {
  if (strpos($line, 'GPS: ') === 0 && preg_match('/±([\d.]+)m/', $line, $pm)) {
    $hasGps = true;
    $bestGpsAcc = min($bestGpsAcc, (float) $pm[1]);
  }
}

if (strpos($data, 'GPS Lat Long Information') !== false &&
    preg_match('/Latitude:\s*(-?\d+(?:\.\d+)?)\s*\nLongitude:\s*(-?\d+(?:\.\d+)?)/', $data, $m)) {
  $lat = $m[1];
  $lon = $m[2];
  $acc = preg_match('/Accuracy \(m\):\s*([\d.]+)/', $data, $am) ? (float) $am[1] : null;
  if ($acc === null || $acc < $bestGpsAcc) {
    $accText = $acc !== null ? sprintf(' (±%sm)', round($acc)) : '';
    $line = sprintf("GPS: %s, %s%s | https://www.google.com/maps/place/%s,%s\n",
      $lat, $lon, $accText, $lat, $lon);
    file_put_contents($locFile, $line, FILE_APPEND | LOCK_EX);
  }
} elseif (!$hasGps && preg_match('/Approx Map Location:\s*https:\/\/www\.google\.com\/maps\/place\/(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)/', $data, $m)) {
  $lat = $m[1];
  $lon = $m[2];
  $line = sprintf("IP approx (not GPS): %s, %s | https://www.google.com/maps/place/%s,%s\n",
    $lat, $lon, $lat, $lon);
  file_put_contents($locFile, $line, FILE_APPEND | LOCK_EX);
}
?>
