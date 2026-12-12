#!/bin/sh
# SSH mode: sshd on $SSH_PORT for the user bench (the run's public key in /keys/authorized_keys, and the run's
# password in $BENCH_PASSWORD), then the test server with the arguments given.
set -e
echo "bench:${BENCH_PASSWORD:?}" | chpasswd
install -d -m 700 -o bench -g bench /home/bench/.ssh
install -m 600 -o bench -g bench /keys/authorized_keys /home/bench/.ssh/authorized_keys
ssh-keygen -A
/usr/sbin/sshd -p "${SSH_PORT:-2222}" -o PasswordAuthentication=yes -o PermitRootLogin=no -o UseDNS=no
exec python /app/server.py "$@"
