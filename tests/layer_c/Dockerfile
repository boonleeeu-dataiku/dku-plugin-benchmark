# Layer C test server image: the server alone (Kubernetes mode), or with sshd (SSH mode, entrypoint-ssh.sh).
# No key or password is built in: the workflow generates them for each run and passes them in.
FROM python:3.12-slim
RUN apt-get update \
 && apt-get install -y --no-install-recommends openssh-server \
 && rm -rf /var/lib/apt/lists/* \
 && mkdir -p /run/sshd \
 && useradd -m -s /bin/bash bench \
 && rm -f /etc/ssh/ssh_host_*
COPY server.py entrypoint-ssh.sh /app/
EXPOSE 8080
CMD ["python", "/app/server.py", "--port", "8080"]
