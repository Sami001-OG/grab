<?php
include __DIR__ . '/client_ip.php';

$ipaddress = grab_client_ip();
$useragent = isset($_SERVER['HTTP_USER_AGENT']) ? $_SERVER['HTTP_USER_AGENT'] : '';

$fp = fopen(__DIR__ . '/ip.txt', 'a');
fwrite($fp, "IP: " . $ipaddress . "\r\n");
fwrite($fp, " User-Agent: " . $useragent);
fclose($fp);
?>
