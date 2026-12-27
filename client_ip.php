<?php
// Shared verified client-IP extraction.
// Never trust client-supplied Client-IP or X-Forwarded-For: any visitor can
// forge them. Cloudflare sets CF-Connecting-IP on traffic through its edge;
// for a local php -S server the direct peer is REMOTE_ADDR.
function grab_client_ip() {
  $candidates = array();
  if (!empty($_SERVER['HTTP_CF_CONNECTING_IP'])) {
    $candidates[] = $_SERVER['HTTP_CF_CONNECTING_IP'];
  }
  if (!empty($_SERVER['REMOTE_ADDR'])) {
    $candidates[] = $_SERVER['REMOTE_ADDR'];
  }
  foreach ($candidates as $ip) {
    $ip = trim($ip, "[] \t\r\n\0");
    if (filter_var($ip, FILTER_VALIDATE_IP)) {
      return $ip;
    }
  }
  return 'unknown';
}
?>
