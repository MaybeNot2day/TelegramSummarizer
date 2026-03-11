# Deploy on DigitalOcean (Droplet + systemd)

This project is designed to run continuously and execute on schedule internally (11:00 and 23:30 from `config.yaml`).

## 1. Create Droplet

- Provider: DigitalOcean
- Image: Ubuntu 24.04 LTS
- Size: Basic 1 GB RAM (recommended)
- Add your SSH key during setup

## 2. Server Bootstrap

SSH to droplet and run:

```bash
sudo apt update
sudo apt install -y git python3 python3-venv python3-pip
```

## 3. Clone and Install App

```bash
cd /opt
sudo git clone https://github.com/MaybeNot2day/TelegramSummarizer.git
sudo chown -R $USER:$USER /opt/TelegramSummarizer
cd /opt/TelegramSummarizer
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## 4. Add Runtime Secrets

Create `/opt/TelegramSummarizer/.env.local` with your real credentials.

You can start from template:

```bash
cp .env.example .env.local
nano .env.local
```

Also confirm `config.yaml` channels/timezone/schedule are correct.

## 5. First Interactive Auth Run (one-time)

Telethon user session requires one interactive login code on first run:

```bash
cd /opt/TelegramSummarizer
source .venv/bin/activate
python3 main.py --env .env.local --run-now
```

Enter Telegram code/password if prompted. This creates:

- `tg_user.session`
- `tg_bot.session`

## 6. Install systemd Service

Create service file from template:

```bash
cd /opt/TelegramSummarizer
cp deploy/telegram-summarizer.service /tmp/telegram-summarizer.service
sed -i "s|__RUN_USER__|$USER|g" /tmp/telegram-summarizer.service
sed -i "s|__APP_DIR__|/opt/TelegramSummarizer|g" /tmp/telegram-summarizer.service
sed -i "s|__PYTHON_BIN__|/opt/TelegramSummarizer/.venv/bin/python|g" /tmp/telegram-summarizer.service
sudo mv /tmp/telegram-summarizer.service /etc/systemd/system/telegram-summarizer.service
```

Enable and start:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now telegram-summarizer
```

## 7. Verify

Service status:

```bash
sudo systemctl status telegram-summarizer --no-pager
```

Live logs:

```bash
sudo journalctl -u telegram-summarizer -f
```

## 8. Update Workflow

When you push updates:

```bash
cd /opt/TelegramSummarizer
git pull
source .venv/bin/activate
pip install -r requirements.txt
sudo systemctl restart telegram-summarizer
```

## Notes

- Keep `.env.local` and `*.session` files on the server only.
- If you delete sessions, you'll need to authenticate again.
- App timezone and schedule are controlled by `config.yaml`.
