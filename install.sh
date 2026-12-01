#!/bin/bash
set -e

DOCKER_IMAGE="longgerlee/testsynapse-runner:latest"
SERVICE_NAME="testsynapse"
SERVICE_FILE="/etc/systemd/system/${SERVICE_NAME}.service"

echo "======================================================================="
echo "   TestSynapse Agent One-click installation and deployment script"
echo "======================================================================="


if [ "$EUID" -ne 0 ]; then
  echo "[-] Please run this script with root privileges. (例如: sudo bash install.sh)"
  exit 1
fi

uninstall_agent() {
  echo "======================================================================="
  echo "   TestSynapse Agent Uninstall"
  echo "======================================================================="

  if systemctl list-unit-files | grep -q "^${SERVICE_NAME}\.service"; then
    echo "[+] Stopping and disabling ${SERVICE_NAME} service..."
    systemctl stop "${SERVICE_NAME}" 2>/dev/null || true
    systemctl disable "${SERVICE_NAME}" 2>/dev/null || true
  fi

  if [ -f "${SERVICE_FILE}" ]; then
    echo "[+] Removing systemd service file: ${SERVICE_FILE}"
    rm -f "${SERVICE_FILE}"
    systemctl daemon-reload
  fi

  if command -v docker &> /dev/null; then
    echo "[+] Removing runner images if present..."
    docker rmi "${DOCKER_IMAGE}" "testsynapse-runner:latest" 2>/dev/null || true
  fi

  echo "[+] TestSynapse service and runner image cleaned up."
  echo "[!] Note: Project files, workspaces, reports, and Docker engine were kept intact."
  exit 0
}

if [ "${1:-}" = "--uninstall" ] || [ "${1:-}" = "uninstall" ]; then
  uninstall_agent
fi


PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
echo "[+] TestSynapse project root directory detected: ${PROJECT_DIR}"

echo "[+] Checking the Docker environment..."
if ! command -v docker &> /dev/null; then
  echo "[!] Docker not detected. Starting automatic installation..."

  apt-get update -y
  apt-get install -y ca-certificates curl gnupg lsb-release

  mkdir -p /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg | gpg --dearmor -o /etc/apt/keyrings/docker.gpg
 
  echo \
    "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu \
    $(lsb_release -cs) stable" | tee /etc/apt/sources.list.d/docker.list > /dev/null

  apt-get update -y
  apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin

  echo "[+] Docker installed successfully!"
else
  echo "[+] Docker detected. Version: $(docker --version)"
fi

echo "[+] Preparing the Docker image for test execution (${DOCKER_IMAGE})..."


if docker pull "${DOCKER_IMAGE}" >/dev/null 2>&1; then
  echo "[+] Successfully pulled the latest image from the image registry: ${DOCKER_IMAGE}"
else
  echo "[!] Failed to pull image from the registry (possibly due to no network connection or non-existent image); falling back to building locally using the Dockerfile..."
  if [ -f "${PROJECT_DIR}/Dockerfile" ]; then
    
    #  If a proxy is configured, uncomment the following lines and fill in the proxy address correctly.
    # docker build --build-arg http_proxy="http://ip:port" --build-arg https_proxy="ip:port" -t "${DOCKER_IMAGE}" .
    docker build -t "${DOCKER_IMAGE}" -f "${PROJECT_DIR}/Dockerfile" "${PROJECT_DIR}"
    echo "[+] Local image build successful!"
  else
    echo "[-] Error: Local Dockerfile (${PROJECT_DIR}/Dockerfile) not found. Unable to build image!"
    exit 1
  fi
fi


SERVICE_FILE="/etc/systemd/system/testsynapse.service"
echo "[+] Configuring Systemd service to ${SERVICE_FILE}..."

cat << EOF > "${SERVICE_FILE}"
[Unit]
Description=TestSynapse Test-as-Code Orchestration Agent
After=network.target docker.service
Wants=docker.service

[Service]
Type=simple
User=root
Group=root
WorkingDirectory=${PROJECT_DIR}
ExecStart=/usr/bin/python3 ${PROJECT_DIR}/main.py
Restart=always
RestartSec=10
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
EOF


echo "[+] Reloading systemd and starting the TestSynapse service..."
systemctl daemon-reload
systemctl enable testsynapse
systemctl restart testsynapse

echo "=================================================="
echo " TestSynapse installed and started successfully!"
echo "--------------------------------------------------"
echo " Command to view real-time running logs: sudo journalctl -u testsynapse -f"
echo " Check service status:   sudo systemctl status testsynapse"
echo "=================================================="
