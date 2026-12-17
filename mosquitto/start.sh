#!/bin/sh
set -eu
umask 077
test -s /auth/password
printf 'machine:%s\n' "$(cat /auth/password)" > /tmp/passwd
mosquitto_passwd -U /tmp/passwd
chown mosquitto:mosquitto /tmp/passwd
exec mosquitto -c /setup/mosquitto.conf
