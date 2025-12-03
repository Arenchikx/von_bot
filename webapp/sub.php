<?php
header('Content-Type: text/plain');
if (isset($_GET['config'])) {
    echo base64_decode($_GET['config']);
}
