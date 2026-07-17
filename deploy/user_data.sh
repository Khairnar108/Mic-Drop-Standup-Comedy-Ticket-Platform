#!/bin/bash
# EC2 Launch Template user-data script (Amazon Linux 2023)
# This runs once when a new instance boots, so every instance the
# Auto Scaling Group creates sets itself up identically.

set -e
dnf update -y
dnf install -y python3 python3-pip git

# --- Get the app onto the instance ---
# Option A (simple): pull from your own git repo
# cd /home/ec2-user
# git clone https://github.com/<your-username>/standup-tickets.git
# chown -R ec2-user:ec2-user standup-tickets

# Option B (used here): app was uploaded to S3 as standup-tickets.zip
cd /home/ec2-user
aws s3 cp s3://YOUR-BUCKET-NAME/standup-tickets.zip . 
unzip -o standup-tickets.zip -d standup-tickets
chown -R ec2-user:ec2-user standup-tickets

cd /home/ec2-user/standup-tickets
python3 -m venv venv
./venv/bin/pip install -r requirements.txt

# Initialize the SQLite DB with sample shows
sudo -u ec2-user ./venv/bin/python3 -c "import app; app.init_db()"

# Install and start the systemd service
cp deploy/mic-drop.service /etc/systemd/system/mic-drop.service
systemctl daemon-reload
systemctl enable mic-drop
systemctl start mic-drop
