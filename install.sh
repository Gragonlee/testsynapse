#!/bin/bash
set -e

DOCKER_IMAGE="longgerlee/testsynapse-runner:latest"
SERVICE_NAME="testsynapse"
SERVICE_FILE="/etc/systemd/system/${SERVICE_NAME}.service"

echo "======================================================================="
echo "   TestSynapse Agent One-click installation and deployment script"
echo "======================================================================="


# ==========================================================
# Proxy configuration
# ==========================================================

# 如果外部已经设置代理，则直接使用
# 如果没有设置，则保持为空
PROXY_URL="${PROXY_URL:-${https_proxy:-${HTTPS_PROXY:-}}}"

if [ -n "${PROXY_URL}" ]; then
  export http_proxy="${PROXY_URL}"
  export https_proxy="${PROXY_URL}"
  export HTTP_PROXY="${PROXY_URL}"
  export HTTPS_PROXY="${PROXY_URL}"

  echo "[+] Proxy enabled: ${PROXY_URL}"
else
  echo "[+] No proxy configured."
fi


if [ "$EUID" -ne 0 ]; then
  echo "[-] Please run this script with root privileges. (例如: sudo bash install.sh)"
  exit 1
fi


# ==========================================================
# Detect project directory
# ==========================================================

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
echo "[+] TestSynapse project root directory detected: ${PROJECT_DIR}"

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

# ==========================================================
# Install TestSynapse Agent Python dependencies
# ==========================================================

echo "[+] Setting up Python virtual environment..."

if [ ! -f "${PROJECT_DIR}/requirements.txt" ]; then
    echo "[-] requirements.txt not found in ${PROJECT_DIR}"
    exit 1
fi

VENV_DIR="${PROJECT_DIR}/venv"

apt-get install -y python3-venv python3-pip

if [ ! -d "${VENV_DIR}" ]; then
    python3 -m venv "${VENV_DIR}"
fi

"${VENV_DIR}/bin/pip" install --upgrade pip

"${VENV_DIR}/bin/pip" install \
    -r "${PROJECT_DIR}/requirements.txt"

echo "[+] Python dependencies installed successfully!"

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


# 是否强制使用本地 Dockerfile 构建
FORCE_BUILD=false

if [ "${1:-}" = "--build" ]; then
  FORCE_BUILD=true
fi

echo "[+] Preparing the Docker image for test execution (${DOCKER_IMAGE})..."

if [ "${FORCE_BUILD}" = true ]; then
  echo "[+] --build specified. Skipping image pull, building locally..."
elif docker pull "${DOCKER_IMAGE}" >/dev/null 2>&1; then
  echo "[+] Successfully pulled the latest image from the image registry: ${DOCKER_IMAGE}"
else
  echo "[!] Failed to pull image from registry. Falling back to local build..."
  FORCE_BUILD=true
fi

if [ "${FORCE_BUILD}" = true ]; then
  if [ -n "${PROXY_URL}" ]; then
    docker build \
      --build-arg HTTP_PROXY="${PROXY_URL}" \
      --build-arg HTTPS_PROXY="${PROXY_URL}" \
      --build-arg http_proxy="${PROXY_URL}" \
      --build-arg https_proxy="${PROXY_URL}" \
      -t "${DOCKER_IMAGE}" \
      -f "${PROJECT_DIR}/Dockerfile" \
      "${PROJECT_DIR}"
  else
    docker build \
      -t "${DOCKER_IMAGE}" \
      -f "${PROJECT_DIR}/Dockerfile" \
      "${PROJECT_DIR}"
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
ExecStart=${VENV_DIR}/bin/python ${PROJECT_DIR}/main.py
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
