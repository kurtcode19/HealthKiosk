#!/usr/bin/env bash
# Deploy updated Kiosk files, GEMINI_API_KEY, and sync all Pi accounts/results to the Web Portal.
# Usage: ./deploy_to_pi.sh [PI_IP]

set -e
PI_IP="${1:-192.168.100.155}"
PI_USER="pi"
PI_PASS="kurtmier123"
PI_DIR="/home/pi/kiosk_project"

echo "=== 1. Syncing code to Raspberry Pi (${PI_IP}) ==="
sshpass -p "${PI_PASS}" rsync -avz \
  --exclude 'venv/' \
  --exclude '__pycache__/' \
  --exclude '*.db' \
  --exclude '.env' \
  --exclude '.git/' \
  --exclude '*.mov' \
  --exclude '*.mp4' \
  -e "ssh -o StrictHostKeyChecking=no -o ConnectTimeout=8" \
  /home/zevebcodeur/HealthKiosk/ "${PI_USER}@${PI_IP}:${PI_DIR}/"

echo "=== 2. Updating .env on Raspberry Pi (preserving calibrations) ==="
sshpass -p "${PI_PASS}" ssh -o StrictHostKeyChecking=no "${PI_USER}@${PI_IP}" "
  sed -i 's|^API_BASE_URL=.*|API_BASE_URL=https://capstone-web-jb87.onrender.com|' ${PI_DIR}/.env
  sed -i 's|^API_KEY=.*|API_KEY=337c77f4da6f2c04db7d21e18f688190|' ${PI_DIR}/.env
  sed -i 's|^BP_TIMEOUT=.*|BP_TIMEOUT=120|' ${PI_DIR}/.env
  if grep -q '^GEMINI_MAX_CALLS_PER_READING=' ${PI_DIR}/.env; then
    sed -i 's|^GEMINI_MAX_CALLS_PER_READING=.*|GEMINI_MAX_CALLS_PER_READING=18|' ${PI_DIR}/.env
  else
    echo 'GEMINI_MAX_CALLS_PER_READING=18' >> ${PI_DIR}/.env
  fi
  if grep -q '^GEMINI_API_KEY=' ${PI_DIR}/.env; then
    sed -i 's|^GEMINI_API_KEY=.*|GEMINI_API_KEY=AQ.Ab8RN6Ig0600FuhEuufe00da-T4kDKwYuZOjpaZANofo5ovN1g|' ${PI_DIR}/.env
  else
    echo 'GEMINI_API_KEY=AQ.Ab8RN6Ig0600FuhEuufe00da-T4kDKwYuZOjpaZANofo5ovN1g' >> ${PI_DIR}/.env
  fi
"

echo "=== 3. Syncing all existing Pi accounts & results to Web Portal ==="
sshpass -p "${PI_PASS}" ssh -o StrictHostKeyChecking=no "${PI_USER}@${PI_IP}" "
  cd ${PI_DIR} && ./venv/bin/python -c \"
from database_manager import DatabaseManager
from api_client import APIClient
db = DatabaseManager('kiosk_data.db')
client = APIClient()
u = client.sync_users(db)
c = client.sync_consents(db)
l = client.sync_pending_data(db)
g = client.sync_guest_data(db)
print(f'Pi Sync Complete -> Users provisioned: {u}, Consents synced: {c}, Health logs uploaded: {l}, Guest logs uploaded: {g}')
\"
"

echo "=== 4. Testing Gemini BP Extraction on Raspberry Pi ==="
sshpass -p "${PI_PASS}" ssh -o StrictHostKeyChecking=no "${PI_USER}@${PI_IP}" "
  cd ${PI_DIR} && ./venv/bin/python bp_gemini.py --image debug/ocr_annotated.jpg
"

echo "=== 5. Restarting Kiosk UI on Raspberry Pi ==="
sshpass -p "${PI_PASS}" ssh -o StrictHostKeyChecking=no "${PI_USER}@${PI_IP}" "chmod +x ${PI_DIR}/restart_ui.sh && ${PI_DIR}/restart_ui.sh"

echo "=== Deployment & Sync Complete! ==="
